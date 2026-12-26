"""R03a · 已获许可的本机正投影 PNG。纯像素分析，不读文件名、标注或联网。"""
from hashlib import sha256
from io import BytesIO
from math import atan2, degrees, hypot
import warnings

import cv2
import numpy as np
from PIL import Image

REVISION = "orthographic-lines-v1"
KINDS = ("平面", "立面", "剖面", "轴测", "混合版面", "弃判")


def _pixels(raw):
    if not isinstance(raw, bytes) or len(raw) > 16 * 1024**2:
        raise ValueError("无效或过大的图像")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=["PNG"]) as im:
                w, h = im.size
                if (im.mode not in ("L", "RGB") or im.is_animated or "transparency" in im.info
                        or min(w, h) < 96
                        or max(w, h) > 8192 or w*h > 12_000_000):
                    raise ValueError("需要方向明确、无透明层的单帧灰度或 RGB 图片")
                im.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            if im.getexif().get(274, 1) != 1:
                raise ValueError("需要方向明确的图片")
            im.load()
            return np.asarray(im.convert("L"))
    except (OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("PNG 读取失败") from exc


def _measure(gray):
    h, w = gray.shape
    scale = min(1., 640 / max(w, h))
    img = cv2.resize(gray, (round(w*scale), round(h*scale)), interpolation=cv2.INTER_AREA)
    h, w = img.shape
    edges = cv2.Canny(img, 40, 90)
    m = min(h, w)
    lines = cv2.HoughLinesP(edges.copy(), 1, np.pi/180, max(15, round(m*.075)),
                            minLineLength=max(14, round(m*.1)), maxLineGap=3)
    length = {k: 0. for k in ("horizontal", "vertical", "rising", "falling")}
    for x, y, u, v in ([] if lines is None else lines.reshape(-1, 4)):
        dx, dy = int(u-x), int(v-y)
        angle = degrees(atan2(abs(dy), abs(dx)))
        group = ("horizontal" if angle <= 5 else "vertical" if angle >= 85
                 else "rising" if dx*dy < 0 else "falling")
        length[group] += hypot(dx, dy)
    total = sum(length.values())
    directions = {k: round(v/max(1., total), 4) for k, v in length.items()}
    # 分离的长水平边聚成带，避免把同一楼板的上下沿当成两个楼层。
    rows = np.flatnonzero(np.count_nonzero(edges, axis=1) >= w*.55)
    bands = [] if not rows.size else np.split(rows, np.where(np.diff(rows) > .06*h)[0]+1)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    stats = cv2.connectedComponentsWithStats((closed == 0).astype(np.uint8), connectivity=4)[2]
    levels = [float(np.mean(b)) for b in bands]
    inset = bays = 0
    for x, y, width, height, area in stats[1:]:
        if (x and y and x+width < w and y+height < h and .035*w <= width <= .30*w
                and .065*h <= height <= .35*h and area >= .75*width*height):
            # 层间通高空腔与退离楼板的窗格都可能闭合，不能仅凭数量判断。
            for top, bottom in zip(levels, levels[1:]):
                if top < y+height/2 < bottom and bottom-top >= .12*h:
                    fraction = height/(bottom-top)
                    if .8 <= fraction <= 1.05 and abs(y-top) <= .15*(bottom-top):
                        bays += 1
                    elif fraction <= .72 and y > top and y+height < bottom:
                        inset += 1
                    break
    points = cv2.findNonZero(edges)
    _, _, bw, bh = cv2.boundingRect(points) if points is not None else (0, 0, 0, 0)
    return dict(directions=directions, segments=0 if lines is None else int(lines.size//4),
                edge_fraction=round(float(np.count_nonzero(edges))/edges.size, 5),
                span=[round(bw/w, 3), round(bh/h, 3)], inset_rectangles=inset, full_height_bays=bays,
                horizontal_bands=[round(y/h, 4) for y in levels])


def _decide(features):
    d = features["directions"]
    bands = features["horizontal_bands"]
    width, height = features["span"]
    if (features["segments"] < 8 or not .004 <= features["edge_fraction"] <= .2
            or min(width, height) < .25):
        return "弃判", "有效长线不足、边缘过密或图形范围过小"
    if min(d["rising"], d["falling"]) >= .12 and d["vertical"] >= .08 and d["horizontal"] < .25:
        return "轴测", "两个相反的斜向线族与竖向线共同出现，需排除透视图"
    if min(d["horizontal"], d["vertical"]) < .13 or d["horizontal"] + d["vertical"] < .85:
        return "弃判", "主线方向不能支持正投影视图判断"
    if len(bands) >= 3 and width > height*1.2:
        inset, bays = features["inset_rectangles"], features["full_height_bays"]
        if inset >= 4 and inset > 2*bays:
            return "立面", "多道水平带之间出现重复的内嵌矩形，可能是窗格"
        if bays >= 4 and bays > 2*inset:
            return "剖面", "多层之间有重复的通高空腔，需核对剖切线"
        return "弃判", "分层明确，但通高空腔和窗格证据不足以区分剖面与立面"
    if height >= .78 and width >= .6 and features["segments"] >= 15:
        return "平面", "正交分隔贯穿大部分画幅，未见宽幅分层形态"
    return "弃判", "正交线同时符合多类视图，需人工分区或复核"


def recognize(raw):
    """上层核验来源与权限后传入原始字节。输出不含路径、图像或人工标签。"""
    gray = _pixels(raw)
    evidence = _measure(gray)
    kind, reason = _decide(evidence)
    return dict(id=sha256(raw).hexdigest(), method=REVISION, category=kind, reason=reason,
                width=gray.shape[1], height=gray.shape[0], evidence=evidence, reviewed=False)


def recognize_grid(panels):
    """已由上层给定分区的 2×2 拼版，按行优先，不猜测未知切线。"""
    if not isinstance(panels, (list, tuple)) or len(panels) != 4:
        raise ValueError("需要四个已分区的原件")
    parts = [recognize(p) for p in panels]
    ids = [part["id"] for part in parts]
    key = sha256("|".join(["grid2x2-v1", *ids]).encode()).hexdigest()
    return dict(id=key, method=REVISION, category="弃判", reviewed=False,
                reason="拼版不应按单一视图分类，分区结果分别保留", panels=parts)


def compare(predictions, answers):
    """对照经上层校验的独立盲标。未裁定或弃判不能被当成命中。"""
    def index(items):
        out = {}
        for item in items:
            key = item["id"]
            if (not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key)
                    or key in out or item["category"] not in KINDS):
                raise ValueError("记录标识或图种无效")
            out[key] = item["category"]
        if not out:
            raise ValueError("记录为空")
        return out
    observed, human = index(predictions), index(answers)
    if observed.keys() != human.keys():
        raise ValueError("盲标与识读输入集合不一致")
    rows = []
    for key, guess in observed.items():
        label = human[key]
        result = ("人工弃判" if label == "弃判" else "软件弃判" if guess == "弃判"
                  else "一致" if label == guess else "分歧")
        rows.append(dict(id=key, prediction=guess, annotation=label, result=result))
    return rows
