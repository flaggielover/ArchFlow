"""使用独立数据库运行项目模块，工作台接入时复用 routes.install。"""
import argparse
from pathlib import Path
from shutil import copytree, which
import os
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

import uvicorn
from fastapi.staticfiles import StaticFiles

from .routes import local_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("--workbench", action="store_true")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    runtime = Path(sys.prefix).parent / "engineering/ci"
    if not args.data.is_absolute() or args.data.resolve().is_relative_to(here.parents[2]):
        parser.error("请使用仓库之外的专用本地绝对路径")
    if not (runtime / "node_modules").is_dir():
        parser.error("请使用 CI 虚拟环境")
    if any(runtime.glob("archflow-ui-*")):
        print("发现其他或上次留下的界面构建目录。确认服务已停止后再核查，程序不会自动删除。")
    with TemporaryDirectory(prefix="archflow-ui-", dir=runtime) as directory:
        dest = copytree(here / "ui", Path(directory) / "ui")
        tools = runtime / "node_modules"
        tsc = tools / ".bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
        subprocess.run([str(tsc), "--noEmit"], cwd=dest, check=True)
        subprocess.run([which("node"), str(tools / "vite/bin/vite.js"), "build"], cwd=dest, check=True,
                       env=dict(os.environ, VITE_WORKBENCH="1" if args.workbench else "0"))
        if args.workbench:
            from .workbench import create
            app = create(args.data)
        else:
            app = local_app(args.data, "local")
        app.mount("/", StaticFiles(directory=dest / "dist", html=True))
        # 本机小规模 HTTP 服务。Windows 下浏览器重置连接时避免 Proactor 卡在退出阶段。
        loop = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
        uvicorn.run(app, host="127.0.0.1", port=8789 if args.workbench else 8788,
                    access_log=False, loop=loop)


if __name__ == "__main__":
    # Uvicorn 退出后会重新发出信号。默认系统动作会跳过临时目录的清理。
    for event in (signal.SIGTERM, getattr(signal, "SIGBREAK", None)):
        if event is not None:
            signal.signal(event, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        pass
