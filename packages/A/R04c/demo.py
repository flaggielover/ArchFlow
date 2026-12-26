"""仅用自造几何演示四条离线链路，不接收用户图或外部模型。"""
import argparse
from base64 import b64encode
from html import escape
import json
from pathlib import Path

from PIL import Image, ImageDraw

from packages.B.R04a import common, rhino
from packages.B.R04b import sketchup
from .test_workflow import FIELDS, check_if, fx, project, rh, su, RHS, SUS


def house(case, meta):
    is_rh = case.startswith("RH")
    camera = (rhino if is_rh else sketchup).describe(meta)["camera"]
    size = RHS if is_rh else SUS
    w, d, h = (11400, 9600, 6000) if is_rh else (450, 380, 240)
    im = Image.new("RGB", size, "#edf1f0")
    pen = ImageDraw.Draw(im)

    def polygon(points, color):
        pts = [common.project(camera, meta["image_size"], (x*w, y*d, z*h)) for x, y, z in points]
        pen.polygon([tuple(v) for v in pts], fill=color, outline="#213e47", width=3)

    side = 0 if is_rh else 1
    polygon([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], "#e7ca9a")
    polygon([(side, 0, 0), (side, 1, 0), (side, 1, 1), (side, 0, 1)], "#af9277")
    polygon([(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], "#f9f5ea")
    door = (3600 if is_rh else 130)/w
    polygon([(door-.12, 0, 0), (door, 0, 0), (door, 0, .35), (door-.12, 0, .35)], "#644638")
    for level in (.12, .62):
        for x in (.08, .26, .44, .62, .80):
            if level < .5 and x < door:
                continue
            polygon([(x, 0, level), (x+.12, 0, level), (x+.12, 0, level+.23),
                     (x, 0, level+.23)], "#467784")
        for y in (.12, .41, .70):
            polygon([(side, y, level), (side, y+.17, level), (side, y+.17, level+.23),
                     (side, y, level+.23)], "#375c6a")
    return fx.png(im)


def demo(root):
    root.mkdir()
    flow, pid = project(root / "isolated")
    cards = []
    for case in ("RH-P", "RH-O", "SU-P", "SU-O"):
        is_rh = case.startswith("RH")
        host = "rhino" if is_rh else "sketchup"
        meta = rh(case) if is_rh else su(case)
        if is_rh:
            meta["variant_id"] = None
        meta["view_type"] = "perspective" if case.endswith("-P") else "axon"
        raw = house(case, meta)
        source = flow.archive.add(pid, raw, "drawing.png", "自制三维投影夹具", "self-test")
        view = flow.archive.register(pid, source["asset_id"], host, meta,
                                     fx.registered(raw), fx.anchors(case))
        fields = dict(FIELDS, view=view["view_type"], projection=view["projection"])
        brief = flow.templates.save(pid, fields)["brief"]
        key = flow.configure(pid, brief["design_brief_id"], 1, view["source_view_id"], 42)
        rec, _ = flow.submit(pid, key, case)
        result = flow.execute(pid, key, rec["run"]["run_id"], 1)
        if not result["result"]["simulated"] or check_if(flow, pid, brief, view, result):
            raise ValueError("模拟链路校验失败")
        standard = flow.archive.read(pid, view["normalization"]["asset_id"])[1]
        candidate = flow.archive.read(pid, result["output"]["asset_id"])[1]
        record = dict(case=case, mode="simulated", configuration=key, original=source, view=view,
                      snapshot=flow.configs.load(pid, key), record=result)
        (root / (case+".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        name = ("Rhino" if is_rh else "SketchUp") + (" · 透视" if case.endswith("-P") else " · 平行")
        cards.append("<section><h2>"+name+"</h2><div>")
        for label, data in zip(("原始投影", "标准图", "模拟输出"), (raw, standard, candidate)):
            cards.append('<figure><img alt="'+label+'" src="data:image/png;base64,'+
                         b64encode(data).decode("ascii")+'"><figcaption>'+label+'</figcaption></figure>')
        cards.append("</div><p>种子 42　·　提示 v1　·　第 1 次尝试　·　"+escape(case)+"　·　IF 校验通过</p></section>")
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>ArchFlow 住宅投影对照</title><style>
body{font:16px/1.55 'Microsoft YaHei',sans-serif;color:#143639;background:#ecf1ee;margin:4% auto;width:92%;max-width:1200px}
section{background:white;border-radius:12px;padding:16px 22px;margin:20px 0}
div{display:grid;gap:12px;grid-template-columns:repeat(3,1fr)}h2{font-size:18px}
figure{margin:0;text-align:center}img{width:100%;aspect-ratio:1;object-fit:contain;background:#fafafa}
figcaption,p{font-size:14px}p{color:#40625f}small{color:#8a4727}
@media(max-width:640px){div{grid-template-columns:1fr}}
</style><small>ARCHFLOW　/　离线模拟</small><h1>住宅投影与运行记录</h1>
四种输入均由软件按自造相机投影。模拟输出使用本机双色映射，仅核对流程，未调用实际宿主或生成模型。"""
    (root / "index.html").write_text(html+"".join(cards)+"</html>", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("new_directory", type=Path)
    demo(parser.parse_args().new_directory.absolute())
