# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：logger.py
@IDE ：PyCharm
@Purpose ：日志系统
@Blog ：https://rsran.blog.csdn.net/
"""
# 日志模块 — 每次打开软件创建一个时间戳日志文件，实时写入
import logging
from pathlib import Path
from datetime import datetime


class LogManager:
    """日志管理器，管理单个会话的日志生命周期"""
    _logger: logging.Logger = None
    _handler: logging.Handler = None
    _log_path: Path = None

    @classmethod
    def start(cls, logs_dir: str = 'logs') -> Path:
        """启动日志系统，创建本次会话的日志文件"""
        log_dir = Path(logs_dir)
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        cls._log_path = log_dir / f'{timestamp}.log'

        cls._logger = logging.getLogger('gpr_radar')
        cls._logger.setLevel(logging.DEBUG)
        # 清除之前的 handler（防止多次 start）
        cls._logger.handlers.clear()

        cls._handler = logging.FileHandler(
            str(cls._log_path), encoding='utf-8', mode='w'
        )
        cls._handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            '[%(asctime)s] [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        cls._handler.setFormatter(formatter)
        cls._logger.addHandler(cls._handler)

        cls._logger.info('=' * 50)
        cls._logger.info('会话开始')
        cls._logger.info('=' * 50)

        return cls._log_path

    @classmethod
    def stop(cls):
        """停止日志系统，写入结束标记并关闭文件句柄"""
        if cls._logger:
            cls._logger.info('=' * 50)
            cls._logger.info('会话结束')
            cls._logger.info('=' * 50)
            if cls._handler:
                cls._handler.close()
                cls._logger.removeHandler(cls._handler)
                cls._handler = None

    @classmethod
    def get_logger(cls) -> logging.Logger:
        return cls._logger


def _log(level: str, module: str, action: str, detail: str = None):
    """内部日志函数"""
    logger = LogManager.get_logger()
    if logger:
        msg = f'[{module}] {action}'
        if detail:
            msg += f' — {detail}'
        getattr(logger, level)(msg)


def log_operation(module: str, action: str, detail: str = None):
    """记录用户操作（INFO 级别）"""
    _log('info', module, action, detail)


def log_warning(module: str, action: str, detail: str = None):
    """记录警告（WARNING 级别）"""
    _log('warning', module, action, detail)


# 公开 logger 实例，供各模块 direct logger.exception() 记录异常栈
logger = logging.getLogger('gpr_radar')
