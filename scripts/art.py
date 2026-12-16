"""Render the actual path once in local coordinates, then place transparent artwork."""
import math
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat


DISPLAY = Path(__file__).resolve().parents[1] / "assets" / "Unbounded.ttf"
LANCZOS = Image.Resampling.LANCZOS


def label_font(custom):
    if custom:
        candidates = [custom]
    else:
        windows = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
        candidates = [windows / "SourceHanSansSC-Medium.ttf", windows / "msyhbd.ttc",
                      "/System/Library/Fonts/PingFang.ttc",
                      "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                      "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]
    for candidate in candidates:
        if Path(candidate).is_file():
            return str(candidate)
    raise ValueError("找不到中文字体，请通过 --font 指定中文字体的路径。")


def metric_text(values):
    sec = values["duration_s"]
    if sec is not None:
        hr, rem = divmod(round(sec), 3600)
        minute, second = divmod(rem, 60)
        clock = (f"{hr}h {minute:02d}m {second:02d}s" if hr else
                 f"{minute}m {second:02d}s")
    gain = values["gain_m"]
    rows = [("距离", f'{values["distance_m"]/1000:.2f} km')]
    if gain is not None:
        rows.append(("累计爬升", f"{gain:.0f} m"))
    if sec is not None:
        rows.append(("用时", clock))
    return rows


def fit_path(geometry, width, height):
    _, w, h = geometry
    factor = min(width / max(1e-12, w), height / max(1e-12, h))
    return w * factor, h * factor, factor


def paint_path(geometry, size, pad, scale, stroke, color):
    """Rasterize each segment separately with round joins on a transparent canvas."""
    w, h, factor = fit_path(geometry, *size)
    pixels = tuple(math.ceil((d+pad*2)*scale) for d in (w, h))
    mask = Image.new("L", pixels)
    brush = ImageDraw.Draw(mask)
    line = max(1, round(stroke*scale))
    radius = (line-1)/2
    for seg in geometry[0]:
        pts = [(round((x*factor+pad)*scale), round((y*factor+pad)*scale)) for x, y in seg]
        brush.line(pts, 255, line, joint="curve")
        for x, y in set(pts):
            brush.ellipse((x-radius, y-radius, x+radius, y+radius), 255)
    artwork = Image.new("RGBA", pixels, color)
    artwork.putalpha(mask)
    return artwork


def route_png(geometry, color, weight):
    raw = paint_path(geometry, (1500, 1500), 30, 2, weight*7.5, color)
    return raw.resize(tuple(round(n/2) for n in raw.size), LANCZOS)


class Canvas:
    def __init__(self, width, height, font, ink):
        self.scale = 6
        self.image = Image.new("RGBA", (round(width*self.scale), round(height*self.scale)))
        self.font = font
        self.ink = ink

    def text(self, string, cx, cy, size, max_width, weight=600, spacing=0):
        s = self.scale
        cjk = not string.isascii()
        face = ImageFont.truetype(self.font if cjk else str(DISPLAY), round(size*s))
        if not cjk:
            face.set_variation_by_axes([weight])
        gap = spacing*s
        width = math.ceil(face.getlength(string) + len(string)*gap + 2*size*s)
        mask = Image.new("L", (width, math.ceil(3*size*s)))
        draw = ImageDraw.Draw(mask)
        if gap:
            x = size*s
            for letter in string:
                draw.text((round(x), size*s), letter, font=face, fill=255)
                x += face.getlength(letter)+gap
        else:
            draw.text((size*s, size*s), string, font=face, fill=255)
        box = mask.getbbox()
        if box is None:
            return
        mask = mask.crop(box)
        if mask.width > max_width*s:
            mask = mask.resize((round(max_width*s), max(1, round(mask.height*max_width*s/mask.width))), LANCZOS)
        xy = (round(cx*s-mask.width/2), round(cy*s-mask.height/2))
        self.image.paste(self.ink, (*xy, xy[0]+mask.width, xy[1]+mask.height), mask)

    def finish(self, shadow):
        im = self.image
        if shadow:
            alpha = im.getchannel("A")
            soft = alpha.filter(ImageFilter.GaussianBlur(self.scale*2.3)).point(lambda x: x*.56)
            base = Image.new("RGBA", im.size)
            base.paste((1, 15, 27, 255), (0, self.scale, im.width, im.height+self.scale), soft)
            base.alpha_composite(im)
            im = base
        return im.resize(tuple(round(n/2) for n in im.size), LANCZOS)


