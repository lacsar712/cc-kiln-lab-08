"""离线夹具：读 fixtures 造事故样本。"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from app.db import 夹具目录
from app.services import 入窑 as 入窑服
from app.services import 硬度互斥 as 互斥服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 旁路 as 旁路服
from app.services import 窑规 as 窑规服


def _读(名: str) -> dict:
    path = Path(夹具目录) / 名
    if not path.is_file():
        raise ValueError(f"夹具不存在：{名}")
    return json.loads(path.read_text(encoding="utf-8"))


def 装正常() -> dict:
    data = _读("入窑样例_正常.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    return 入窑服.装载(data["装载"])


def 造色差旁路() -> dict:
    data = _读("入窑样例_色差旁路.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    批 = 入窑服.装载(data["装载"])
    匣 = 旁路服.入匣(data["旁路"])
    return {"入窑": 批, "旁路": 匣}


def 造峰值不足() -> dict:
    """夹具意图：装载应被窑规峰值拦住。"""
    data = _读("入窑样例_峰值不足.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    try:
        入窑服.装载(data["装载"])
        return {"结果": "未拦住", "错误": None}
    except ValueError as exc:
        return {"结果": "已拦住", "错误": str(exc)}


def 造硬度双改() -> dict:
    """kiln-08 夹具：双会话同键抢改最低硬度，裁定一胜一败并输出争用败绩。"""
    键 = 互斥服.硬度键
    v0 = 互斥服.读快照(键)["版本"]
    原值 = 窑规服.浮值(键)
    屏障 = threading.Barrier(2)
    收口: dict[str, dict] = {}

    def 抢(席: str, 求值: str) -> None:
        屏障.wait()
        try:
            r = 互斥服.改硬度(键, 求值, v0, 改者=席)
            收口[席] = {"结局": "胜", "值": r["现值"], "版本": r["版本"]}
        except Exception as exc:  # noqa: BLE001 - 夹具需双席收口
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

    胜 = next((席 for 席, r in 收口.items() if r["结局"] == "胜"), "")
    败 = next((席 for 席, r in 收口.items() if r["结局"] == "败"), "")
    return {
        "键": 键,
        "原值": 原值,
        "依据版本": v0,
        "胜席": 胜,
        "败席": 败,
        "双席收口": 收口,
        "争用痕": 互斥服.争用痕(),
        "匣册": 互斥服.匣册列表(),
        "正式现值": 窑规服.浮值(键),
    }
