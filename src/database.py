# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：database.py
@IDE ：PyCharm
@Purpose ：数据库管理
@Blog ：https://rsran.blog.csdn.net/
"""
# 数据库管理模块
import sqlite3
import os
from pathlib import Path
from datetime import datetime, timedelta
from .config import config as cfg
from .logger import logger


# 允许 update_risk 的字段白名单
ALLOWED_RISK_FIELDS = frozenset({
    'project', 'type', 'note', 'longitude', 'latitude', 'confidence',
    'image_path', 'detection_time', 'source_folder'
})


class DatabaseManager:
    """数据库管理器（持久连接 + WAL 模式）"""

    def __init__(self, db_path: str = "risks.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        # 开启 WAL 模式：读不阻塞写，写不阻塞读
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.init_database()

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()
            self.conn = None

    def init_database(self):
        """初始化数据库和表结构"""
        first_run = not Path(self.db_path).exists() or os.path.getsize(self.db_path) == 0
        if first_run:
            # 新数据库：直接创建表
            self._create_tables()
            self._insert_sample_data()
        else:
            # 已有数据库：仅确保表和索引存在
            self._create_tables()
        # 清理旧示例项目数据（始终执行）
        self._cleanup_old_project()

    def _create_tables(self):
        """创建数据库表"""
        cursor = self.conn.cursor()

        # 风险记录表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS risks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_path TEXT NOT NULL,
                longitude REAL,
                latitude REAL,
                detection_time TEXT,
                project TEXT DEFAULT '未命名项目',
                type TEXT NOT NULL,
                confidence REAL,
                source_folder TEXT,
                note TEXT DEFAULT ''
            )
        ''')

        # 模型元数据表（保存 ONNX 模型对应的训练参数）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS model_metadata (
                filename TEXT PRIMARY KEY,
                imgsz INTEGER NOT NULL,
                file_size INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')
        # 兼容旧表：若 file_size 或 created_at 列不存在则添加
        try:
            cursor.execute("ALTER TABLE model_metadata ADD COLUMN file_size INTEGER DEFAULT 0")
        except Exception:
            logger.warning('[数据库] model_metadata.file_size 列已存在，跳过迁移')
        try:
            cursor.execute("ALTER TABLE model_metadata ADD COLUMN created_at TEXT DEFAULT (datetime('now', 'localtime'))")
        except Exception:
            logger.warning('[数据库] model_metadata.created_at 列已存在，跳过迁移')

        # 创建索引提高查询性能
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_risks_project ON risks(project)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_risks_type ON risks(type)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_risks_time ON risks(detection_time)')

        self.conn.commit()

    def _insert_sample_data(self):
        """插入示例数据 - 上海某道路 10 个点位"""
        cursor = self.conn.cursor()

        # 从配置读取风险类型
        risk_types = cfg.risk_types

        if not risk_types:
            risk_types = ['void']

        # 上海某道路的 10 个点位 (经纬度在 31, 121 附近)
        sample_points = [
            (121.4737, 31.2304, risk_types[0 % len(risk_types)]),
            (121.4750, 31.2310, risk_types[1 % len(risk_types)]),
            (121.4765, 31.2315, risk_types[2 % len(risk_types)]),
            (121.4780, 31.2320, risk_types[3 % len(risk_types)]),
            (121.4795, 31.2325, risk_types[4 % len(risk_types)]),
            (121.4810, 31.2330, risk_types[5 % len(risk_types)]),
            (121.4825, 31.2335, risk_types[6 % len(risk_types)]),
            (121.4840, 31.2340, risk_types[7 % len(risk_types)]),
            (121.4855, 31.2345, risk_types[8 % len(risk_types)]),
            (121.4870, 31.2350, risk_types[0 % len(risk_types)]),
        ]

        base_time = datetime.now() - timedelta(days=30)

        for i, (lng, lat, risk_type) in enumerate(sample_points):
            det_time = base_time + timedelta(days=i * 3)
            cursor.execute('''
                INSERT INTO risks (
                    image_path, longitude, latitude, detection_time,
                    project, type, confidence, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                f"sample_{i+1}.jpg",
                lng,
                lat,
                det_time.strftime("%Y-%m-%d %H:%M:%S"),
                "示例项目",
                risk_type,
                0.85 + (i % 3) * 0.05,
                f"示例风险点位 {i+1}"
            ))

        self.conn.commit()

    def _cleanup_old_project(self):
        """清理旧的示例项目数据"""
        try:
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM risks WHERE project = '上海市道路检测项目'")
            self.conn.commit()
        except Exception:
            logger.warning('[数据库] 清理旧项目数据时发生异常')

    def get_risks(self, project=None, risk_type=None, start_time=None, end_time=None):
        """获取风险记录，支持筛选"""
        cursor = self.conn.cursor()

        query = "SELECT * FROM risks WHERE 1=1"
        params = []

        if project:
            query += " AND project = ?"
            params.append(project)

        if risk_type:
            query += " AND type = ?"
            params.append(risk_type)

        if start_time:
            query += " AND detection_time >= ?"
            params.append(start_time)

        if end_time:
            # 纯日期（YYYY-MM-DD）则补全到当日最后一秒，避免遗漏带时间的记录
            if len(end_time) == 10:
                end_time += ' 23:59:59'
            query += " AND detection_time <= ?"
            params.append(end_time)

        query += " ORDER BY detection_time DESC"

        cursor.execute(query, params)
        results = cursor.fetchall()

        return [dict(row) for row in results]

    def insert_risk(self, image_path, longitude=None, latitude=None,
                    detection_time=None, project='未命名项目',
                    risk_type='', confidence=None, source_folder='', note=''):
        """插入一条风险记录"""
        cursor = self.conn.cursor()

        if not detection_time:
            detection_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute('''
            INSERT INTO risks (
                image_path, longitude, latitude, detection_time,
                project, type, confidence, source_folder, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (image_path, longitude, latitude, detection_time,
              project, risk_type, confidence, source_folder, note))

        risk_id = cursor.lastrowid
        self.conn.commit()
        return risk_id

    def update_risk(self, risk_id, **kwargs):
        """更新风险记录"""
        # 字段白名单校验
        invalid = set(kwargs) - ALLOWED_RISK_FIELDS
        if invalid:
            raise ValueError(f"不允许更新的字段: {invalid}")
        cursor = self.conn.cursor()
        set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values())
        values.append(risk_id)
        cursor.execute(f'UPDATE risks SET {set_clause} WHERE id = ?', values)
        self.conn.commit()

    def delete_risk(self, risk_id):
        """删除风险记录"""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM risks WHERE id = ?', (risk_id,))
        self.conn.commit()

    def get_projects(self):
        """获取所有项目列表"""
        cursor = self.conn.cursor()
        cursor.execute('SELECT DISTINCT project FROM risks ORDER BY project')
        results = cursor.fetchall()
        return [row[0] for row in results if row[0]]

    def get_risk_types(self):
        """获取所有风险类型"""
        cursor = self.conn.cursor()
        cursor.execute('SELECT DISTINCT type FROM risks ORDER BY type')
        results = cursor.fetchall()
        return [row[0] for row in results if row[0]]

    # ----- 模型元数据 -----

    def save_model_metadata(self, filename: str, imgsz: int, file_size: int = 0):
        """保存模型元数据（训练 imgsz）"""
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO model_metadata (filename, imgsz, file_size)
            VALUES (?, ?, ?)
        ''', (filename, imgsz, file_size))
        self.conn.commit()

    def get_model_imgsz(self, filename: str) -> int:
        """获取模型对应的训练 imgsz，不存在返回 None"""
        cursor = self.conn.cursor()
        cursor.execute('SELECT imgsz FROM model_metadata WHERE filename = ?', (filename,))
        row = cursor.fetchone()
        return row[0] if row else None
