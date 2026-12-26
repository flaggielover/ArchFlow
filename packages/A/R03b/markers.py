"""依据可见线段与闭合区域生成候选，坐标始终以原图像素计。"""
from hashlib import sha256
from io import BytesIO
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw

from packages.A.R03a.recognize import _pixels, recognize

REVISION = "visible-regions-v4"
COLORS = {"墙": "#ef4838", "开口": "#0074c8", "空间": "#00805c"}
LIMIT = 128


def _geometry(gray, view, frame=None):
    # 保留白底深色制图中未闭合的缺口，不补线、不做闭运算。
    image_h, image_w = gray.shape
    # 仅在有效图框内计算比例。连通域、支持像素和所有坐标仍基于原件。
    left, top, w, h = frame if frame is not None else (0, 0, image_w, image_h)
    ink = (gray < 128).astype(np.uint8)
    if not .002 <= ink[top:top+h, left:left+w].mean() <= .40:
        return [], "深色笔画比例不支持定位"
    if (np.count_nonzero(ink[:, 1:] != ink[:, :-1]) +
            np.count_nonzero(ink[1:] != ink[:-1])) > 250_000:
        return [], "碎线太多，需先复核"
    items = []
    if view == "平面":
        # 只保留连续粗笔画，避免跨越门洞连接两段。
        for horizontal in (True, False):
            length = max(18, round((w if horizontal else h)*.12)) | 1
            kernel = np.ones((1, length) if horizontal else (length, 1), np.uint8)
            runs = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel,
                                    borderType=cv2.BORDER_CONSTANT, borderValue=0)
            _, labels, stats, _ = cv2.connectedComponentsWithStats(runs, connectivity=4)
            for label, (x, y, dx, dy, _) in enumerate(stats[1:].tolist(), 1):
                long, short = (dx, dy) if horizontal else (dy, dx)
                if not 2 <= short <= long/8:
                    continue
                # 取每列（或每行）贯穿笔画厚度的交集，剔除墙角凸点，绝不跨缺口。
                region = labels[y:y+dy, x:x+dx] == label
                full = region.all(axis=0 if horizontal else 1)
                changes = np.flatnonzero(np.diff(np.r_[False, full, False]))
                for start, end in changes.reshape(-1, 2).tolist():
                    if end-start < max(length, 8*short):
                        continue
                    box = ((x+start, y, x+end, y+dy) if horizontal
                           else (x, y+start, x+dx, y+end))
                    items.append(("墙", box, "连续深色直线段", (end-start)*short))
    # 明亮连通区必须完全封闭、近矩形，且四侧都存在可见线条。
    # 贯穿整幅的横带更可能是楼板，拒绝把整层空腔标成开口。
    long_line = np.ones((1, max(5, w//5) | 1), np.uint8)
    # 同行长段累计只作否决证据，绝不填补中间的缺口或改变连通区。
    segments = cv2.morphologyEx(ink, cv2.MORPH_OPEN, long_line,
                                borderType=cv2.BORDER_CONSTANT, borderValue=0)
    horizontal_bands = np.count_nonzero(segments, axis=1) >= .52*w
    # 多个短段都达不到长段门槛时，只把接近满幅且两侧都有支撑的行作为排除证据。
    # 保持二值图不变，门洞和窗间隙不会被连起来。
    within = ink[:, left:left+w]
    edge = max(1, round(w*.04))
    almost_full = ((np.count_nonzero(within, axis=1) >= .86*w)
                   & within[:, :edge].any(axis=1) & within[:, -edge:].any(axis=1))
    horizontal_bands |= almost_full
    stats = cv2.connectedComponentsWithStats(1-ink, connectivity=4)[2]
    for x, y, dx, dy, area in stats[1:].tolist():
        right, bottom = x+dx, y+dy
        if (not x or not y or right >= image_w or bottom >= image_h or min(dx, dy) < 10
                or area != dx*dy or area < .001*w*h or max(dx, dy) > 8*min(dx, dy)):
            continue
        if view == "平面":
            if area < .01*w*h:
                continue
            kind = "空间"
        else:
            if (area > .12*w*h or dx > .45*w or dy > .45*h
                    or horizontal_bands[y-1] or horizontal_bands[bottom]):
                continue
            kind = "开口"
        items.append((kind, (x-1, y-1, right+1, bottom+1), "四侧封闭的亮矩形", area))
    if len(items) > LIMIT:
        return [], "候选过多，需分区复核"
    if not items:
        return [], "未见可可靠定位的连续笔画或封闭矩形"
    return sorted(items, key=lambda a: (a[1][1], a[1][0], a[0])), None


def locate(raw, *, single_view=False):
    """由调用方先核来源与单幅声明，图种必须由相同原件重算。"""
    source = recognize(raw, single_view=single_view)
    view = source["category"]
    result = dict(method=REVISION, image=source["id"], width=source["width"],
                  height=source["height"], view=view, upstream=source["method"],
                  single_view_confirmed=source["single_view_confirmed"],
                  view_reason=source["reason"], markers=[], abstention=None, reviewed=False)
    if view not in ("平面", "立面", "剖面"):
        result["abstention"] = source["reason"] if view == "弃判" else "斜向投影无法确定墙体和遮挡关系"
        return result
    items, result["abstention"] = _geometry(_pixels(raw), view, source["evidence"]["frame"])
    for kind, box, basis, count in items:
        identity = [REVISION, source["method"], source["id"], view, kind, box]
        key = sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
        result["markers"].append(dict(id=key, candidate=kind, box=list(box), basis=basis,
                                      supporting_pixels=count, reviewed=False))
    return result


def validate(raw, layer, *, single_view=False):
    """不信任图层内的声明或坐标，独立重算并返回新对象。"""
    fresh = locate(raw, single_view=single_view)

    def canonical(obj):
        return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":"))

    try:
        if canonical(layer) != canonical(fresh):
            raise ValueError("标记与原件、版本或单幅确认不符")
    except (TypeError, RecursionError) as exc:
        raise ValueError("图层格式无效") from exc
    return fresh


def overlay(raw, layer, *, single_view=False):
    """返回与原图同尺寸的透明定位层。颜色表示候选类型，不表示正确率。"""
    verified = validate(raw, layer, single_view=single_view)
    image = Image.new("RGBA", (verified["width"], verified["height"]))
    draw = ImageDraw.Draw(image)
    for mark in verified["markers"]:
        x, y, right, bottom = mark["box"]
        draw.rectangle((x, y, right-1, bottom-1), outline=COLORS[mark["candidate"]])
    stream = BytesIO()
    image.save(stream, "PNG")
    return stream.getvalue()
