"""窑规键值与开关。"""
from __future__ import annotations

from app.db import 连接, 初始化库

默认 = [
    ("最低峰值温度", "1180", "入窑实测峰值不得低于此"),
    ("最高色差", "2.5", "出窑色差超此进旁路"),
    ("最低硬度", "6.5", "出窑硬度门槛"),
    ("同窑位禁复装", "1", "1=开启互斥"),
    ("旁路后禁贯验", "1", "已入匣不可再出窑检"),
    ("工艺启用才可装", "1", "停用工艺拒装载"),
]


def 确保() -> None:
    初始化库()
    conn = 连接()
    try:
        for 键, 值, 说明 in 默认:
            row = conn.execute("SELECT 键 FROM 窑规 WHERE 键=?", (键,)).fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO 窑规(键,值,说明) VALUES (?,?,?)", (键, 值, 说明)
                )
        conn.commit()
    finally:
        conn.close()


def 列表() -> list[dict]:
    确保()
    conn = 连接()
    try:
        # 正式簿只出正式行；快照版本随行，匣册不并入（分流禁合并）
        rows = conn.execute(
            "SELECT k.键 AS 键, k.值 AS 值, k.说明 AS 说明, "
            "COALESCE(s.版本, 1) AS 版本, COALESCE(s.改者, '') AS 改者 "
            "FROM 窑规 k LEFT JOIN 窑规快照 s ON s.键 = k.键 "
            "ORDER BY k.键"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 整值(键: str, 默认值: int = 0) -> int:
    确保()
    conn = 连接()
    try:
        row = conn.execute("SELECT 值 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            return 默认值
        return int(float(row["值"]))
    finally:
        conn.close()


def 浮值(键: str, 默认值: float = 0.0) -> float:
    确保()
    conn = 连接()
    try:
        row = conn.execute("SELECT 值 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            return 默认值
        return float(row["值"])
    finally:
        conn.close()


def 改(键: str, 值: str) -> dict:
    确保()
    # kiln-08：最低硬度同键并发会互盖，裸写口禁用，须走 硬度互斥.改硬度 版本坑
    if 键 == "最低硬度":
        raise ValueError("最低硬度须带快照版本走互斥写口，裸改禁用（防双改互盖）")
    conn = 连接()
    try:
        row = conn.execute("SELECT 键 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            raise ValueError("未知窑规键")
        conn.execute("UPDATE 窑规 SET 值=? WHERE 键=?", (str(值), 键))
        conn.commit()
        return {"键": 键, "值": str(值)}
    finally:
        conn.close()
