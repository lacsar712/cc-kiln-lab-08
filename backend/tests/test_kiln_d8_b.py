"""窑火失败测乙（kiln-08 骨签）：败改影旁注不得粉饰为已落库绿。

败改影只进匣钵旁路账册；说明败绩区须如实写落败、未入正式簿。
旁注粉饰即本支亮红。
"""
from __future__ import annotations

import pytest

from app.seed import 确保种子
from app.services import 硬度互斥 as 互斥服
from app.services import 窑规 as 窑规服
from app.services import 说明 as 说明服

硬度键 = "最低硬度"


def test_败改影匣册不粉饰_说明留败绩():
    确保种子()
    v0 = 互斥服.读快照(硬度键)["版本"]

    互斥服.改硬度(硬度键, "7.3", v0, 改者="甲席")
    with pytest.raises(Exception, match="争用"):
        互斥服.改硬度(硬度键, "8.2", v0, 改者="乙席")

    # 匣册：败者改段可读，但必须红、必须标注未落正式簿
    匣 = 互斥服.匣册列表()
    assert len(匣) == 1
    影 = 匣[0]
    assert 影["键"] == 硬度键
    assert 影["求值"] == "8.2"
    assert 影["改者"] == "乙席"
    assert 影["结果"] == "争用落败"
    assert 影["落库"] is False
    assert "落败" in 影["状态"]

    # 正式簿仍是首改值，匣册求值不得污染正式列表
    assert 窑规服.浮值(硬度键) == 7.3
    正式行 = [r for r in 窑规服.列表() if r["键"] == 硬度键]
    assert len(正式行) == 1
    assert 正式行[0]["值"] == "7.3"

    # 争用痕与匣册可分查、编号对得上
    痕 = 互斥服.争用痕()
    assert len(痕) == 1
    assert 痕[0]["匣册编号"] == 影["编号"]

    # 说明败绩区：如实落败，禁出现已落库/成功类粉饰
    败绩 = 说明服.败绩区()
    assert any(("落败" in 条 and "未入正式簿" in 条) for 条 in 败绩)
    assert not any(("已落库" in 条 or "成功落库" in 条 or "保存成功" in 条) for 条 in 败绩)
