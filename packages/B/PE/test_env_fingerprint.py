"""不需要 GPU，也不需要安装推理依赖：python -B -m unittest -v"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import env_fingerprint as pe

GPU = "NVIDIA GeForce RTX 4060 Laptop GPU"


def windows_facts() -> dict:
    """按期望值虚构的 Windows 事实，只用来测规则，不是运行证据。"""
    pins = pe.load_pins()
    packages = {**pins["lock"], **pins["torch"], "pip": "24.0", "setuptools": "65.5.0"}
    return {
        "stable": {
            "location": "windows-gpu",
            "os": {"system": "Windows", "release": "11", "version": "10.0.0", "machine": "AMD64"},
            "python": {"implementation": "CPython", "version": "3.11.9"},
            "packages": packages,
            "gpu": [{"name": GPU, "driver": "0.0", "total_mib": 8188}],
            "torch": {"version": "2.6.0+cu124", "cuda": "12.4", "cudnn": 90100},
            "sysmem_policy": "unknown",
            "pins": {name: pe.text_sha256(pe.HERE / name)
                     for name in pe.PIN_FILES},
        },
        "observed": {
            "isolation": {"venv": True, "system_site": False, "user_site": False, "pythonpath_set": False},
            "dependency_conflicts": [],
            "gpu_status": "ok",
            "gpu_idle": [{"used_mib": 900, "free_mib": 7000, "utilization_pct": 2}] * 5,
            "probe": {"status": "ok", "import_error": None, "group_offload_api": True, "network_attempts": 0,
                      "cuda": {"error": None, "name": GPU, "roundtrip": True, "fp16_matmul": True}},
        },
    }


def put(facts, path, value):
    *parents, last = path.split("/")
    for key in parents:
        facts = facts[int(key)] if isinstance(facts, list) else facts[key]
    facts[last] = value


class Rules(unittest.TestCase):
    def failed(self, facts):
        return [c["id"] for c in pe.evaluate(facts, "windows-gpu", pe.load_pins()) if c["status"] != "pass"]

    def test_expected_facts_pass(self):
        self.assertEqual(self.failed(windows_facts()), [])

    def test_each_deviation_is_caught(self):
        cases = {
            "stable/os/system": ("Linux", "os"),
            "stable/python/version": ("3.11.18", "python"),
            "observed/isolation/system_site": (True, "isolated"),
            "observed/isolation/pythonpath_set": (True, "isolated"),
            "stable/packages/zipp": ("0.0", "full_lock"),
            "stable/packages/left-over": ("1.0", "full_lock"),
            "observed/dependency_conflicts": (["a: b>1, 实际 None"], "dependencies"),
            "observed/probe/import_error": ("ImportError", "imports"),
            "observed/probe/group_offload_api": (False, "imports"),
            "observed/probe/network_attempts": (1, "offline"),
            "stable/gpu/0/total_mib": (6144, "gpu"),
            "stable/gpu/0/name": ("另一块卡", "gpu"),
            "stable/gpu": ([], "gpu"),
            "observed/gpu_idle": ([{"used_mib": 1, "free_mib": 1, "utilization_pct": 11}], "gpu_idle"),
            "stable/torch/version": ("2.6.0+cpu", "torch_build"),
            "observed/probe/cuda": (None, "cuda"),
            "observed/probe/cuda/roundtrip": (False, "cuda"),
            "observed/probe/cuda/fp16_matmul": (False, "cuda"),
        }
        for path, (value, expected) in cases.items():
            with self.subTest(path=path, value=value):
                facts = copy.deepcopy(windows_facts())
                put(facts, path, value)
                self.assertEqual(self.failed(facts), [expected])

    def test_wrong_direct_pin_fails_both_lists(self):
        facts = windows_facts()
        facts["stable"]["packages"]["diffusers"] = "0.38.0"
        self.assertEqual(self.failed(facts), ["direct_pins", "full_lock"])

    def test_probe_crash_never_passes(self):
        for status in ("crash", "timeout"):
            facts = windows_facts()
            facts["observed"]["probe"] = {"status": status, "exit_code": None}
            checks = pe.evaluate(facts, "windows-gpu", pe.load_pins())
            self.assertEqual(pe.conclude(checks), "fail")

    def test_unreadable_utilization_is_not_a_pass(self):
        facts = windows_facts()
        facts["observed"]["gpu_idle"] = [{"used_mib": 1, "free_mib": 1, "utilization_pct": None}]
        self.assertEqual(pe.conclude(pe.evaluate(facts, "windows-gpu", pe.load_pins())), "incomplete")

    def test_cloud_profile_cannot_pass(self):
        facts = windows_facts()
        facts["stable"]["os"].update(system="Linux", machine="x86_64")
        self.assertEqual(pe.conclude(pe.evaluate(facts, "cloud-cpu", pe.load_pins())), "incomplete")


class Digest(unittest.TestCase):
    def test_order_does_not_matter_but_values_do(self):
        self.assertEqual(pe.fingerprint({"a": 1, "b": 2}), pe.fingerprint({"b": 2, "a": 1}))
        self.assertNotEqual(pe.fingerprint({"a": 1}), pe.fingerprint({"a": 2}))

    def test_float_is_rejected(self):
        with self.assertRaises(TypeError):
            pe.fingerprint({"a": [1.5]})

    def test_observed_values_do_not_change_fingerprint(self):
        first, second = windows_facts(), windows_facts()
        second["observed"]["gpu_idle"][0]["free_mib"] = 1
        self.assertEqual(pe.build_receipt(first, "windows-gpu")["env_ref"],
                         pe.build_receipt(second, "windows-gpu")["env_ref"])

    def test_crlf_checkout_gives_same_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            unix, dos = Path(folder, "a"), Path(folder, "b")
            unix.write_bytes(b"x\ny\n")
            dos.write_bytes(b"x\r\ny\r\n")
            self.assertEqual(pe.text_sha256(unix), pe.text_sha256(dos))


class Receipt(unittest.TestCase):
    def setUp(self):
        self.receipt = pe.build_receipt(windows_facts(), "windows-gpu")

    def test_untouched_receipt_verifies(self):
        self.assertEqual(self.receipt["conclusion"], "pass")
        self.assertEqual(pe.verify(json.loads(json.dumps(self.receipt))), [])

    def test_tampering_is_detected(self):
        edits = {
            "facts/stable/gpu/0/driver": ("9.9", "指纹与事实不符"),
            "facts/observed/probe/cuda/roundtrip": (False, "核对结果无法复现"),
            "conclusion": ("incomplete", "结论无法复现"),
            "tool_sha256": ("0" * 64, "采集所用脚本与本地脚本不同"),
        }
        for path, (value, problem) in edits.items():
            with self.subTest(path=path):
                changed = copy.deepcopy(self.receipt)
                put(changed, path, value)
                self.assertIn(problem, pe.verify(changed))

    def test_pin_names_are_fixed_before_any_file_is_read(self):
        def refingerprint(receipt):
            receipt["env_ref"] = "env:" + pe.fingerprint(receipt["facts"]["stable"])

        digest = "0" * 64
        good = self.receipt["facts"]["stable"]["pins"]
        cases = [
            {},
            {name: good[name] for name in pe.PIN_FILES[:2]},
            {**good, "extra.txt": digest},
            {**good, "../PE/lock.txt": digest},
            {**good, "/etc/hostname": digest},
            {**good, "C:\\Windows\\win.ini": digest},
            list(good),
            None,
        ]
        for pins in cases:
            with self.subTest(pins=pins):
                changed = copy.deepcopy(self.receipt)
                changed["facts"]["stable"]["pins"] = pins
                refingerprint(changed)
                with mock.patch.object(pe, "text_sha256", side_effect=AssertionError("不应读取文件")):
                    problems = pe.verify(changed)
                self.assertEqual(len(problems), 1)
                self.assertIn("依赖清单须恰好是", problems[0])

    def test_wrong_pin_digest_is_reported(self):
        changed = copy.deepcopy(self.receipt)
        changed["facts"]["stable"]["pins"]["lock.txt"] = "0" * 64
        self.assertIn("lock.txt 与本地文件不同", pe.verify(changed))

    def test_malformed_receipts_are_rejected_without_crashing(self):
        self.assertEqual(pe.verify([]), ["回执版本不受支持"])
        for path, value, problem in [
            ("profile", "unknown", "执行位置未知"),
            ("profile", ["windows-gpu"], "执行位置未知"),
            ("facts", None, "回执结构不完整，无法复算"),
            ("facts/observed", {}, "回执结构不完整，无法复算"),
            ("facts/stable/location", "cloud-cpu", "执行位置前后不一致"),
        ]:
            with self.subTest(path=path, value=value):
                changed = copy.deepcopy(self.receipt)
                put(changed, path, value)
                self.assertIn(problem, pe.verify(changed))

    def test_differences_name_the_field(self):
        other = copy.deepcopy(self.receipt["facts"]["stable"])
        other["torch"]["cudnn"] = 1
        self.assertEqual(pe.differences(self.receipt["facts"]["stable"], other), ["torch.cudnn: 90100 -> 1"])

    def test_private_values_block_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "r.json")
            self.receipt["facts"]["observed"]["note"] = r"C:\Users\Example\env"
            with mock.patch.object(pe, "private_tokens", return_value={"用户名": "example"}):
                with self.assertRaisesRegex(SystemExit, "用户名"):
                    pe.write_receipt(self.receipt, target)
            self.assertFalse(target.exists())

    def test_never_overwrites_and_never_writes_into_a_repository(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(pe, "private_tokens", return_value={}):
            target = Path(folder, "r.json")
            pe.write_receipt(self.receipt, target)
            with self.assertRaises(FileExistsError):
                pe.write_receipt(self.receipt, target)
            Path(folder, "repo", ".git").mkdir(parents=True)
            with self.assertRaisesRegex(SystemExit, "仓库"):
                pe.write_receipt(self.receipt, Path(folder, "repo", "sub", "r.json"))


class Processes(unittest.TestCase):
    def test_missing_failing_and_hanging_commands(self):
        self.assertEqual(pe.run(["pe-no-such-command"], 5), (None, ""))
        self.assertEqual(pe.run([sys.executable, "-c", "raise SystemExit(7)"], 30)[0], 7)
        self.assertEqual(pe.run([sys.executable, "-c", "import time; time.sleep(30)"], 1)[0], "timeout")

    def test_gpu_query_parsing(self):
        answers = iter([(0, f"{GPU}, 1.23, 8188\n")] + [(0, "900, 7000, 3\n")] * 4 + [(0, "900, 7000, [N/A]\n")])
        with mock.patch.object(pe, "run", side_effect=lambda *a, **k: next(answers)):
            gpu = pe.collect_gpu(sleep=lambda _: None)
        self.assertEqual(gpu["devices"], [{"name": GPU, "driver": "1.23", "total_mib": 8188}])
        self.assertEqual([s["utilization_pct"] for s in gpu["idle"]], [3, 3, 3, 3, None])

    def test_probe_blocks_network_but_allows_loopback(self):
        code = ("import socket, env_fingerprint as pe\n"
                "real = pe.json.dumps\n"
                "pe.json.dumps = lambda value: (pair(), outside(), real({**value, 'n': None}))[2]\n"
                "def pair():\n"
                "    s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen()\n"
                "    c = socket.socket(); c.connect(s.getsockname()); print('loopback ok')\n"
                "def outside():\n"
                "    try: socket.create_connection(('192.0.2.1', 80), 1)\n"
                "    except OSError as error: print(error)\n"
                "pe.probe_main()\n")
        done = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code], cwd=pe.HERE,
                              capture_output=True, encoding="utf-8", timeout=120)
        self.assertIn("loopback ok", done.stdout)
        self.assertIn("禁止联网", done.stdout)
        self.assertIn(pe.PROBE_MARK, done.stdout)


if __name__ == "__main__":
    unittest.main()
