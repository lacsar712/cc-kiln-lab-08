#!/usr/bin/env python3
"""双席并发抢写最低硬度（kiln-08 骨签：硬度改写互斥）。

隔离临时库开两条会话（线程）同键抢改「最低硬度」，
打印一胜一败裁定与争用败绩，随后复跑窑火 pytest。

用法（隔离模式）：
  python3 -I scripts/双席争用.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="kiln-d8-"))
os.environ.setdefault("夹具目录", str(ROOT / "fixtures"))
sys.path.insert(0, str(BACKEND))

from app.db import 库路径  # noqa: E402
from app.seed import 确保种子  # noqa: E402
from app.services import 硬度互斥 as 互斥服  # noqa: E402
from app.services import 窑规 as 窑规服  # noqa: E402


def 双席抢写() -> dict:
    确保种子()
    键 = 互斥服.硬度键
    v0 = 互斥服.读快照(键)["版本"]
    屏障 = threading.Barrier(2)
    收口: dict[str, dict] = {}

    def 抢(席: str, 求值: str) -> None:
        屏障.wait()
        try:
            r = 互斥服.改硬度(键, 求值, v0, 改者=席)
            收口[席] = {"结局": "胜", "值": r["现值"], "版本": r["版本"]}
        except Exception as exc:  # noqa: BLE001
            收口[席] = {
                "结局": "败",
                "错误": str(exc),
                "匣册编号": getattr(exc, "匣册编号", ""),
            }

    t甲 = threading.Thread(target=抢, args=("甲席", "7.6"))
    t乙 = threading.Thread(target=抢, args=("乙席", "8.4"))
    t甲.start()
    t乙.start()
    t甲.join(15)
    t乙.join(15)
    return 收口


def main() -> int:
    print(f"库路径: {库路径}")
    收口 = 双席抢写()
    print("=== 双席收口 ===")
    for 席, r in 收口.items():
        print(f"{席}: {r}")
    胜 = [s for s, r in 收口.items() if r["结局"] == "胜"]
    败 = [s for s, r in 收口.items() if r["结局"] == "败"]
    assert len(胜) == 1 and len(败) == 1, f"互斥裁定异常：{收口}"
    print(f"裁定：胜席={胜[0]} 败席={败[0]}（一胜一败，无互盖）")

    print("\n=== 争用痕（操作痕轨，可分查）===")
    for 痕 in 互斥服.争用痕():
        print(痕)
    print("\n=== 改硬匣册（旁路轨，落库=否）===")
    for 影 in 互斥服.匣册列表():
        print(影)
    print(f"\n正式簿现值（贯验同键读此）: {窑规服.浮值('最低硬度')}")
    assert all(not 影["落库"] for 影 in 互斥服.匣册列表()), "败影不得落正式簿"

    print("\n=== 复跑窑火 pytest ===")
    rc = subprocess.call(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(BACKEND),
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
