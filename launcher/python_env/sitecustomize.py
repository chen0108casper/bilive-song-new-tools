"""DSH 沙箱环境适配层（通过 PYTHONPATH 自动加载）

作用：
1. 把工作区里的 .pylibs 放到 sys.path 最前面（依赖装在 --target 目录，不走 venv）。
2. 绕过 DSH Windows 沙箱的一个限制：tempfile.mkdtemp() 创建的目录不可写
   （pip 解包 wheel、setuptools 构建都会踩到），改用 os.makedirs 建目录。
"""
import os
import random
import string
import sys
import tempfile

# ---------- 1. 依赖路径 ----------
_WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PYLIBS = os.path.join(_WS, ".pylibs")
if os.path.isdir(_PYLIBS) and _PYLIBS not in sys.path:
    sys.path.insert(0, _PYLIBS)


# ---------- 2. mkdtemp 兜底 ----------
def _safe_mkdtemp(suffix=None, prefix=None, dir=None):
    base = dir if dir is not None else tempfile.gettempdir()
    os.makedirs(base, exist_ok=True)
    for _ in range(10000):
        name = "".join(random.choices(string.ascii_lowercase + string.digits, k=10))
        path = os.path.join(base, (prefix or "tmp") + name + (suffix or ""))
        try:
            os.makedirs(path)
            return path
        except FileExistsError:
            continue
    raise FileExistsError("could not create temp dir")


tempfile.mkdtemp = _safe_mkdtemp
