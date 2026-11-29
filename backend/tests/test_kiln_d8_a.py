"""窑火失败测甲（kiln-08 骨签）：双席同改最低硬度，互斥坑须一胜一败。

无互斥时两次改写都显示保存成功、门槛互盖——本支先亮红。
见红后才准动窑规写口。
"""
from __future__ import annotations

import threading

import pytest

from app.seed import 确保种子
from app.services import 硬度互斥 as 互斥服
from app.services import 硬度尺 as 硬度尺服
from app.services import 窑规 as 窑规服

硬度键 = "最低硬度"


def test_双改硬度_一胜一败_败者亮红不占坑():
    确保种子()
    v0 = 互斥服.读快照(硬度键)["版本"]

    结果: dict[str, tuple] = {}
    屏障 = threading.Barrier(2)

    def 抢写(席: str, 值: str) -> None:
        屏障.wait()
        try:
            r = 互斥服.改硬度(硬度键, 值, v0, 改者=席)
            结果[席] = ("胜", r)
        except Exception as exc:  # noqa: BLE001 - 双席均要收口
            结果[席] = ("败", exc)

    t甲 = threading.Thread(target=抢写, args=("甲席", "7.1"))
    t乙 = threading.Thread(target=抢写, args=("乙席", "7.9"))
    t甲.start()
    t乙.start()
    t甲.join(10)
    t乙.join(10)

    胜席 = [席 for 席, 结局 in 结果.items() if 结局[0] == "胜"]
    败席 = [席 for 席, 结局 in 结果.items() if 结局[0] == "败"]
    assert len(胜席) == 1, f"互斥坑失效：胜席={胜席}（双改均保存成功即互盖）"
    assert len(败席) == 1, f"互斥坑失效：败席={败席}"

    败者异常 = 结果[败席[0]][1]
    assert "争用" in str(败者异常)
    assert getattr(败者异常, "匣册编号", None), "败者须带回匣册归档编号"

    # 正式簿只留首改值，版本只推进一格
    终值 = 窑规服.浮值(硬度键)
    assert 终值 in (7.1, 7.9)
    终快照 = 互斥服.读快照(硬度键)
    assert 终快照["版本"] == v0 + 1
    assert float(终快照["现值"]) == 终值

    # 败者留争用痕，且可分查、如实标记未入正式簿
    痕 = 互斥服.争用痕()
    assert len(痕) == 1
    assert 痕[0]["结果"] == "争用落败"
    assert 痕[0]["落库"] is False
    匣 = 互斥服.匣册列表()
    assert len(匣) == 1
    assert 匣[0]["键"] == 硬度键
    assert 匣[0]["落库"] is False

    # 贯验门槛与窑规正式簿同键，不读败者值、边界不漂
    预 = 硬度尺服.预检("CRV-青-A", 终值, 1.0)
    assert 预["硬度门槛"] == max(7.0, 终值)
    败者值 = 7.9 if 终值 == 7.1 else 7.1
    assert 预["硬度门槛"] != 败者值
