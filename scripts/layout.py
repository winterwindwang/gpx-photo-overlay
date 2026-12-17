"""Select a compact overlay. Coordinates refer to the EXIF-oriented photo."""
import json
from math import ceil, floor

from PIL import Image, ImageChops, ImageFilter

TARGET = .38
MAX_AUTO_HEIGHT = .50


def arrangements(geometry, layout, row, photo_size=None):
    if layout:
        return [(layout, row)]
    _, w, h = geometry
    if row or w >= 1.3*h:
        choices = [('top', True), ('bottom', True)]
    elif h >= 1.3*w:
        choices = [('left', False), ('right', False)]
    else:
        choices = [('top', False), ('bottom', False)]
    if not photo_size:
        return choices[:1]
    if not row and photo_size[0] < photo_size[1] and choices[0] != ('top', False):
        choices.append(('top', False))
    return choices


def regions(path, size):
    if not path:
        return []
    entries = json.loads(path.read_text(encoding='utf-8-sig'))
    boxes = []
    if not isinstance(entries, list):
        raise ValueError('避让区域应为矩形列表。')
    w, h = size
    for box in entries:
        if (not isinstance(box, list) or len(box) != 4 or
                not all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            raise ValueError('避让矩形应为归一化的 [左, 上, 右, 下]。')
        boxes.append((floor(box[0]*w), floor(box[1]*h), ceil(box[2]*w), ceil(box[3]*h)))
    return boxes


def fits(size, art_size, limit, avoid):
    w, h = size
    aw, ah = art_size
    limits = [limit] if limit else [(.64, min(v, MAX_AUTO_HEIGHT)) for v in (.38, .355, .40)]
    if avoid and not limit:
        limits.extend([(.48, .29), (.36, .22), (.25, .15)])
    seen = set()
    for mw, mh in limits:
        scale = min(w*mw/aw, h*mh/ah)
        dims = max(1, round(aw*scale)), max(1, round(ah*scale))
        if dims not in seen:
            seen.add(dims)
            yield dims


def is_corner(rect, size):
    x, y, w, h = rect
    W, H = size
    return (x < .12*W or x+w > .88*W) and (y < .12*H or y+h > .88*H)


def offsets(n, length, center):
    if center is not None:
        return [max(0, min(n-length, round(n*center-length/2)))]
    pad = min(round(n*.025), (n-length)//2)
    return sorted({round(pad+(n-length-2*pad)*i/20) for i in range(21)})


def background(photo, ink):
    thumb = photo.convert('L')
    thumb.thumbnail((300, 300))
    grad = ImageChops.subtract(thumb.filter(ImageFilter.MaxFilter(3)),
                               thumb.filter(ImageFilter.MinFilter(3)))
    lum = Image.new('RGB', (1, 1), ink).convert('L').getpixel((0, 0))
    return thumb, grad, lum


def samples(art, text_boxes, dims, size, thumb):
    """Keep labels separate from large values so one bad label affects the score."""
    dx, dy = [a*b/c for a, b, c in zip(dims, thumb.size, size)]
    groups = []
    for x, y, w, h in text_boxes:
        groups.append([(int((x+w*(i+.5)/8)*dx), int((y+h*(j+.5)/3)*dy))
                       for i in range(8) for j in range(3)])
    alpha = art.getchannel('A').resize((40, 32))
    route = [(int((i+.5)/40*dx), int((j+.5)/32*dy))
             for i in range(40) for j in range(32) if alpha.getpixel((i, j)) > 12]
    return groups, route


def choose(bg, size, art, text_boxes, center, fit, shade, avoid):
    thumb, grad, lum = bg
    pixels, edges = thumb.load(), grad.load()
    W, H = size
    tw, th = thumb.size
    cx, cy = center or (None, None)
    best = None
    for w, h in fits(size, art.size, fit, avoid):
        groups, path = samples(art, text_boxes, (w, h), size, thumb)
        label_px = min((b[3]*h for b in text_boxes), default=None)
        for x in offsets(W, w, cx):
            for y in offsets(H, h, cy):
                rect = x, y, w, h
                if not center and is_corner(rect, size) and w*h < .25*W*H:
                    continue
                if any(x < r and x+w > l and y < b and y+h > t for l, t, r, b in avoid):
                    continue
                left, top = int(x*tw/W), int(y*th/H)

                def measure(points):
                    total = texture = 0
                    for i, j in points:
                        pos = min(tw-1, left+i), min(th-1, top+j)
                        total += pixels[pos]
                        texture += edges[pos]
                    return total/max(1, len(points)), texture/max(1, len(points))

                base, detail = measure(path)
                readings = [measure(g) for g in groups] or [(base, detail)]
                amount = shade
                if amount is None:
                    light = max(v for v, _ in readings)
                    amount = round(min(.35, max(.10, (light-105)/200)), 2) if lum > 175 else 0
                gaps = [abs(lum-(v*(1-amount)+18*amount)) for v, _ in readings]
                costs = [255-min(135, gap)+1.25*texture for gap, (_, texture) in zip(gaps, readings)]
                score = .52*max(costs) + .48*sum(costs)/len(costs) + .70*detail
                score += 75*((x+w/2)/W-.5)**2 + 300*((y+h/2)/H-.52)**2
                score += 240*abs(h/H-TARGET)
                if label_px is not None:
                    score += 8*max(0, 8-label_px)
                if best is None or score < best[0]:
                    best = score, rect, amount, label_px, min(gaps)
    return best


def audit(plan, size, protected, manual):
    _, rect, shade, label_px, gap = plan
    x, y, w, h = rect
    W, H = size
    warnings = []
    if not .35 <= h/H <= .405:
        warnings.append('实际贴纸高度偏离约 35%–40% 的偏好范围，请检查画面比例或避让区域。')
    if label_px is not None and label_px < 8:
        warnings.append('最小文字高度不足 8 像素，请检查可读性。')
    if gap < 90:
        warnings.append('文字或贴纸局部亮度差较小，请检查配色与背景。')
    if is_corner(rect, size) and w*h < .25*W*H:
        warnings.append('显式位置使小贴纸落在角落。')
    if h/H > MAX_AUTO_HEIGHT:
        warnings.append('指定尺寸超过画面高度的 50%。')
    return dict(width_ratio=round(w/W, 5), height_ratio=round(h/H, 5),
                area_ratio=round(w*h/(W*H), 5), shade=shade,
                min_text_height_px=round(label_px, 2) if label_px is not None else None,
                estimated_luma_gap=round(gap, 1), corner=is_corner(rect, size),
                protected_regions=len(protected), protected_overlap=0 if protected else None,
                explicit_fit=manual, warnings=warnings)
