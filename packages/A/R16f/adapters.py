"""本机模拟适配器。没有真实模型入口。"""
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw
from packages.A.R02b.compiler import digest, validate, InvalidBrief

LINE = "cap_localline01"
BLOCK = "cap_localblock01"


def profile(cid):
    if cid not in (LINE, BLOCK):
        raise InvalidBrief({"/capability_id": "FIELD_UNSUPPORTED"})
    name = "line" if cid == LINE else "block"
    side = dict(name="width", type="integer", minimum=256, maximum=1024, allowed=None,
                default=640, support="supported")
    if cid == LINE:
        extra = dict(side, name="seed", minimum=0, maximum=4294967295, default=0)
    else:
        extra = dict(name="quality", type="string", minimum=None, maximum=None,
                     allowed=["low", "high"], default="low", support="supported")
    cap = dict(contract="capability", contract_version="1.0", capability_id=cid,
               adapter=dict(name=name, version="1.0"), provider="local", mode="simulated",
               model=dict(model_id="simulation-" + name, revision=None), base_weights=[],
               tasks=["text_to_image"], prompt_style="description", tokenizers=[],
               control_kinds=[], fields=[side, extra], billing="free", data_egress="none",
               evidence=dict(level="documented", ref="R16f 本地几何占位图",
                             checked_at="2026-12-23T16:05:00Z"))
    validate(cap, "capability")
    return cap


def prepare(cid, snapshot, options):
    cap = profile(cid)
    if snapshot["versions"]["capability"] != [cid, digest(cap)]:
        raise InvalidBrief({"/capability_id": "VERSION_STALE"})
    if snapshot["prompt"]["negative"] is not None:
        raise InvalidBrief({"/prompt/negative": "FIELD_UNSUPPORTED"})
    fields = {field["name"]: field for field in cap["fields"]}
    errors = {"/settings/" + key: "FIELD_UNSUPPORTED" for key in options if key not in fields}
    settings = []
    for name, f in fields.items():
        value = options.get(name, f["default"])
        path = "/settings/" + name
        if type(value) is not type(f["default"]):
            errors[path] = "PARAMETER_INVALID"
        elif (value not in f["allowed"] if f["allowed"] else not f["minimum"] <= value <= f["maximum"]):
            errors[path] = "FIELD_OUT_OF_RANGE"
        settings.append(dict(name=name, value=value, source="explicit" if name in options else "default"))
    if errors:
        raise InvalidBrief(errors)
    b = snapshot["brief"]
    return dict(task="text_to_image", capability_id=cid, source_view_id=None,
                input_asset_id=None, parent_result_id=None, controls=[], prompt=snapshot["prompt"],
                brief=dict(design_brief_id=b["design_brief_id"], version=b["version"]),
                settings=settings)


def _image(width, color, label):
    im = Image.new("RGB", (width, width * 5 // 8), color)
    draw = ImageDraw.Draw(im)
    draw.text((15, 12), "SIMULATION / " + label, fill="#223945", font_size=max(14, width // 32))
    return im, draw


def _lines(text, width, seed):
    im, draw = _image(width, "#e2efed", "LINE")
    shift = int(sha256(text.encode()).hexdigest()[:4], 16) + seed
    for n in range(7):
        x = width * (n + 1) // 10
        top = width * (22 + (shift >> n) % 16) // 100
        draw.rectangle((x, top, x + width // 5, width // 2), outline="#245565", width=2)
    return {"frame": im}


def _blocks(description, size, quality):
    im, draw = _image(size, "#f8eada", "BLOCK")
    count = 8 if quality == "high" else 5
    key = sha256(description.encode()).digest()
    for n in range(count):
        x = size * (n + 1) // (count + 2)
        top = size * (22 + key[n] % 19) // 100
        draw.rectangle((x, top, x + size // 7, size // 2), fill=["#bd7353", "#84584d"][n % 2])
    return [im]


def simulate(request):
    cid = request["capability_id"]
    cap = profile(cid)
    if (request["task"] != "text_to_image" or request["controls"] or
            any(request[k] is not None for k in ("source_view_id", "parent_result_id", "input_asset_id"))):
        raise InvalidBrief({"/task": "FIELD_UNSUPPORTED"})
    explicit = {s["name"]: s["value"] for s in request["settings"] if s["source"] == "explicit"}
    checked = prepare(cid, dict(versions=dict(capability=[cid, digest(cap)]),
                                brief=request["brief"], prompt=request["prompt"]), explicit)
    if request != checked:
        raise InvalidBrief({"/settings": "PARAMETER_INVALID"})
    text = request["prompt"]["positive"]
    settings = request["settings"]
    opts = {s["name"]: s["value"] for s in settings}
    if cid == LINE:
        image = _lines(text, opts["width"], opts["seed"])["frame"]
    else:
        image = _blocks(text, opts["width"], opts["quality"])[0]
    buf = BytesIO()
    image.save(buf, "PNG")
    return dict(png=buf.getvalue(), settings=[dict(name=k, value=v, known=True)
                                             for k, v in opts.items()])
