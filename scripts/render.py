"""Make a GPX sticker, optionally compositing it onto a photo. Python 3.10+."""
import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError

from PIL import Image, ImageColor, ImageOps

from art import compose, metric_text, route_png, sticker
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
    parser.add_argument("--shade", type=float, default=0, help="局部压暗背景的强度，0 至 1")
    args = parser.parse_args()
    if args.fit is None:
        args.fit = (.82, .67 if args.center else .56)
    if args.overlay and not args.photo:
        parser.error("--overlay 需要指定 --photo")
    if args.row and args.layout in ("left", "right"):
        parser.error("--row 请搭配 top 或 bottom 布局")
    if (not all(0 <= x <= 1 for x in (*(args.center or ()), args.shade))
            or not all(0 < x <= 1 for x in args.fit) or not .5 <= args.weight <= 8):
        parser.error("请检查位置、大小、压暗强度或线宽是否在范围内")
    return args


def main(args):
    files, report = {}, {}
    if args.gpx:
        chunks, ext = read_gpx(args.gpx)
        geometry = project(chunks)
        if args.layout is None:
            gw, gh = geometry[1], geometry[2]
            if args.row:
                args.layout = "top"
            elif gw / max(gh, 1e-12) >= 1.3:      # 水平长条：数据横排在轨迹上方
                args.layout, args.row = "top", True
            elif gh / max(gw, 1e-12) >= 1.3:      # 垂直长条：数据放在轨迹左侧
                args.layout = "left"
            else:                                 # 近方形：上方竖排
                args.layout = "top"
        report = statistics(chunks, ext, args.from_points)
        report["display"] = dict(metric_text(report["selected"]))
        report["route_color"] = "#%02X%02X%02X" % args.color
        report["layout"] = args.layout
        report["row"] = bool(args.row)
        files["route.png"] = route_png(geometry, args.color, args.weight)
        art = files["sticker.png"] = sticker(geometry, report["selected"], args)
    else:
        with Image.open(args.overlay) as img:
            art = img.convert("RGBA")
            if art.getchannel("A").getextrema()[0] == 255:
                raise ValueError("--overlay 需要有透明背景的图片。")
    if args.photo:
        with Image.open(args.photo) as img:
            photo = ImageOps.exif_transpose(img)
            poster, rect = compose(photo, art, args.center, args.fit, args.shade, args.text_color)
        report["placement"] = "manual" if args.center else "auto"
        report["overlay_xywh"] = rect
        files["poster.png"] = poster.convert("RGB") if poster.getchannel("A").getextrema()[0] == 255 else poster
    inputs = {p.resolve() for p in (args.photo, args.overlay, args.gpx) if p}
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
