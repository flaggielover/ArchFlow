"""从 CI 空目录预检产物构建，并只监听本机。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
RUNTIME = Path(sys.prefix).parent / "engineering/ci"
NODE = shutil.which("node")


def main(mode):
    if not NODE or not (RUNTIME / "node_modules").is_dir() or sys.prefix == sys.base_prefix:
        raise SystemExit("请使用 CI 预检环境中的 Python 和 Node")
    if mode not in ("run", "test", "backend", "frontend"):
        raise SystemExit("run | test | backend | frontend")
    if mode == "backend":
        import uvicorn
        uvicorn.run("backend:app", host="127.0.0.1", port=8787, access_log=False)
        return
    with tempfile.TemporaryDirectory(prefix="web-", dir=RUNTIME) as directory:
        folder = Path(directory)
        for filename in ("index.html", "main.ts", "style.css", "courtyard.svg",
                         "vite.config.mjs", "tsconfig.json", "serve.mjs"):
            shutil.copyfile(HERE / filename, folder / filename)
        tools = RUNTIME / "node_modules"
        tsc = tools / ".bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
        subprocess.run([str(tsc), "--noEmit"], cwd=folder, check=True)
        subprocess.run([NODE, str(tools / "vite/bin/vite.js"), "build"], cwd=folder, check=True)
        subprocess.run([NODE, "serve.mjs", mode, sys.executable, str(HERE)], cwd=folder, check=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "run")
