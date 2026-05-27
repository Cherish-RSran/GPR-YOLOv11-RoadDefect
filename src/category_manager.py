# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：category_manager.py
@IDE ：PyCharm
@Purpose ：类别管理
@Blog ：https://rsran.blog.csdn.net/
"""
# 类别数据库管理模块
import sqlite3
from pathlib import Path
from .logger import logger


class CategoryManager:
    """类别数据库管理器，管理 categories.db"""

    DEFAULT_TYPES = ['void', 'pavement void', 'water-rich void', 'pipe',
                     'well', 'box', 'culvert', 'iron', 'loosely soil', 'wire']

    def __init__(self, db_path: str = None):
        if db_path is None:
            try:
                from .utils import get_application_path
                db_path = str(get_application_path() / 'categories.db')
            except Exception:
                logger.warning('[类别管理] 获取应用路径失败，使用默认数据库路径')
                db_path = 'categories.db'
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.init_database()

    def init_database(self):
        """初始化数据库和表"""
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        # 首次创建时插入默认类别
        cursor.execute('SELECT COUNT(*) FROM categories')
        if cursor.fetchone()[0] == 0:
            for name in self.DEFAULT_TYPES:
                cursor.execute('INSERT OR IGNORE INTO categories (name) VALUES (?)', (name,))
        self.conn.commit()

    def get_all(self) -> list:
        """获取所有类别名称"""
        cursor = self.conn.cursor()
        cursor.execute('SELECT name FROM categories ORDER BY id')
        results = [row[0] for row in cursor.fetchall()]
        return results

    def replace_all(self, names: list):
        """替换所有类别（清空后重新插入）"""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM categories')
        for name in names:
            if name.strip():
                cursor.execute('INSERT INTO categories (name) VALUES (?)', (name.strip(),))
        self.conn.commit()