def sticker(geometry, values, args):
    rows = metric_text(values)
    side = args.layout in ("left", "right")
    row = args.row and not side
    stat_w = 238*len(rows) if row else 264
    stat_h = 47 if row else 47 + 64*(len(rows)-1)
    route_size = ((410, max(170, stat_h+14)) if side else
                  (max(320, stat_w*.65), 245) if row else (266, 202))
    rw, rh, _ = fit_path(geometry, *route_size)
    # Allow a little space for the stroke even on a perfectly straight path.
    path_w, path_h = max(5, rw), max(5, rh)
    gap, margin = 27, 16
    if side:
        w = stat_w + path_w + gap
        h = max(stat_h, path_h)
        tx, rx = ((stat_w/2, w-path_w/2) if args.layout == "left"
                  else (w-stat_w/2, path_w/2))
        ty, ry = (h-stat_h)/2, h/2
    else:
        w, h = max(stat_w, path_w), stat_h + path_h + gap
        tx = rx = w/2
        ty, ry = ((0, h-path_h/2) if args.layout == "top" else (h-stat_h, path_h/2))
    footer = args.title.strip() if args.title else ""
    if len(footer) > 100 or "\n" in footer:
        raise ValueError("请提供不超过 100 个字符的单行标题。")
    canvas = Canvas(w+margin*2, h+margin*2+(40 if footer else 0),
                    label_font(args.font), args.text_color)
    path = paint_path(geometry, route_size, 10, canvas.scale,
                      args.weight*(1.45 if side or row else 1), args.color)
    canvas.image.alpha_composite(path, (round((margin+rx)*canvas.scale-path.width/2),
                                        round((margin+ry)*canvas.scale-path.height/2)))
    for i, (label, value) in enumerate(rows):
        x = margin + (238*(i+.5) if row else tx)
        y = margin + ty + (0 if row else i*64)
        canvas.text(label, x, y+6, 13, 160, spacing=1.1)
        canvas.text(value, x, y+35, 26.5, 218 if row else 250, weight=620)
    if footer:
        canvas.text(footer, margin+w/2, margin+h+30, 16.5, w*.92, weight=810, spacing=1.25)
    return canvas.finish(not args.no_shadow)


def auto_center(photo, artwork, size, ink):
    """Prefer quiet, contrasting backgrounds underneath the actual glyphs."""
    thumb = photo.convert("L")
    thumb.thumbnail((240, 240), LANCZOS)
    w, h = thumb.size
    sw, sh = [max(1, round(d*n/orig)) for d, n, orig in zip(size, thumb.size, photo.size)]
    grad = ImageChops.subtract(thumb.filter(ImageFilter.MaxFilter(3)),
                               thumb.filter(ImageFilter.MinFilter(3)))
    lum = Image.new("RGB", (1, 1), ink).convert("L").getpixel((0, 0))
    cost = thumb.point(lambda v: 255-abs(v-lum))
    cost = Image.blend(cost, grad, .48)
    alpha = artwork.getchannel("A")
    similar = artwork.convert("L").point(lambda v: 255 if abs(v-lum) < 22 else 0)
    text = ImageChops.multiply(alpha, similar)
    mask = ImageChops.add(text, alpha.point(lambda v: v//6)).resize((sw, sh), LANCZOS)
    # ImageStat treats all nonzero mask values equally. Multiply first to keep
    # thin labels visible and downweight the path and drop shadow.
    mass = max(1, ImageStat.Stat(mask).sum[0])

    def score(pair):
        x, y = pair
        tile = cost.crop((x, y, x+sw, y+sh))
        penalty = ImageStat.Stat(ImageChops.multiply(tile, mask)).sum[0]*255/mass
        penalty += 8*((x+sw/2)/w-.5)**2 + 8*((y+sh/2)/h-.5)**2
        # 不要落在四个角落：除非贴纸本身至少占画面 1/4（面积 >= 25%）。
        left, right = x/w, (x+sw)/w
        top, bottom = y/h, (y+sh)/h
        in_corner = (left < .12 or right > .88) and (top < .12 or bottom > .88)
        if in_corner and sw*sh < .25*w*h:
            penalty += 60
        return penalty

    def offsets(n, d):
        pad = min(round(n*.025), (n-d)//2)
        return sorted({round(pad+(n-d-2*pad)*i/18) for i in range(19)})

    x, y = min(((x, y) for x in offsets(w, sw) for y in offsets(h, sh)), key=score)
    return ((x+sw/2)/w, (y+sh/2)/h)


def compose(photo, artwork, center, limit, shade, ink=(255, 255, 255)):
    """Fit inside requested image fractions. Clamp centre to avoid trimming the art."""
    w, h = photo.size
    scale = min(w*limit[0]/artwork.width, h*limit[1]/artwork.height)
    size = (max(1, round(artwork.width*scale)), max(1, round(artwork.height*scale)))
    if center is None:
        center = auto_center(photo, artwork, size, ink)
    layer = artwork.resize(size, LANCZOS)
    left, top = (max(0, min(n-d, round(n*c-d/2))) for n, d, c in zip((w, h), size, center))
    base = photo.convert("RGBA")
    if shade:
        # Feathered local darkening preserves the original detail and skyline.
        cx, cy = left+size[0]/2, top+size[1]/2
        sx, sy = size[0]*.69, size[1]*.63
        mask = Image.new("L", (240, 240))
        dx = [abs(((i+.5)*w/240-cx)/sx)**3 for i in range(240)]
        dy = [abs(((j+.5)*h/240-cy)/sy)**3 for j in range(240)]
        mask.putdata([round(255*shade*math.exp(-x-y)) for y in dy for x in dx])
        base.paste((2, 23, 38, 255), (0, 0, w, h), mask.resize((w, h), Image.Resampling.BICUBIC))
    base.alpha_composite(layer, (left, top))
    return base, (left, top, *size)
