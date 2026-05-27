# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：main.py
@IDE ：PyCharm
@Purpose ：程序主入口
@Blog ：https://rsran.blog.csdn.net/
"""
# GPR 雷达道路塌陷识别系统 - 主程序入口
import multiprocessing
import os
import sys
from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# PyInstaller 打包后子进程守卫
# 必须在所有 Qt 导入之前检测并退出，否则会创建第二个登录窗口
# ═══════════════════════════════════════════════════════════════
if getattr(sys, 'frozen', False):
    # 1. QtWebEngine 渲染器子进程（--type=renderer, --type=gpu-process 等）
    if any(arg.startswith('--type=') for arg in sys.argv):
        os._exit(0)

    # 2. multiprocessing 子进程（freeze_support 会在检测到子进程时自动退出）
    multiprocessing.freeze_support()

    # 3. Windows 命名事件守卫：防止任何非 multiprocessing 子进程创建窗口
    #    torch/ultralytics/YOLO 内部可能通过 subprocess.Popen 等方式
    #    启动子进程，这些进程没有 --type= 或 --multiprocessing-* 标记，
    #    但会重新执行 exe 入口从而创建第二个登录窗口。
    #    命名事件由首个（主）进程创建，子进程检测到已存在时立即退出。
    #    进程退出后事件由内核自动销毁，不影响下次启动。
    try:
        import ctypes
        _event = ctypes.windll.kernel32.CreateEventW(
            None, False, False, 'GPR_Risk_Analysis_App')
        if _event and ctypes.windll.kernel32.GetLastError() == 183:
            os._exit(0)
    except Exception:
        pass

# 打包后 console=False 时 sys.stdout/stderr 为 None，会导致 ultralytics logging 崩溃
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w', encoding='utf-8')

# 添加 src 目录到 Python 路径
current_dir = Path(__file__).parent
src_dir = current_dir / 'src'
sys.path.insert(0, str(src_dir))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QIcon

from src.login_window import LoginWindow
from src.main_window import MainWindow
from src.config import config
from src.database import DatabaseManager
from src.utils import get_application_path, check_dependencies
from src.logger import LogManager, logger


class GPRApplication(QApplication):
    """GPR 雷达应用主类"""

    def __init__(self, argv):
        super().__init__(argv)

        # 设置应用程序信息
        self.setApplicationName('探地雷达 B-scan 图像智能分析系统')
        self.setApplicationVersion('1.0.0')
        self.setOrganizationName('GPR Radar Team')

        # 设置应用图标（Windows 任务栏）
        icon_path = get_application_path() / 'resources' / 'logo.png'
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # 设置全局字体
        font = QFont('Microsoft YaHei', 10)
        self.setFont(font)

        # 初始化组件
        self.init_directories()
        self.init_database()
        self.setup_windows()

    def init_directories(self):
        """初始化目录结构"""
        config.ensure_dirs()
        # 启动日志系统（在目录就绪后立即启动）
        log_path = LogManager.start(str(get_application_path() / config.logs_dir))
        print(f'应用程序路径: {get_application_path()}')
        print(f'日志文件: {log_path}')

        # 注册全局异常钩子，捕获未处理异常
        sys.excepthook = self._global_exception_handler

    def init_database(self):
        """初始化数据库"""
        db_path = get_application_path() / config.database_path
        self.db_manager = DatabaseManager(str(db_path))
        print(f'数据库路径: {db_path}')

    def setup_windows(self):
        """设置窗口"""
        # 登录窗口
        self.login_window = LoginWindow()
        self.login_window.login_success.connect(self.show_main_window)
        self.login_window.show()

    def show_main_window(self):
        """显示主窗口（登录成功后创建）"""
        self.login_window.close()
        self.main_window = MainWindow()
        self.main_window.showMaximized()
        self.main_window.navigate_to('风险大屏')
        logger.info('登录成功，进入主界面')

    @staticmethod
    def _global_exception_handler(exc_type, exc_value, exc_tb):
        """全局未捕获异常处理：写入日志后走默认处理"""
        logger.exception('未捕获的异常', exc_info=(exc_type, exc_value, exc_tb))
        sys.__excepthook__(exc_type, exc_value, exc_tb)


def main():
    """主函数"""
    # 检查依赖
    missing_deps = check_dependencies()
    if missing_deps:
        print(f'警告: 缺少以下依赖包: {", ".join(missing_deps)}')

    # 创建应用
    app = GPRApplication(sys.argv)

    # 运行应用
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
