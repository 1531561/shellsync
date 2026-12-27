"""Conservative straight track guard for the isolated EDA demo."""
from math import isfinite


class TrackConflict(ValueError):
    pass


def intersects(line, box):
    """Clip the line centre to a box enlarged by half the trace width."""
    values = [line.get(k) for k in ("startX", "startY", "endX", "endY", "width")]
    if len(box) != 4 or any(type(v) not in (int, float) or not isfinite(v)
                            for v in values + list(box)):
        raise ValueError("Invalid trace or region coordinates")
    x, y, u, v, width = [n * 0.0254 for n in values]
    if width <= 0 or box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("Invalid width or region")
    margin = width / 2 + 1e-9
    enter, leave = 0.0, 1.0
    for start, end, low, high in ((x, u, box[0], box[2]), (y, v, box[1], box[3])):
        low, high = low - margin, high + margin
        if start == end:
            if not low <= start <= high:
                return False
            continue
        a, b = sorted(((low-start)/(end-start), (high-start)/(end-start)))
        enter, leave = max(enter, a), min(leave, b)
        if enter > leave:
            return False
    return True


def guard(tracks, zones, layer=1):
    for uid, line in tracks:
        if line["layerId"] != layer:
            continue
        for zone in zones:
            if intersects(line, zone["xyxy_mm"]):
                raise TrackConflict(f"磁铁 {zone['magnet']} 禁布区接触第 {layer} 层走线 "
                                    f"{uid}，网络 {line.get('netName')}")
