"""争用失败测丙（kiln-08 骨签）：双席各留互异硬度门槛，分流可分查、禁合并。

无互斥时两席门槛互盖、只剩后写值——本支亦亮红。
定合入口后下游禁合并查询；贯验边界只认正式轨。
"""
from __future__ import annotations

import pytest

from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 硬度互斥 as 互斥服
from app.services import 硬度尺 as 硬度尺服
from app.services import 贯验 as 贯验服
from app.services import 窑规 as 窑规服

硬度键 = "最低硬度"


def test_双席互异门槛_正式匣册分流_贯验只读正式轨():
    确保种子()
    v0 = 互斥服.读快照(硬度键)["版本"]

    # 同版本双席抢写：甲胜乙败，两值互异且各留各轨
    互斥服.改硬度(硬度键, "7.4", v0, 改者="甲席")
    with pytest.raises(Exception, match="争用"):
        互斥服.改硬度(硬度键, "8.1", v0, 改者="乙席")

    正式行 = [r for r in 窑规服.列表() if r["键"] == 硬度键][0]
    匣 = 互斥服.匣册列表()
    assert len(匣) == 1
    影 = 匣[0]
    assert 正式行["值"] == "7.4"
    assert 影["求值"] == "8.1"
    assert 正式行["值"] != 影["求值"]
    assert 影["落库"] is False

    # 正式簿查不到败者值，匣册也不冒充实簿——分流禁合并
    assert "8.1" not in [r["值"] for r in 窑规服.列表()]
    assert all(r.get("落库") is False for r in 匣)

    # 快照版本即首改版本
    snap = 互斥服.读快照(硬度键)
    assert snap["版本"] == v0 + 1
    assert float(snap["现值"]) == 7.4

    # 贯验边界只认正式轨 7.4：7.6 介于两值之间，读败者 8.1 会误拒
    坯批服.新建(
        {"编号": "BP-D8", "釉系": "青瓷", "泥料": "高岭泥", "件数": 2}
    )
    工艺服.新建(
        {
            "编号": "CRV-D8",
            "名称": "争用测工艺",
            "峰值温度": 1240,
            "保温分钟": 30,
            "升温斜率": 2.0,
            "最低硬度": 6.0,
        }
    )
    入窑服.装载(
        {
            "编号": "IN-D8",
            "坯批编号": "BP-D8",
            "工艺编号": "CRV-D8",
            "窑位": "窑位-d8",
            "实测峰值": 1241,
        }
    )
    预 = 硬度尺服.预检("CRV-D8", 7.6, 1.0)
    assert 预["硬度门槛"] == 7.4
    assert 预["硬度过"] is True
    检 = 贯验服.提交(
        {"编号": "CK-D8", "入窑编号": "IN-D8", "硬度": 7.6, "色差": 1.0}
    )
    assert 检["结论"] == "合格"

    # 贯验落账后败者影依旧只在匣册、依旧未落库
    影再 = [r for r in 互斥服.匣册列表() if r["编号"] == 影["编号"]][0]
    assert 影再["落库"] is False
    assert 窑规服.浮值(硬度键) == 7.4
