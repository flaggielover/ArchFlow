"""本机运行入口。仅在本次 Python 进程拦截网络，不修改主机配置。"""
import runpy
import site
import sys
from pathlib import Path


def isolate(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind"}:
        raise PermissionError("离线预检禁止网络访问")


if __name__ == "__main__":
    if not sys.flags.no_site or not sys.flags.isolated or not __debug__:
        raise SystemExit("请使用 python -I -S -B")
    sys.addaudithook(isolate)
    site.main()
    here = Path(__file__).resolve().parent
    mode = sys.argv.pop(1)
    if mode == "install":
        wheels = Path(sys.argv.pop(1)).resolve(strict=True)
        sys.argv = ["pip", "--isolated", "--disable-pip-version-check", "install",
                    "--no-index", "--no-cache-dir", "--only-binary=:all:", "--require-hashes",
                    "--find-links", str(wheels), "-r", str(here / "requirements.lock")]
        runpy.run_module("pip", run_name="__main__")
    elif mode == "check":
        sys.argv = ["pip", "--isolated", "--disable-pip-version-check", "check"]
        runpy.run_module("pip", run_name="__main__")
    elif mode == "test":
        from hashlib import sha256
        import fastapi, uvicorn, sqlalchemy, alembic, python_multipart
        import numpy, cv2, shapely, ezdxf, httpx, pytest
        from PIL import Image

        folder = here.parents[1] / "contracts/v1"
        expected = "5ffeb6b9f448af2a93774b736f3c2295aca4a7efe656f8f1a638733bb7561760"
        assert sha256((folder / "manifest.json").read_bytes()).hexdigest() == expected
        try:
            runpy.run_path(str(folder / "check.py"), run_name="__main__")
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise
        runpy.run_path(str(here / "restore.py"), run_name="__main__")
    else:
        raise SystemExit("install / check / test")
