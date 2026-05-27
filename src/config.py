# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：config.py
@IDE ：PyCharm
@Purpose ：配置管理
@Blog ：https://rsran.blog.csdn.net/
"""
# 配置管理模块
import configparser
from pathlib import Path
from .logger import logger


class ConfigManager:
    """配置管理器"""

    # 默认配置
    DEFAULT_CONFIG = {
        'Map': {
            'tianditu_key': '78938c6a42b2664203d772f52bbd876f',
            'map_type': 'vec',
            'default_longitude': '121.4737',
            'default_latitude': '31.2304',
            'default_zoom': '12',
            'dblclick_zoom': '20'
        },
        'Database': {
            'database_path': 'risks.db'
        },
        'Paths': {
            'samples_dir': 'samples',
            'models_dir': 'models',
            'results_dir': 'results',
            'reports_dir': 'reports',
            'logs_dir': 'logs'
        },
        'Training': {
            'default_epochs': '200',
            'default_batch': '8',
            'default_imgsz': '640',
            'default_lr': '0.01',
            'default_optimizer': 'SGD',
            'default_device': 'cpu',
            'default_model': 'yolo11n.pt',
            'default_dataset': 'samples',
            'default_hsv_h': '0.015',
            'default_hsv_s': '0.7',
            'default_hsv_v': '0.4',
            'default_hsv_enabled': 'false'
        },
        'Inference': {
            'default_model': 'default1.onnx',
            'default_conf': '0.6',
            'default_iou': '0.45',
            'default_imgsz': '800'
        },
        'RiskTypes': {
            'types': 'void, pavement void, water-rich void, pipe, well, box, culvert, iron, loosely soil, wire'
        }
    }

    def __init__(self, config_path: str = "config.ini"):
        self.config_path = Path(config_path)
        self.config = configparser.ConfigParser()
        self.load_config()

    def load_config(self):
        """加载配置文件"""
        if self.config_path.exists():
            self.config.read(self.config_path, encoding='utf-8')
            # 补全缺失的默认配置段（新版本增加的配置项）
            changed = False
            for section, options in self.DEFAULT_CONFIG.items():
                if not self.config.has_section(section):
                    self.config[section] = options
                    changed = True
                else:
                    for key, value in options.items():
                        if not self.config.has_option(section, key):
                            self.config.set(section, key, value)
                            changed = True
            if changed:
                self.save_config()
        else:
            # 创建默认配置
            self.create_default_config()

    def create_default_config(self):
        """创建默认配置文件"""
        for section, options in self.DEFAULT_CONFIG.items():
            self.config[section] = options

        self.save_config()

    def save_config(self):
        """保存配置文件"""
        with open(self.config_path, 'w', encoding='utf-8') as f:
            self.config.write(f)

    def get(self, section: str, key: str, fallback=None):
        """获取配置项"""
        try:
            return self.config.get(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError):
            if fallback is not None:
                return fallback
            # 尝试从默认配置获取
            return self.DEFAULT_CONFIG.get(section, {}).get(key, '')

    def set(self, section: str, key: str, value: str):
        """设置配置项"""
        if section not in self.config:
            self.config[section] = {}
        self.config[section][key] = value
        self.save_config()

    def get_int(self, section: str, key: str, fallback=0):
        """获取整数配置"""
        try:
            return self.config.getint(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
            if fallback is not None:
                return fallback
            default_val = self.DEFAULT_CONFIG.get(section, {}).get(key, '0')
            try:
                return int(default_val)
            except ValueError:
                return 0

    def get_float(self, section: str, key: str, fallback=0.0):
        """获取浮点数配置"""
        try:
            return self.config.getfloat(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
            if fallback is not None:
                return fallback
            default_val = self.DEFAULT_CONFIG.get(section, {}).get(key, '0.0')
            try:
                return float(default_val)
            except ValueError:
                return 0.0

    def get_bool(self, section: str, key: str, fallback=False):
        """获取布尔值配置"""
        try:
            return self.config.getboolean(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
            if fallback is not None:
                return fallback
            default_val = self.DEFAULT_CONFIG.get(section, {}).get(key, 'false')
            return default_val.lower() in ('true', '1', 'yes', 'on')

    @property
    def samples_dir(self):
        """获取样本目录路径"""
        return Path(self.get('Paths', 'samples_dir'))

    @property
    def models_dir(self):
        """获取模型目录路径"""
        return Path(self.get('Paths', 'models_dir'))

    @property
    def results_dir(self):
        """获取结果目录路径"""
        return Path(self.get('Paths', 'results_dir'))

    @property
    def reports_dir(self):
        """获取报表目录路径"""
        return Path(self.get('Paths', 'reports_dir'))

    @property
    def logs_dir(self):
        """获取日志目录路径"""
        return Path(self.get('Paths', 'logs_dir'))

    @property
    def database_path(self):
        """获取数据库路径"""
        return Path(self.get('Database', 'database_path'))

    @property
    def tianditu_key(self):
        """获取天地图 API Key"""
        return self.get('Map', 'tianditu_key')

    @tianditu_key.setter
    def tianditu_key(self, value: str):
        """设置天地图 API Key"""
        self.set('Map', 'tianditu_key', value)

    @property
    def risk_types(self) -> list:
        """获取风险类别列表（委托 CategoryManager，categories.db 为唯一来源）"""
        try:
            from .category_manager import CategoryManager
            return CategoryManager().get_all()
        except Exception:
            logger.warning('[配置] CategoryManager 读取类别失败，回退到 config.ini')
            # 后备：从 ini 读取
            raw = self.get('RiskTypes', 'types')
            return [t.strip() for t in raw.split(',') if t.strip()]

    def ensure_dirs(self):
        """确保所有目录存在"""
        dirs = [
            self.samples_dir,
            self.samples_dir / 'images',
            self.samples_dir / 'images' / 'train',
            self.samples_dir / 'images' / 'val',
            self.samples_dir / 'labels',
            self.samples_dir / 'labels' / 'train',
            self.samples_dir / 'labels' / 'val',
            self.models_dir,
            self.results_dir,
            self.reports_dir,
            self.logs_dir
        ]

        for dir_path in dirs:
            dir_path.mkdir(parents=True, exist_ok=True)


# 全局配置实例
config = ConfigManager()
