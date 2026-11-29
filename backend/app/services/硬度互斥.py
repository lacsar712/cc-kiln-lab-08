"""窑规硬度改写互斥（kiln-08 骨签）。

工程形态：快照锁（乐观版本 CAS + BEGIN IMMEDIATE 互斥坑）为主，
败改影入匣钵旁路账册（改硬匣册），正式簿与匣册分流、禁合并查询。

- 写口甲（正式轨）：窑规硬度坑 → 窑规快照表版本校验 → 版本不符拒回刷 → 改读首改硬度
- 写口乙（旁路轨）：败改影 → 改硬匣册归档 + 操作痕争用痕 → 改者改读自己的成功改段（落库=否）
不做串行写队列。
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime

from app.db import 互斥连接, 连接, 初始化库
from app.services import 窑规 as 窑规服

硬度键 = "最低硬度"


class 争用错误(ValueError):
    """同键并发改写，后到者版本不匹配，拒回刷。"""

    def __init__(self, 消息: str, 匣册编号: str):
        super().__init__(消息)
        self.匣册编号 = 匣册编号


def _现() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 保证快照(键: str) -> None:
    """正式簿每行在快照表有对应版本行；不存在则以现值建版本 1。"""
    初始化库()
    conn = 连接()
    try:
        row = conn.execute("SELECT 值 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            raise ValueError("未知窑规键")
        snap = conn.execute("SELECT 键 FROM 窑规快照 WHERE 键=?", (键,)).fetchone()
        if not snap:
            # OR IGNORE：双会话首访同键时只允许一行版本 1
            conn.execute(
                "INSERT OR IGNORE INTO 窑规快照(键,现值,版本,改者,改于) VALUES (?,?,?,?,?)",
                (键, row["值"], 1, "", ""),
            )
            conn.commit()
    finally:
        conn.close()


def 读快照(键: str) -> dict:
    保证快照(键)
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 键,现值,版本,改者,改于 FROM 窑规快照 WHERE 键=?", (键,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def _归档败影(conn, 键: str, 原值: str, 求值: str, 改者: str, 依据版本: int) -> str:
    """写口乙：败改影入匣册，并双写操作痕（争用痕可分查）。"""
    编号 = f"YH-{uuid.uuid4().hex[:10]}"
    现 = _现()
    conn.execute(
        "INSERT INTO 改硬匣册"
        "(编号,键,原值,求值,改者,依据版本,结果,状态,落库,匣册编号,发生于) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            编号,
            键,
            str(原值),
            str(求值),
            改者,
            依据版本,
            "争用落败",
            "落败·未入正式簿",
            0,
            编号,
            现,
        ),
    )
    conn.execute(
        "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
        (
            "硬度争用落败",
            编号,
            f"{改者}改{键} {原值}→{求值} 依据版本{依据版本} 落败未入正式簿",
            现,
        ),
    )
    return 编号


def 改硬度(键: str, 值: str, 依据版本: int, 改者: str = "") -> dict:
    """写口甲：持版本号 CAS 改写。版本不符则走写口乙归档败影并抛争用错误。"""
    值 = str(值)
    float(值)  # 数值合法性
    保证快照(键)
    现 = _现()
    conn = 互斥连接()
    try:
        # 互斥坑：立即拿写锁，双会话在此序列化，不做排队只做胜负裁定
        conn.execute("BEGIN IMMEDIATE")
        snap = conn.execute(
            "SELECT 现值,版本 FROM 窑规快照 WHERE 键=?", (键,)
        ).fetchone()
        当前版本, 原值 = snap["版本"], snap["现值"]
        if int(当前版本) != int(依据版本):
            匣号 = _归档败影(conn, 键, 原值, 值, 改者, int(依据版本))
            conn.execute("COMMIT")
            raise 争用错误(
                f"硬度争用：{键} 已被他人改至版本{当前版本}，本次（依据版本{依据版本}）拒回刷，败影归档 {匣号}",
                匣号,
            )
        conn.execute("UPDATE 窑规 SET 值=? WHERE 键=?", (值, 键))
        conn.execute(
            "UPDATE 窑规快照 SET 现值=?,版本=?,改者=?,改于=? WHERE 键=?",
            (值, 当前版本 + 1, 改者, 现, 键),
        )
        conn.execute(
            "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
            (
                "窑规改硬度",
                键,
                f"{改者} {原值}→{值} 版本{当前版本}→{当前版本 + 1}",
                现,
            ),
        )
        conn.execute("COMMIT")
        return 读快照(键)
    except 争用错误:
        raise
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def 匣册列表() -> list[dict]:
    """旁路轨：败改影独立账册，禁与正式簿合并。"""
    初始化库()
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 编号,键,原值,求值,改者,依据版本,结果,状态,落库,匣册编号,发生于 "
            "FROM 改硬匣册 ORDER BY 发生于 DESC, 编号"
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["落库"] = bool(d["落库"])
            out.append(d)
        return out
    finally:
        conn.close()


def 争用痕() -> list[dict]:
    """争用痕可分查：只取硬度争用落败类操作痕，并回连匣册编号。"""
    初始化库()
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 编号,动作,对象,详情,发生于 FROM 操作痕 "
            "WHERE 动作='硬度争用落败' ORDER BY 编号 DESC"
        ).fetchall()
        out = []
        for r in rows:
            匣号 = r["对象"]
            匣 = conn.execute(
                "SELECT 键,求值,改者,落库,结果 FROM 改硬匣册 WHERE 编号=?",
                (匣号,),
            ).fetchone()
            out.append(
                {
                    "痕编号": r["编号"],
                    "动作": r["动作"],
                    "匣册编号": 匣号,
                    "详情": r["详情"],
                    "发生于": r["发生于"],
                    "结果": 匣["结果"] if 匣 else "争用落败",
                    "落库": bool(匣["落库"]) if 匣 else False,
                    "键": 匣["键"] if 匣 else "",
                    "求值": 匣["求值"] if 匣 else "",
                    "改者": 匣["改者"] if 匣 else "",
                }
            )
        return out
    finally:
        conn.close()
