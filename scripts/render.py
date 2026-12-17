"""Make a GPX sticker, optionally compositing it onto a photo. Python 3.10+."""
import argparse
from copy import copy
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError

from PIL import Image, ImageColor, ImageOps

from art import compose, metric_text, route_png, sticker
from layout import arrangements, audit, background, choose, regions
from track import project, read_gpx, statistics


def color(value):
    try:
        return ImageColor.getrgb(value)[:3]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("请输入颜色名或 #RRGGBB") from exc


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--gpx", type=Path, help="GPX 文件，支持 .gpx+xml")
    source.add_argument("--overlay", type=Path, help="直接复用已有透明 PNG，需同时传入 --photo")
    parser.add_argument("--out", type=Path, required=True, help="输出目录")
    parser.add_argument("--photo", type=Path, help="要合成的照片")
    parser.add_argument("--layout", choices=["top", "bottom", "left", "right"], default=None,
                        help="运动数据在轨迹的哪一侧；省略时按轨迹形状自动选择"
                             "（水平长条→上方横排，垂直长条→左侧，近方形→上方）")
    parser.add_argument("--row", action="store_true", help="上方或下方数据排成一行")
    parser.add_argument("--color", type=color, default="#EC5D29", help="轨迹颜色")
    parser.add_argument("--text-color", type=color, default="#FFFFFF", help="文字颜色")
    parser.add_argument("--weight", type=float, default=3.3, help="线宽，范围 0.5 到 8")
    parser.add_argument("--font", help="可选中文字体路径")
    parser.add_argument("--title", help="贴纸下方的短标题")
    parser.add_argument("--no-shadow", action="store_true", help="关闭柔和投影")
    parser.add_argument("--from-points", action="store_true", help="只从轨迹点计算统计量")
    parser.add_argument("--center", type=float, nargs=2, metavar=("X", "Y"),
                        help="贴纸中心占原图宽、高的比例，0 至 1，默认自动选位")
    parser.add_argument("--fit", type=float, nargs=2, metavar=("W", "H"),
                        help="贴纸最大宽、高占比，保持比例")
    parser.add_argument("--shade", type=float, help="局部压暗背景的强度，0 至 1，默认自动")
    parser.add_argument("--avoid-regions", type=Path, help="JSON 避让框列表，坐标为归一化左上和右下角")
    args = parser.parse_args()
    if args.avoid_regions and not args.photo:
        parser.error("--avoid-regions 需要 --photo")
    if args.overlay and not args.photo:
        parser.error("--overlay 需要指定 --photo")
    if args.row and args.layout in ("left", "right"):
        parser.error("--row 请搭配 top 或 bottom 布局")
    if (not all(0 <= x <= 1 for x in (*(args.center or ()), args.shade or 0))
            or not all(0 < x <= 1 for x in (args.fit or ())) or not .5 <= args.weight <= 8):
        parser.error("请检查位置、大小、压暗强度或线宽是否在范围内")
    return args


def main(args):
    files, report = {}, {}
    photo = None
    if args.photo:
        with Image.open(args.photo) as img:
            photo = ImageOps.exif_transpose(img).convert("RGBA")
        protected = regions(args.avoid_regions, photo.size)
        bg = background(photo, args.text_color)
    if args.gpx:
        chunks, ext = read_gpx(args.gpx)
        geometry = project(chunks)
        choices = arrangements(geometry, args.layout, args.row, photo.size if photo else None)
        report = statistics(chunks, ext, args.from_points)
        report["display"] = dict(metric_text(report["selected"]))
        report["route_color"] = "#%02X%02X%02X" % args.color
        files["route.png"] = route_png(geometry, args.color, args.weight)
    else:
        with Image.open(args.overlay) as img:
            overlay = img.convert("RGBA")
            if overlay.getchannel("A").getextrema() in ((255, 255), (0, 0)):
                raise ValueError("--overlay 需要包含可见内容和透明背景的图片。")
        choices = [(None, False)]

    best = None
    for index, (layout, row) in enumerate(choices):
        if args.gpx:
            variant = copy(args)
            variant.layout, variant.row = layout, row
            art, boxes = sticker(geometry, report["selected"], variant)
            if index == 0:
                files["sticker.png"] = art
                report.update(layout=layout, row=row)
        else:
            art, boxes = overlay, []
        if photo is None:
            break
        plan = choose(bg, photo.size, art, boxes, args.center, args.fit, args.shade, protected)
        if plan is None:
            continue
        # Keep the preferred side unless the alternative improves readability.
        cost = plan[0] + index*22
        if best is None or cost < best[0]:
            best = (cost, plan, art, layout, row)

    if best:
        _, plan, art, layout, row = best
        _, rect, amount, _, _ = plan
        if args.gpx:
            files["sticker.png"] = art
            report.update(layout=layout, row=row)
        poster = compose(photo, art, rect, amount, protected)
        report["placement"] = "manual" if args.center else "auto"
        report["overlay_xywh"] = rect
        report["composition"] = audit(plan, photo.size, protected, args.fit is not None)
        files["poster.png"] = poster.convert("RGB") if poster.getchannel("A").getextrema()[0] == 255 else poster
    elif photo is not None:
        report["placement"] = "no_space"
        report.setdefault("warnings", []).append("没有符合避让与尺寸要求的位置，未生成合成图。")
    inputs = {p.resolve() for p in (args.photo, args.overlay, args.gpx, args.avoid_regions) if p}
    report_file = "stats.json" if args.gpx else "placement.json"
    if any((args.out / name).resolve() in inputs for name in (*files, report_file)):
        raise ValueError("输出将覆盖输入，请更换 --out 目录。")
    args.out.mkdir(exist_ok=True, parents=True)
    for name, image in files.items():
        # Do not copy location or camera metadata into the shared image.
        image.info.clear()
        image.save(args.out / name)
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    (args.out / report_file).write_text(encoded+"\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    try:
        main(options())
    except (ValueError, ParseError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
