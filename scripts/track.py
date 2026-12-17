"""Read an ordered GPX track. All distances and elevations use metres."""
from dataclasses import dataclass
from datetime import datetime, timezone
from math import asin, cos, isfinite, radians, sin, sqrt

from defusedxml import ElementTree as ET


def number(text):
    try:
        n = float(text)
    except (ValueError, TypeError):
        return None
    return n if isfinite(n) else None


def instant(text):
    if not text:
        return None
    try:
        t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    ele: float | None
    time: datetime | None


def read_gpx(path):
    root = ET.parse(path).getroot()
    if root.tag.split("}")[-1] != "gpx":
        raise ValueError("输入文件的根元素应为 gpx。")
    groups = [s.findall("{*}trkpt") for s in root.findall("{*}trk/{*}trkseg")]
    if not any(groups):
        groups = [r.findall("{*}rtept") for r in root.findall("{*}rte")]
    segments = []
    for group in groups:
        part = []
        for node in group:
            lat, lon = number(node.get("lat")), number(node.get("lon"))
            if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
                raise ValueError("GPX 中有无效经纬度，请检查原始轨迹点。")
            part.append(Point(lat, lon, number(node.findtext("{*}ele")),
                              instant(node.findtext("{*}time"))))
        if part:
            segments.append(part)
    if not any(len(s) > 1 for s in segments):
        raise ValueError("GPX 中找不到包含至少两个点的轨迹段或路线。")
    ext = root.find("{*}extensions")
    summary = {x.tag.split("}")[-1]: number(x.text) for x in ext} if ext is not None else {}
    return segments, summary


def haversine(a, b):
    k = (sin(radians(b.lat-a.lat)/2)**2 + cos(radians(a.lat)) *
         cos(radians(b.lat)) * sin(radians(b.lon-a.lon)/2)**2)
    return 12742017.6 * asin(sqrt(min(k, 1)))


def statistics(segments, ext, from_points=False):
    """Never connect different segments, even for elevation and time."""
    distance = gain = seconds = 0.0
    has_gain = has_time = True
    for seg in segments:
        for a, b in zip(seg, seg[1:]):
            distance += haversine(a, b)
            if a.ele is None or b.ele is None:
                has_gain = False
            else:
                gain += max(0.0, b.ele-a.ele)
        times = [p.time for p in seg if p.time is not None]
        if len(seg) < 2:
            continue
        if seg[0].time is None or seg[-1].time is None or any(
                x > y for x, y in zip(times, times[1:])):
            has_time = False
        else:
            seconds += (times[-1]-times[0]).total_seconds()
    derived = dict(distance_m=distance, gain_m=gain if has_gain else None,
                   duration_s=seconds if has_time else None)
    selected = derived.copy()
    source = {k: "points" if v is not None else "unavailable" for k, v in derived.items()}
    warnings = []
    if not from_points:
        for field, key in [("distance_m", "Distance"), ("gain_m", "ElevationGain")]:
            value = ext.get(key)
            if key not in ext:
                continue
            ref = derived[field]
            invalid = value is None or value < 0 or (value == 0 and key == "Distance")
            # Wide margins allow for GPS sampling, smoothing and elevation noise.
            if not invalid and field == "distance_m" and ref > 0:
                invalid = not .25 <= value / ref <= 4
            if not invalid and field == "gain_m":
                invalid = value > max(300, 5*ref) if ref is not None else value > max(500, 2*distance)
            if invalid:
                warnings.append(f"{key} 汇总值或单位异常，已回退到可用的分段数据。")
                continue
            selected[field] = value
            source[field] = "extensions/" + key
            if ref is None:
                warnings.append(f"{key} 缺少逐点数据佐证，请确认单位为米。")
        # TimeUsed is not a GPX standard. Check its unit against this export's
        # epoch fields or segment spans before interpreting it as milliseconds.
        used = ext.get("TimeUsed")
        if used is not None and used > 0:
            ms_epochs = (ext.get("BeginTime") or 0) > 1e11 and (ext.get("EndTime") or 0) > 1e11
            if has_time and seconds > 0:
                scale = 1000 if used / seconds > 100 else 1
            elif ms_epochs:
                scale = 1000
            else:
                scale = None
            if scale and (not seconds or not has_time or 0.1 <= used / scale / seconds <= 10):
                selected["duration_s"] = used / scale
                source["duration_s"] = "extensions/TimeUsed (" + ("ms" if scale == 1000 else "s") + ")"
        if "TimeUsed" in ext and not source["duration_s"].startswith("extensions"):
            warnings.append("TimeUsed 数值异常或单位不明，已忽略。")
    raw = {k: ext[k] for k in ("Distance", "ElevationGain", "TimeUsed") if k in ext}
    return dict(summary=raw, warnings=warnings, segments=len(segments), points=sum(map(len, segments)),
                selected=selected, source=source, from_points=derived)


def project(segments):
    """Local equirectangular coordinates, north up, preserving aspect ratio."""
    all_points = [p for seg in segments for p in seg]
    latitudes = [p.lat for p in all_points]
    middle = (min(latitudes) + max(latitudes)) / 2
    lon0 = all_points[0].lon
    multiplier = cos(radians(middle))
    xy = [[(((p.lon-lon0+180) % 360-180)*multiplier, middle-p.lat)
           for p in s] for s in segments]
    xs, ys = zip(*(p for s in xy for p in s))
    x0, y0 = min(xs), min(ys)
    w, h = max(xs)-x0, max(ys)-y0
    if max(w, h) < 1e-12:
        raise ValueError("轨迹点完全重合，无法生成路线轮廓。")
    return [[(x-x0, y-y0) for x, y in s] for s in xy], w, h
