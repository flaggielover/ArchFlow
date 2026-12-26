"""R03a · 已获许可的本机正投影 PNG。纯像素分析，不读文件名、标注或联网。"""
from hashlib import sha256
from io import BytesIO
from math import atan2, degrees, hypot
import warnings
import zlib

import cv2
import numpy as np
from PIL import Image

REVISION = "orthographic-lines-v2"
KINDS = ("平面", "立面", "剖面", "轴测", "混合版面", "弃判")


def _scanlines(raw, w, h):
    # PNG 的块 CRC 不能证明 IDAT 含有全部行。这里仅支持非交错 8 位图。
    if raw[24] != 8 or raw[25] not in (0, 2) or raw[28] != 0:
        raise ValueError("需要非交错的 8 位图像")
    row = 1 + w*(1 if raw[25] == 0 else 3)
    size = h*row
    at = 8
    stream = zlib.decompressobj()
    written = 0
    while at+12 <= len(raw):
        length = int.from_bytes(raw[at:at+4], "big")
        tag = raw[at+4:at+8]
        end = at+12+length
        if end > len(raw):
            break
        if tag == b"IDAT":
            block = stream.decompress(raw[at+8:end-4], size-written+1)
            if (written+len(block) > size or stream.unused_data or stream.unconsumed_tail
                    or any(b > 4 for b in block[(-written) % row::row])):
                raise ValueError("PNG 像素流无效")
            written += len(block)
        if tag == b"IEND":
            if (end == len(raw) and raw[at:] == b"\0\0\0\0IEND\xaeB`\x82"
                    and stream.eof and written == size):
                return
            break
        at = end
    raise ValueError("PNG 像素流不完整")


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
                _scanlines(raw, w, h)
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            if im.getexif().get(274, 1) != 1:
                raise ValueError("需要方向明确的图片")
            im.load()
            return np.asarray(im.convert("L"))
    except (OSError, SyntaxError, zlib.error, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("PNG 读取失败") from exc


def _measure(gray):
    # 按强边缘裁切后重建固定小边距。紧贴图框的内容用边界复制，避免人为加框。
    frame = cv2.boundingRect(cv2.Canny(gray, 40, 90))
    left, top, fw, fh = frame
    if min(fw, fh) >= 32:
        gray = gray[max(0,top-3):top+fh+3, max(0,left-3):left+fw+3]
    h, w = gray.shape
    scale = min(1., 640 / max(w, h))
    img = cv2.resize(gray, (max(1,round(w*scale)), max(1,round(h*scale))), interpolation=cv2.INTER_AREA)
    img = cv2.copyMakeBorder(img, 4, 4, 4, 4, cv2.BORDER_REPLICATE)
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
    joined = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((1, max(3,w//55)), np.uint8))
    long_edges = cv2.morphologyEx(joined, cv2.MORPH_OPEN, np.ones((1,max(5,w//5)), np.uint8))
    rows = np.flatnonzero(np.count_nonzero(long_edges, axis=1) >= w*.52)
    bands = [] if not rows.size else np.split(rows, np.where(np.diff(rows) > .035*h)[0]+1)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    stats = cv2.connectedComponentsWithStats((closed == 0).astype(np.uint8), connectivity=4)[2]
    levels = [float(np.mean(b)) for b in bands]
    cols = np.flatnonzero(np.count_nonzero(edges, axis=0) >= h*.65)
    dividers = [] if not cols.size else np.split(cols, np.where(np.diff(cols) > .035*w)[0]+1)
    verticals = [float(np.mean(c)) for c in dividers]
    def regular(values):
        if len(values) < 4:
            return False
        steps = np.diff(values)
        return bool(np.std(steps)/np.mean(steps) < .1)
    inset = bays = 0
    for x, y, width, height, area in stats[1:]:
        if (x and y and x+width < w and y+height < h and .035*w <= width <= .30*w
                and .04*h <= height <= .53*h and area >= .75*width*height):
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
    return dict(frame=list(frame), aspect=round(fw/max(fh, 1), 4), vertical_dividers=len(verticals),
                uniform_grid=regular(verticals) and regular(levels), directions=directions, segments=0 if lines is None else int(lines.size//4),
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
    if min(d["rising"], d["falling"]) >= .12 and d["vertical"] >= .08 and d["horizontal"] < .32:
        return "轴测", "两个相反的斜向线族与竖向线共同出现，需排除透视图"
    if min(d["horizontal"], d["vertical"]) < .13 or d["horizontal"] + d["vertical"] < .85:
        return "弃判", "主线方向不能支持正投影视图判断"
    if features["uniform_grid"]:
        return "弃判", "横竖间距均匀，需排除表格和规则网格"
    inset, bays = features["inset_rectangles"], features["full_height_bays"]
    if len(bands) >= 3:
        if inset >= 4 and inset > 2*bays and bays < 3:
            return "立面", "多道水平带之间出现重复的内嵌矩形，可能是窗格"
        if (bays >= 4 and bays > 2*inset and features["aspect"] >= 1.6
                and 3 <= len(bands) <= 6 and min(np.diff(bands)) >= .7*max(np.diff(bands))):
            return "剖面", "多层之间有重复的通高空腔，需核对剖切线"
    if (.6 <= features["aspect"] <= 1.55 and height >= .78 and width >= .6
            and features["segments"] >= 15 and features["vertical_dividers"] >= 3
            and 2 <= len(bands) <= 5 and inset < 3
            and (len(bands) == 2 or min(np.diff(bands)) < .8*max(np.diff(bands)))):
        return "平面", "多个贯通纵向分隔与横向分隔交叉，需排除表格和立面"
    if len(bands) >= 3:
        return "弃判", "分层明确，其他证据不足以区分剖面与立面"
    return "弃判", "正交线同时符合多类视图，需人工分区或复核"


def recognize(raw, *, single_view=False):
    """上层核验来源与权限后传入原始字节。输出不含路径、图像或人工标签。"""
    gray = _pixels(raw)
    evidence = _measure(gray)
    kind, reason = _decide(evidence) if single_view is True else ("弃判", "须先复核是否单幅视图，拼版须按分区输入")
    return dict(id=sha256(raw).hexdigest(), method=REVISION, category=kind, reason=reason,
                single_view_confirmed=single_view is True, width=gray.shape[1], height=gray.shape[0], evidence=evidence, reviewed=False)


def recognize_grid(panels):
    """已由上层给定分区的 2×2 拼版，按行优先，不猜测未知切线。"""
    if not isinstance(panels, (list, tuple)) or len(panels) != 4:
        raise ValueError("需要四个已分区的原件")
    parts = [recognize(p, single_view=True) for p in panels]
    ids = [part["id"] for part in parts]
    key = sha256("|".join(["grid2x2-v1", *ids]).encode()).hexdigest()
    return dict(id=key, method=REVISION, category="弃判", reviewed=False, layout="grid2x2-v1",
                reason="拼版不应按单一视图分类，分区结果分别保留", panels=parts)


def compare(predictions, answers):
    """对照经上层校验的独立盲标。未裁定或弃判不能被当成命中。"""
    def index(items, software=False):
        if not isinstance(items, (list, tuple)):
            raise ValueError("需要记录列表")
        out = {}
        for item in items:
            if not isinstance(item, dict) or not {"id", "category"} <= item.keys():
                raise ValueError("记录字段缺失")
            key = item["id"]
            if (not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key)
                    or key in out or item["category"] not in KINDS):
                raise ValueError("记录标识或图种无效")
            if software:
                if not all(isinstance(item.get(k), str) and item[k].strip() for k in ("method", "reason")):
                    raise ValueError("缺少识读依据与版本")
            elif "method" in item or "evidence" in item:
                raise ValueError("不能将软件记录作为人工答案")
            out[key] = item
        if not out:
            raise ValueError("记录为空")
        return out
    observed, human = index(predictions, True), index(answers)
    if observed.keys() != human.keys():
        raise ValueError("盲标与识读输入集合不一致")
    rows = []
    for key, entry in observed.items():
        label = human[key]["category"]
        guess = entry["category"]
        result = ("人工弃判" if label == "弃判" else
                  "拼版分区" if label == "混合版面" and guess == "弃判" and entry.get("layout") == "grid2x2-v1" else
                  "软件弃判" if guess == "弃判"
                  else "一致" if label == guess else "分歧")
        rows.append(dict(id=key, prediction=guess, annotation=label, result=result,
                         method=entry["method"], reason=entry["reason"],
                         annotation_reason=human[key].get("reason")))
    return rows
