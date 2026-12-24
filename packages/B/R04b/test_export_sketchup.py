"""用替身跑一遍 SketchUp 导出脚本，检查字段、文件格式和收件核验能否衔接。

需要本机有 ruby 命令，没有时跳过。替身不能证明脚本在真实 SketchUp 中可用。
"""
import json
import math
from pathlib import Path
import shutil
import subprocess

from PIL import Image
import pytest

from packages.B.R04a import fixtures as fx, intake

RUBY = shutil.which("ruby")
pytestmark = pytest.mark.skipif(RUBY is None, reason="本机没有 ruby")


def export(tmp_path, scale=0, existing=0):
    images, out = tmp_path / "images", tmp_path / "out"
    images.mkdir()
    out.mkdir()
    # 脚本用 45 度，W710 用 45.24 度，所以透视图的点位要另算
    wider = math.tan(math.radians(45.23972989608086 / 2)) / math.tan(math.radians(22.5))
    for view, k in (("SU-P", wider), ("SU-O", 1)):
        points = [((x - 799.5) * k + 799.5, (y - 450.5) * k + 450.5) for x, y in (a["source"] for a in fx.anchors(view))]
        (images / f"{view}.png").write_bytes(fx.png(fx.drawing((1599, 901), points)))
    done = subprocess.run([RUBY, str(Path(__file__).with_name("fake_sketchup.rb")), str(out), str(images), str(scale), str(existing)],
                          capture_output=True)
    return done, out


@pytest.mark.parametrize("scale", [0, 1.25])  # 2025 以前，以及 2025 起的逻辑像素
def test_export_then_intake(tmp_path, scale):
    done, out = export(tmp_path, scale)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    data = intake.read(out / "measured.json")
    for name in data:
        shown = intake.read(out / f"{name}.view.json")
        with Image.open(out / f"{name}.png") as im:
            data[name] = {w["label"]: fx.centre(im, p) for w, p in zip(shown["world"], shown["host_points"])}
    (out / "measured.json").write_text(json.dumps(data), "utf-8")
    assert intake.main([str(out), str(out / "registration.json")]) == 0
    for name, projection in (("PERSP", "perspective"), ("PARALLEL", "orthographic")):
        row, result = intake.check(out, name, intake.read(out / "registration.json"))
        assert result["source_view"]["projection"] == projection and result["source_view"]["host"]["kind"] == "sketchup"
        assert row["host_vs_if_px"] < 0.001 and row["measured_vs_if_px"] < 1.1
    # 换掉模型文件后，整包不再成立
    (out / "house.skp").write_bytes(b"other")
    assert intake.main([str(out), str(out / "registration.json")]) == 1


def test_refuses_existing_model(tmp_path):
    done, out = export(tmp_path, existing=1)
    assert done.returncode != 0 and not list(out.iterdir())
