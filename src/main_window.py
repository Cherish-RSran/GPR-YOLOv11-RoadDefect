# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：main_window.py
@IDE ：PyCharm
@Purpose ：主界面
@Blog ：https://rsran.blog.csdn.net/
"""
# 主界面模块
import gc
import psutil
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QPushButton, QLabel, QStackedWidget, QFrame,
                               QProgressBar, QDialog)
from PySide6.QtCore import Qt, QTimer, QRect
from PySide6.QtGui import QFont, QPainter, QColor, QPen
from .utils import get_application_path
from .sample_data_page import SampleDataPage
from .annotation_editor import AnnotationEditor
from .inference_page import InferencePage
from .reports_page import ReportsPage
from .risk_map_page import RiskMapPage
from .training_page import TrainingPage
from .logger import LogManager, log_operation, logger
from .settings_dialog import SettingsDialog


class NavigationButton(QPushButton):
    """导航按钮"""

    def __init__(self, icon_text: str, label: str, active=False):
        super().__init__()
        self.icon_text = icon_text
        self.label_text = label
        self.is_active = active
        self.init_ui()

    def init_ui(self):
        """初始化界面"""
        self.setFixedSize(200, 50)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_style()

    def update_style(self):
        """更新样式"""
        if self.is_active:
            self.setStyleSheet('''
                QPushButton {
                    background-color: #1abc9c;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #16a085;
                }
            ''')
        else:
            self.setStyleSheet('''
                QPushButton {
                    background-color: transparent;
                    color: #34495e;
                    border: none;
                    border-radius: 8px;
                    font-size: 14px;
                }
                QPushButton:hover {
                    background-color: #ecf0f1;
                }
            ''')

        # 设置按钮文本（图标 + 文字）
        self.setText(f'{self.icon_text}  {self.label_text}')

    def set_active(self, active: bool):
        """设置激活状态"""
        self.is_active = active
        self.update_style()


class MonitorChart(QWidget):
    """实时折线图组件（纯 QPainter 绘制，无额外依赖）"""

    COLORS = {'cpu': '#1abc9c', 'mem': '#3498db', 'disk': '#f39c12', 'gpu': '#e74c3c'}
    LABELS = {'cpu': 'CPU', 'mem': 'MEM', 'disk': 'DSK', 'gpu': 'GPU'}
    MAX_POINTS = 60  # 保留最近 60 个点（60 秒）

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self.setMaximumHeight(220)
        self.data: dict[str, list[float]] = {
            'cpu': [], 'mem': [], 'disk': [], 'gpu': []}

    def add_point(self, key: str, value: float):
        """添加一个数据点"""
        buf = self.data[key]
        buf.append(value)
        if len(buf) > self.MAX_POINTS:
            buf.pop(0)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        margin_l, margin_r, margin_t, margin_b = 40, 12, 16, 20
        pw = w - margin_l - margin_r  # 绘图区宽度
        ph = h - margin_t - margin_b  # 绘图区高度

        # 背景
        p.fillRect(0, 0, w, h, QColor('#fafafa'))

        # 绘图区背景
        rect = QRect(margin_l, margin_t, pw, ph)
        p.fillRect(rect, QColor('#f0f4f8'))
        p.setPen(QPen(QColor('#dce4ec'), 1))
        p.drawRect(rect)

        # 网格线（20% 间隔）
        p.setPen(QPen(QColor('#dce4ec'), 0.5, Qt.PenStyle.DashLine))
        for i in range(1, 5):
            y = margin_t + ph * (1 - i * 0.2)
            p.drawLine(margin_l, int(y), margin_l + pw, int(y))
            # Y 轴标签
            p.setPen(QColor('#95a5a6'))
            p.setFont(QFont('Microsoft YaHei', 6))
            p.drawText(2, int(y) - 4, margin_l - 6, 12,
                       Qt.AlignmentFlag.AlignRight, f'{i*20}%')
            p.setPen(QPen(QColor('#dce4ec'), 0.5, Qt.PenStyle.DashLine))

        # 绘制折线
        for key, color_hex in self.COLORS.items():
            buf = self.data[key]
            if len(buf) < 2:
                continue
            color = QColor(color_hex)
            pen = QPen(color, 2)
            p.setPen(pen)

            path = []
            n = len(buf)
            for i, val in enumerate(buf):
                x = margin_l + (i / (self.MAX_POINTS - 1)) * pw if self.MAX_POINTS > 1 else margin_l
                y = margin_t + ph * (1 - min(max(val, 0), 100) / 100)
                path.append((int(x), int(y)))

            # 连接点
            for i in range(1, len(path)):
                p.drawLine(path[i - 1][0], path[i - 1][1], path[i][0], path[i][1])

            # 最后一个点加粗标记
            if path:
                px, py = path[-1]
                p.setBrush(color)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(px - 3, py - 3, 6, 6)

        # 图例
        legend_y = h - 18
        lx = margin_l
        p.setFont(QFont('Microsoft YaHei', 7))
        for key, color_hex in self.COLORS.items():
            color = QColor(color_hex)
            p.fillRect(lx, legend_y, 8, 8, color)
            p.setPen(QColor('#555'))
            p.drawText(lx + 10, legend_y, 30, 10,
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       self.LABELS[key])
            lx += 50 + (20 if key == 'disk' else 0)  # 调整间距

        p.end()


class MainWindow(QMainWindow):
    """主窗口"""

    def __init__(self):
        super().__init__()
        self.nav_buttons = []
        self.annotation_editor: AnnotationEditor = None
        self._monitor_widgets = {}
        self._process = None
        self._nvml_initialized = False
        self.init_ui()
        self.setup_pages()
        self._init_nvml()
        self._start_monitor()

    def _init_nvml(self):
        """初始化 pynvml（只调用一次 nvmlInit）"""
        try:
            import pynvml
            pynvml.nvmlInit()
            self._nvml_initialized = True
        except Exception:
            self._nvml_initialized = False
            logger.warning('[主界面] NVML 初始化失败，GPU 监控不可用')

    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle('探地雷达 B-scan 图像智能分析系统')
        self.setMinimumSize(1200, 800)
        self.resize(1400, 900)

        # 设置窗口图标
        icon_path = get_application_path() / 'resources' / 'logo.png'
        if icon_path.exists():
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(str(icon_path)))

        # 中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 主布局
        main_layout = QHBoxLayout()
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 左侧导航栏
        nav_container = QWidget()
        nav_container.setFixedWidth(220)
        nav_container.setStyleSheet('''
            QWidget {
                background-color: white;
                border-right: 1px solid #ecf0f1;
            }
        ''')
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setSpacing(10)
        nav_layout.setContentsMargins(10, 20, 10, 20)

        # 标题
        title_label = QLabel('探地雷达智能分析')
        title_label.setFont(QFont('Microsoft YaHei', 12, QFont.Bold))
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet('color: #2c3e50; margin-bottom: 20px;')
        nav_layout.addWidget(title_label)

        # 导航按钮
        nav_items = [
            ('🗺️', '风险大屏'),
            ('📁', '样本数据'),
            ('🎯', '模型训练'),
            ('🔍', '风险预测'),
            ('📊', '报表分析'),
        ]

        for icon_text, label in nav_items:
            btn = NavigationButton(icon_text, label, active=(label == '风险大屏'))
            btn.clicked.connect(lambda checked, l=label: self.navigate_to(l))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_layout.addStretch()

        # 系统资源监视器
        monitor_frame = self._create_monitor()
        nav_layout.addWidget(monitor_frame)

        # 设置按钮
        settings_btn = QPushButton('⚙️  系统设置')
        settings_btn.setFont(QFont('Microsoft YaHei', 10))
        settings_btn.setFixedSize(200, 40)
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.setStyleSheet('''
            QPushButton {
                background-color: #ecf0f1;
                color: #7f8c8d;
                border: none;
                border-radius: 8px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #bdc3c7;
            }
        ''')
        settings_btn.clicked.connect(self.show_settings)
        nav_layout.addWidget(settings_btn)

        # 右侧内容区
        content_container = QWidget()
        content_container.setStyleSheet('background-color: #f8f9fa;')
        content_layout = QVBoxLayout(content_container)
        content_layout.setContentsMargins(20, 20, 20, 20)

        # 内容区（堆叠部件）
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet('''
            QStackedWidget {
                background-color: transparent;
                border-radius: 10px;
            }
        ''')
        content_layout.addWidget(self.stacked_widget)

        # 添加到主布局
        main_layout.addWidget(nav_container)
        main_layout.addWidget(content_container)

        central_widget.setLayout(main_layout)

    # ──── 系统资源监视器 ────

    def _create_monitor(self) -> QFrame:
        """创建紧凑型系统资源监视组件"""
        frame = QFrame()
        frame.setStyleSheet('''
            QFrame#monitor {
                background-color: #f8f9fa;
                border: 1px solid #e8e8e8;
                border-radius: 6px;
            }
        ''')
        frame.setObjectName('monitor')
        layout = QVBoxLayout(frame)
        layout.setSpacing(3)
        layout.setContentsMargins(8, 6, 8, 6)

        # 可点击的标题按钮
        title_btn = QPushButton('📊 资源监视')
        title_btn.setFont(QFont('Microsoft YaHei', 8, QFont.Bold))
        title_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        title_btn.setToolTip('点击查看详细资源信息')
        title_btn.setStyleSheet('''
            QPushButton {
                color: #7f8c8d; border: none; background: transparent;
                text-align: left; padding: 0;
            }
            QPushButton:hover { color: #1abc9c; }
        ''')
        title_btn.clicked.connect(self._show_resource_detail)
        layout.addWidget(title_btn)

        rows = [('CPU', 'cpu'), ('MEM', 'mem'), ('DSK', 'disk'), ('GPU', 'gpu')]
        for label_text, key in rows:
            row = QHBoxLayout()
            row.setSpacing(4)

            lbl = QLabel(label_text)
            lbl.setFixedWidth(30)
            lbl.setFont(QFont('Microsoft YaHei', 7))
            lbl.setStyleSheet('color: #555; border: none;')
            row.addWidget(lbl)

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setFixedHeight(8)
            bar.setTextVisible(False)
            bar.setStyleSheet('''
                QProgressBar { border: 1px solid #ddd; border-radius: 4px;
                               background-color: #ecf0f1; }
                QProgressBar::chunk { border-radius: 3px; background-color: #1abc9c; }
            ''')
            row.addWidget(bar, stretch=1)

            pct = QLabel('--')
            pct.setFixedWidth(32)
            pct.setFont(QFont('Microsoft YaHei', 7))
            pct.setStyleSheet('color: #555; border: none;')
            pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(pct)

            self._monitor_widgets[f'{key}_bar'] = bar
            self._monitor_widgets[f'{key}_pct'] = pct
            layout.addLayout(row)

        return frame

    def _show_resource_detail(self):
        """弹出带实时折线图的资源详情窗口"""
        dialog = QDialog(self)
        dialog.setWindowTitle('系统资源详情')
        dialog.setMinimumSize(560, 520)
        dialog.resize(580, 540)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setStyleSheet('QDialog { background-color: #fafafa; }')

        layout = QVBoxLayout(dialog)
        layout.setSpacing(8)
        layout.setContentsMargins(16, 14, 16, 14)

        # 实时折线图
        chart = MonitorChart()
        layout.addWidget(chart)

        # 文字数据面板
        info_frame = QFrame()
        info_frame.setStyleSheet('background-color: #fff; border: 1px solid #e8e8e8; border-radius: 6px;')
        info_layout = QVBoxLayout(info_frame)
        info_layout.setSpacing(4)
        info_layout.setContentsMargins(14, 10, 14, 10)

        self._detail_labels = {}
        metric_info = [
            ('cpu', 'CPU', 'cores'),
            ('mem', '内存', 'mem_proc'),
            ('disk', '磁盘', 'disk'),
            ('gpu', 'GPU', 'gpu'),
        ]
        for key, label, extra in metric_info:
            row = QHBoxLayout()
            name_lbl = QLabel(label)
            name_lbl.setFont(QFont('Microsoft YaHei', 8, QFont.Bold))
            name_lbl.setFixedWidth(45)
            row.addWidget(name_lbl)

            sys_lbl = QLabel('--')
            sys_lbl.setFont(QFont('Microsoft YaHei', 8))
            sys_lbl.setStyleSheet('color: #555;')
            row.addWidget(sys_lbl, stretch=1)

            proc_lbl = QLabel('')
            proc_lbl.setFont(QFont('Microsoft YaHei', 8))
            proc_lbl.setStyleSheet('color: #7f8c8d;')
            proc_lbl.setFixedWidth(200)
            row.addWidget(proc_lbl)

            info_layout.addLayout(row)
            self._detail_labels[key] = (sys_lbl, proc_lbl)

        layout.addWidget(info_frame)

        # 按钮行
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        clean_btn = QPushButton('🗑️ 清理缓存')
        clean_btn.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        clean_btn.setFixedSize(140, 36)
        clean_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clean_btn.setStyleSheet('''
            QPushButton {
                background-color: #e74c3c; color: white;
                border: none; border-radius: 6px;
            }
            QPushButton:hover { background-color: #c0392b; }
        ''')
        clean_btn.clicked.connect(lambda: self._clean_cache(dialog))
        btn_row.addWidget(clean_btn)

        close_btn = QPushButton('关闭')
        close_btn.setFont(QFont('Microsoft YaHei', 10))
        close_btn.setFixedSize(80, 36)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet('''
            QPushButton {
                background-color: #bdc3c7; color: white;
                border: none; border-radius: 6px;
            }
            QPushButton:hover { background-color: #95a5a6; }
        ''')
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

        # 预创建 Process 对象并预温（避免首次返回 0）
        self._process = psutil.Process()
        self._process.cpu_percent(interval=0)

        # 实时更新
        dialog._detail_timer = QTimer(dialog)
        dialog._detail_timer.timeout.connect(
            lambda: self._update_detail(dialog, chart))
        dialog._detail_timer.start(1000)

        # 对话框关闭时清理资源
        dialog.finished.connect(lambda: self._cleanup_detail(dialog, chart))

        # 首次填充
        self._update_detail(dialog, chart)

        # 居中
        dialog.adjustSize()
        screen = self.screen()
        if screen:
            center = screen.availableGeometry().center()
            geo = dialog.frameGeometry()
            geo.moveCenter(center)
            dialog.move(geo.topLeft())

        dialog.exec()

    def _update_detail(self, dialog: QDialog, chart: MonitorChart):
        """刷新详情弹窗数据"""
        try:
            p = self._process or psutil.Process()

            # 收集数据
            cpu_sys = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage(get_application_path().anchor)

            # CPU（系统用 interval=0.1 确保 Windows 读数可靠）
            p_cpu = p.cpu_percent(interval=None)
            cpu_count = psutil.cpu_count()
            chart.add_point('cpu', cpu_sys)
            sys_lbl, proc_lbl = self._detail_labels['cpu']
            sys_lbl.setText(f'系统: {cpu_sys:.1f}%  (共 {cpu_count} 核)')
            proc_lbl.setText(f'本程序: {p_cpu:.1f}%')

            # 内存
            mem_pct = mem.percent
            p_mem_gb = p.memory_info().rss / (1024**3)
            chart.add_point('mem', mem_pct)
            sys_lbl, proc_lbl = self._detail_labels['mem']
            sys_lbl.setText(f'系统: {mem.used/(1024**3):.1f}/{mem.total/(1024**3):.1f} GB  ({mem_pct}%)')
            proc_lbl.setText(f'本程序: {p_mem_gb:.2f} GB')

            # 磁盘
            disk_pct = disk.percent
            chart.add_point('disk', disk_pct)
            sys_lbl, proc_lbl = self._detail_labels['disk']
            sys_lbl.setText(f'已用: {disk.used/(1024**3):.0f}/{disk.total/(1024**3):.0f} GB  ({disk_pct}%)')
            proc_lbl.setText(f'可用: {disk.free/(1024**3):.0f} GB')

            # GPU（仅当初始化成功时监控）
            gpu_pct = 0
            gpu_detail = 'N/A'
            if self._nvml_initialized:
                try:
                    import pynvml
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    gpu_pct = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu
                    mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    vram_pct = (mem_info.used / mem_info.total) * 100
                    gpu_detail = f'使用率: {gpu_pct}%  显存: {mem_info.used/(1024**3):.1f}/{mem_info.total/(1024**3):.1f} GB ({vram_pct:.0f}%)'
                except Exception:
                    self._nvml_initialized = False
                    logger.warning('[主界面] GPU 监控异常，已禁用')
            chart.add_point('gpu', gpu_pct)
            sys_lbl, proc_lbl = self._detail_labels['gpu']
            sys_lbl.setText(gpu_detail)
            proc_lbl.setText('')

            chart.update()

        except ImportError:
            pass

    def _clean_cache(self, dialog: QDialog = None):
        """清理所有缓存"""

        cleared = []

        # 1. 样本数据缩略图缓存
        if hasattr(self, 'sample_data_page'):
            self.sample_data_page._pixmap_cache.clear()
            cleared.append('样本缩略图缓存')

        # 2. 推理引擎资源
        if hasattr(self, 'inference_page') and self.inference_page:
            if hasattr(self.inference_page, 'engine') and self.inference_page.engine:
                self.inference_page.engine = None
                cleared.append('推理模型资源')

        # 3. 训练 CUDA 缓存
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                cleared.append('CUDA 显存缓存')
        except ImportError:
            pass

        # 4. 强制 GC
        gc.collect()
        cleared.append('Python 垃圾回收')

        text = '清理完成：\n• ' + '\n• '.join(cleared)
        if dialog and not dialog.isHidden():
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(dialog, '清理缓存', text)

    def _cleanup_detail(self, dialog: QDialog, chart: MonitorChart):
        """关闭详情弹窗时释放资源"""
        dialog._detail_timer.stop()
        self._process = None
        self._detail_labels.clear()
        chart.data = {'cpu': [], 'mem': [], 'disk': [], 'gpu': []}

    def _start_monitor(self):
        """启动资源监视定时器"""
        self._monitor_timer = QTimer(self)
        self._monitor_timer.timeout.connect(self._update_monitor)
        self._monitor_timer.start(3000)
        self._update_monitor()

    def _update_monitor(self):
        """更新资源数据（仅系统整体占用）"""
        try:
    
            # CPU（系统总体）
            cpu = psutil.cpu_percent(interval=0.2)
            self._set_monitor_resource('cpu', cpu)

            # 内存
            mem = psutil.virtual_memory()
            self._set_monitor_resource('mem', mem.percent)

            # 磁盘
            disk = psutil.disk_usage(get_application_path().anchor)
            self._set_monitor_resource('disk', disk.percent)

            # GPU（仅当初始化成功时监控）
            if self._nvml_initialized:
                try:
                    import pynvml
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    gpu = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu
                    self._set_monitor_resource('gpu', gpu)
                except Exception:
                    self._nvml_initialized = False
                    self._monitor_widgets['gpu_pct'].setText('N/A')
                    bar = self._monitor_widgets['gpu_bar']
                    bar.setValue(0)
                    bar.setStyleSheet('''
                        QProgressBar { border: 1px solid #ddd; border-radius: 4px;
                                       background-color: #ecf0f1; }
                        QProgressBar::chunk { border-radius: 3px; background-color: #bdc3c7; }
                    ''')
                    logger.warning('[主界面] GPU 监控异常，已禁用')

        except ImportError:
            for key in ('cpu', 'mem', 'disk', 'gpu'):
                self._monitor_widgets[f'{key}_pct'].setText('!?')
                self._monitor_widgets[f'{key}_pct'].setStyleSheet(
                    'color: #e74c3c; font-weight: bold; border: none;')

    def _set_monitor_resource(self, key: str, percent: float):
        """设置单个资源进度条和百分比文本"""
        bar = self._monitor_widgets[f'{key}_bar']
        pct = self._monitor_widgets[f'{key}_pct']
        percent = min(max(percent, 0), 100)
        bar.setValue(int(percent))
        pct.setText(f'{int(percent)}%')

        if percent >= 80:
            bar.setStyleSheet('''
                QProgressBar { border: 1px solid #e74c3c; border-radius: 4px;
                               background-color: #fadbd8; }
                QProgressBar::chunk { border-radius: 3px; background-color: #e74c3c; }
            ''')
            pct.setStyleSheet('color: #e74c3c; font-weight: bold; border: none;')
        elif percent >= 60:
            bar.setStyleSheet('''
                QProgressBar { border: 1px solid #f39c12; border-radius: 4px;
                               background-color: #fdebd0; }
                QProgressBar::chunk { border-radius: 3px; background-color: #f39c12; }
            ''')
            pct.setStyleSheet('color: #e67e22; border: none;')
        else:
            bar.setStyleSheet('''
                QProgressBar { border: 1px solid #ddd; border-radius: 4px;
                               background-color: #ecf0f1; }
                QProgressBar::chunk { border-radius: 3px; background-color: #1abc9c; }
            ''')
            pct.setStyleSheet('color: #555; border: none;')

    # 导航索引
    PAGE_INDICES = {
        '风险大屏': 0, '样本数据': 1, '模型训练': 2,
        '风险预测': 3, '报表分析': 4,
    }
    # 页面加载顺序
    LOAD_ORDER = ['风险大屏', '样本数据', '报表分析', '风险预测', '模型训练']

    def setup_pages(self):
        """风险大屏立即加载，其余模块按顺序异步加载"""
        risk_page = RiskMapPage()
        self.risk_map_page = risk_page
        self.stacked_widget.addWidget(risk_page)

        # 其余页面先用占位，后续异步替换
        for _ in range(4):
            self.stacked_widget.addWidget(QWidget())
        self._page_queue = self.LOAD_ORDER[1:]  # 去掉已加载的首页
        self._pages = [risk_page, None, None, None, None]
        QTimer.singleShot(0, self._load_next_page)

    def _load_next_page(self):
        """依次创建后续页面并替换占位"""
        if not self._page_queue:
            return
        page_name = self._page_queue.pop(0)
        idx = self.PAGE_INDICES[page_name]

        if page_name == '样本数据':
            widget = SampleDataPage()
            widget.image_double_clicked.connect(self.open_annotation_editor)
            self.sample_data_page = widget
        elif page_name == '模型训练':
            widget = TrainingPage()
            self.training_page = widget
        elif page_name == '风险预测':
            widget = InferencePage()
            self.inference_page = widget
        elif page_name == '报表分析':
            widget = ReportsPage()
            widget.dataChanged.connect(self.risk_map_page.update_filter_options)
            widget.dataChanged.connect(self.risk_map_page.apply_filters)
            widget.jumpToRisk.connect(self.on_jump_to_risk)
            self.reports_page = widget

        self._pages[idx] = widget
        current = self.stacked_widget.currentIndex()
        placeholder = self.stacked_widget.widget(idx)
        self.stacked_widget.removeWidget(placeholder)
        placeholder.deleteLater()
        self.stacked_widget.insertWidget(idx, widget)
        self.stacked_widget.setCurrentIndex(current)

        QTimer.singleShot(100, self._load_next_page)

    def navigate_to(self, page_name: str):
        """导航到指定页面"""
        index = self.PAGE_INDICES.get(page_name, 0)
        self.stacked_widget.setCurrentIndex(index)

        for btn in self.nav_buttons:
            btn.set_active(btn.label_text == page_name)

        # 离开样本数据页时清空图片缓存，释放内存
        if page_name != '样本数据' and hasattr(self, 'sample_data_page'):
            self.sample_data_page._pixmap_cache.clear()

        log_operation('导航', '切换页面', page_name)

    def show_settings(self):
        """显示设置对话框"""
        dialog = SettingsDialog(self)
        dialog.exec()
        if hasattr(self, 'risk_map_page') and dialog._map_changed:
            self.risk_map_page.send_config_to_map()

    def on_jump_to_risk(self, lat: float, lng: float):
        """从报表分析跳转到风险大屏的指定风险点"""
        self.navigate_to('风险大屏')
        self.risk_map_page.navigate_to_risk(lat, lng)

    def open_annotation_editor(self, image_path: str):
        """打开标注编辑器（复用窗口）"""
        all_images = self.sample_data_page.get_current_images()
        if not all_images:
            return

        if self.annotation_editor and self.annotation_editor.isVisible():
            # 复用已有窗口，仅切换图片
            self.annotation_editor.all_images = list(all_images)
            self.annotation_editor.load_new_image(image_path)
            self.annotation_editor.raise_()
            self.annotation_editor.activateWindow()
            return

        # 创建新标注编辑器窗口
        self.annotation_editor = AnnotationEditor(image_path, all_images, self,
                                                   window_state=None)
        self.annotation_editor.close_requested.connect(self.close_annotation_editor)
        self.annotation_editor.next_image.connect(lambda: self.switch_image(1))
        self.annotation_editor.previous_image.connect(lambda: self.switch_image(-1))
        self.annotation_editor.image_deleted.connect(self.on_editor_image_deleted)
        self.annotation_editor.show()

    def close_annotation_editor(self):
        """关闭标注编辑器"""
        if self.annotation_editor:
            self.annotation_editor.close()
            self.annotation_editor = None
        # 刷新样本数据页面
        self.sample_data_page.load_images()

    def on_editor_image_deleted(self):
        """编辑器删除图片后刷新样本数据页面"""
        self.sample_data_page.load_images()

    def switch_image(self, direction: int):
        """切换到上一张/下一张图片（不关闭窗口）"""
        if not self.annotation_editor:
            return

        all_images = self.sample_data_page.get_current_images()
        if not all_images:
            return

        current_index = self.annotation_editor.current_image_index
        new_index = current_index + direction

        if 0 <= new_index < len(all_images):
            self.annotation_editor.all_images = list(all_images)
            self.annotation_editor.load_new_image(all_images[new_index])

    def closeEvent(self, event):
        """应用关闭时统一清理资源"""
        # 停止监视器定时器
        if hasattr(self, '_monitor_timer') and self._monitor_timer:
            self._monitor_timer.stop()

        # 释放推理引擎（解除 YOLO 模型引用）
        if hasattr(self, 'inference_page') and hasattr(self.inference_page, 'engine'):
            self.inference_page.engine = None

        # 停止训练 worker 并清理训练资源
        if hasattr(self, 'training_page') and self.training_page:
            self.training_page._cleanup_training_resources()

        # 清空样本缩略图缓存
        if hasattr(self, 'sample_data_page'):
            self.sample_data_page._pixmap_cache.clear()

        # 清理 GPU 显存 + 强制 GC
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except ImportError:
            pass
        gc.collect()

        # 关闭 pynvml
        if self._nvml_initialized:
            try:
                import pynvml
                pynvml.nvmlShutdown()
            except Exception:
                pass

        # 关闭日志系统
        LogManager.stop()

        event.accept()


