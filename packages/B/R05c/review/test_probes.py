"""探针自身的测试：原生崩溃如何上报，FP32 诊断是否单独标明，版本不符是否拒绝。不需要联测目录、diffusers 或 torch。

运行：python -X utf8 -B packages/B/R05c/review/test_probes.py
"""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import common
import probe_cpu_precision
import probe_pr54

LINES = """dtype=torch.float16
latent.dtype==torch.float16
lat=x.half().cuda()
torch.cuda.synchronize()
torch.cuda.set_per_process_memory_fraction(base['fraction'])
peak=torch.cuda.max_memory_allocated()
isinstance(exc,torch.cuda.OutOfMemoryError)
"""


class Probes(unittest.TestCase):
    def parent(self, *options, code):
        seen, text = [], io.StringIO()

        def run(command, **_):
            seen.append((command, Path(command[-1]).is_dir()))
            return SimpleNamespace(returncode=code)
        with mock.patch.object(probe_pr54, "target", Path), mock.patch.object(probe_pr54.subprocess, "run", run), \
                mock.patch.object(sys, "argv", ["probe", "x", *options]), contextlib.redirect_stdout(text):
            result = probe_pr54.main()
        self.assertEqual(len(seen), 1)  # 崩溃后不自动重试，也不换精度
        self.assertTrue(seen[0][1])
        self.assertFalse(Path(seen[0][0][-1]).exists())  # 崩溃后也删除临时输出
        return result, text.getvalue(), seen[0][0]

    def test_native_crash_is_reported_and_never_replaced(self):
        for code in (-11, 0xC0000005, 0xC0000409, 0xC000001D, 3, 134):  # 段错误、访问冲突、快速失败、非法指令、abort
            result, text, command = self.parent(code=code)
            self.assertEqual(result, 3)
            self.assertIn("原生崩溃", text)
            self.assertIn("本次没有结论", text)
            self.assertIn("不能抵消这次失败", text)
            self.assertIn("fp16", command)
        for code in (0, 1, 2):
            result, text, _ = self.parent(code=code)
            self.assertEqual(result, code)
            self.assertNotIn("崩溃", text)

    def test_fp32_is_opt_in_and_labelled(self):
        result, text, command = self.parent("--precision", probe_pr54.FP32, code=0)
        self.assertEqual((result, text.count(probe_pr54.NOTE)), (0, 2))
        self.assertIn(probe_pr54.FP32, command)
        self.assertNotIn(probe_pr54.NOTE, self.parent(code=0)[1])

    def test_only_the_diagnostic_changes_precision(self):
        same, changed = probe_pr54.adapt(LINES, "fp16"), probe_pr54.adapt(LINES, probe_pr54.FP32)
        self.assertEqual((same.count("float16"), same.count(".half()")), (2, 1))
        self.assertNotIn("float16", changed)
        self.assertNotIn(".half()", changed)
        self.assertNotIn("torch.cuda", same + changed)
        for source, precision in ((LINES + "torch.cuda.new_call()", "fp16"), (LINES + "torch.float16", probe_pr54.FP32)):
            with self.assertRaises(AssertionError):
                probe_pr54.adapt(source, precision)

    def test_real_abort_is_told_apart_from_an_exception(self):
        for body, word in (("import os; os.abort()", "原生崩溃"), ("raise ValueError", "Python 异常"), ("pass", "正常")):
            code = subprocess.run([sys.executable, "-c", body], capture_output=True).returncode
            self.assertIn(word, probe_cpu_precision.outcome(code))

    def test_folders_are_left_out_of_reports(self):
        for path in (r"C:\Users\FAKE name\x\conv.py", "/home/FAKE/x/conv.py"):
            self.assertEqual(probe_cpu_precision.without_folders(f'  File "{path}", line 9 in f'), '  File "conv.py", line 9 in f')

    def test_other_versions_are_refused(self):
        text = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(text), self.assertRaises(SystemExit) as stop:
            common.target(folder)
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("历史探针", text.getvalue())


if __name__ == "__main__":
    unittest.main()
