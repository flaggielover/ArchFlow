"""合成住宅平面与固定扰动。不导入 repair，也不调用其中任何判断。全部数据由程序生成，不是真实建筑。

真值单独返回，只供 study.py 计分。
"""
import math
import random

CREATED = "2026-12-25T00:00:00Z"
THICK = 200


def _source():
    return {"method": "detected", "ref": "synthetic", "confidence": None}


def wall(k, a, b, thickness=THICK, locked=False):
    return {"wall_id": f"wal_{k:0>8}", "start": [float(v) for v in a], "end": [float(v) for v in b],
            "thickness": thickness, "locked": locked, "provenance": _source(), "review": "unreviewed"}


def opening(k, kind="door", host=None, interval=None, locked=False):
    return {"opening_id": f"opn_{k:0>8}", "kind": kind, "host_wall_id": host and f"wal_{host:0>8}",
            "interval": interval and {"from": interval[0], "to": interval[1]}, "locked": locked,
            "provenance": _source(), "review": "unreviewed"}


def plan(walls, openings=(), unit="mm"):
    return {"contract": "plan", "contract_version": "1.0", "plan_id": "pln_synthetic", "version": 1,
            "parent_version": None, "project_id": "prj_synthetic", "source_view_id": None, "unit": unit,
            "calibration": None, "metric_source": "manual_dimension" if unit == "mm" else None, "state": "draft",
            "walls": list(walls), "openings": list(openings), "rooms": [], "relations": [], "created_at": CREATED}


def turned(point, angle, shift=(0, 0)):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [c * point[0] - s * point[1] + shift[0], s * point[0] + c * point[1] + shift[1]]


def house(seed, noise):
    """一套三室平面：外墙四边（一半样例切一个斜角），一道通长内墙，一道 T 形内墙，再整体旋转。

    每道内墙一个门，南墙一个入户门，北墙一扇窗，另随机加断墙。扰动概率写死在这里，不随结果调整：
    门宽 800–1000（两成为 500–580 的窄门）。门符号七成正常，两成缺失，一成有两个互相矛盾的符号。
    断墙一半宽 60–400，一半与门等宽。断墙处一成有误报的门符号。墙端四成缩短半个墙厚。
    """
    r = random.Random(seed)
    w, h = r.uniform(8000, 12000), r.uniform(6500, 9000)
    mx, my = r.uniform(0.4, 0.6) * w, r.uniform(0.4, 0.6) * h
    cut = r.uniform(1200, 2000) if r.random() < 0.5 else 0
    slope = r.uniform(0.5, 1.6)
    lines = {"south": ((0, 0), (w, 0)), "east": ((w, 0), (w, h - cut * slope)), "north": ((w - cut, h), (0, h)),
             "west": ((0, h), (0, 0)), "inner": ((mx, 0), (mx, h)), "tee": ((mx, my), (w, my))}
    if cut:
        lines["slant"] = ((w, h - cut * slope), (w - cut, h))
    angle, shift = r.uniform(0, 360), (r.uniform(-5000, 5000), r.uniform(-5000, 5000))
    faces = 3
    names = {}

    def new_id():
        while True:
            k = "".join(r.choices("0123456789abcdefghijklmnopqrstuvwxyz", k=10))
            if k not in names:
                return k

    def span(name, wide, lo, hi):
        """在墙上 [lo, hi] 比例范围内放一个宽为 wide 的区间。"""
        size = math.dist(*lines[name])
        a = r.uniform(lo * size, hi * size - wide)
        return a, a + wide

    def door():
        return r.uniform(500, 580) if r.random() < 0.2 else r.uniform(800, 1000)

    cuts = {k: [] for k in lines}
    cuts["south"].append(("door", span("south", door(), 0.08, 0.32)))
    cuts["inner"].append(("door", span("inner", door(), 0.08, 0.32)))
    cuts["tee"].append(("door", span("tee", door(), 0.15, 0.45)))
    for name, lo, hi in (("south", 0.68, 0.92), ("inner", 0.68, 0.92), ("tee", 0.6, 0.9), ("east", 0.08, 0.32), ("west", 0.4, 0.6)):
        if r.random() < 0.4:
            wide = r.uniform(60, 400) if r.random() < 0.5 else door()
            cuts[name].append(("break", span(name, wide, lo, hi)))
    walls, openings, places = [], [], {}
    truth = {"faces": faces, "gaps": [], "walls": {}, "slant": {}, "hosts": {}}

    def at(name, t):
        (x0, y0), (x1, y1) = lines[name]
        size = math.dist((x0, y0), (x1, y1))
        return x0 + (x1 - x0) * t / size, y0 + (y1 - y0) * t / size

    def place(q, jitter=True):
        q = turned(q, angle, shift)
        return [v + r.uniform(-noise, noise) for v in q] if jitter else q

    def sign(name, kind, a, b):
        k = new_id()
        names[k] = name
        openings.append(opening(k, kind))
        places[f"opn_{k}"] = [place(at(name, a)), place(at(name, b))]
        return f"opn_{k}"

    for name in lines:
        size = math.dist(*lines[name])
        edge = 0.0
        ends = []
        for kind, (a, b) in sorted(cuts[name], key=lambda c: c[1]):
            ends.append((edge, a))
            edge = b
            truth["gaps"].append({"kind": kind, "mid": place(at(name, (a + b) / 2), False), "width": b - a})
            roll = r.random()
            if kind == "door" and roll < 0.7 or kind == "break" and roll < 0.1:
                sign(name, "door", a, b)
            elif kind == "door" and roll >= 0.9:
                sign(name, "door", a, b)
                sign(name, "window", a, b)
        ends.append((edge, size))
        for a, b in ends:
            if a == 0 and r.random() < 0.4:
                a += THICK / 2
            if b == size and r.random() < 0.4:
                b -= THICK / 2
            k = new_id()
            names[k] = name
            p, q = place(at(name, a)), place(at(name, b))
            if r.random() < 0.5:
                p, q = q, p
            walls.append(wall(k, p, q))
            truth["walls"][f"wal_{k}"] = name
            if name == "slant":
                (x0, y0), (x1, y1) = lines[name]
                truth["slant"][f"wal_{k}"] = math.degrees(math.atan2(y1 - y0, x1 - x0)) + angle
    a, b = span("north", 1200, 0.3, 0.7)
    truth["hosts"][sign("north", "window", a, b)] = "north"
    r.shuffle(walls)
    r.shuffle(openings)
    return plan(walls, openings), places, truth
