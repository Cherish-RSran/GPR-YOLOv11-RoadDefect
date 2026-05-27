# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：utils.py
@IDE ：PyCharm
@Purpose ：工具函数
@Blog ：https://rsran.blog.csdn.net/
"""
# 工具函数模块
import platform
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List
from PySide6.QtWidgets import (QMessageBox, QPushButton, QLabel, QFrame, QWidget,
                                QComboBox, QDateEdit, QHBoxLayout, QVBoxLayout, QCheckBox)
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtCore import Qt, Signal, QDate
from .logger import logger


# 日历下拉样式（修复白色文字看不清问题）
CALENDAR_STYLE = '''
    QCalendarWidget {
        background-color: white;
    }
    QCalendarWidget QToolButton {
        color: #2c3e50; background-color: #ecf0f1;
        border: none; border-radius: 4px; padding: 4px;
    }
    QCalendarWidget QToolButton:hover {
        background-color: #d5dbdb;
    }
    QCalendarWidget QMenu {
        color: #2c3e50; background-color: white;
    }
    QCalendarWidget QSpinBox {
        color: #2c3e50; background-color: white;
    }
    QCalendarWidget QAbstractItemView:enabled {
        color: #2c3e50; background-color: white;
        selection-background-color: #1abc9c;
        selection-color: white;
    }
    QCalendarWidget QAbstractItemView:disabled {
        color: #bdc3c7;
    }
'''


def get_application_path():
    """获取应用程序所在路径（支持开发环境和打包后的环境）"""
    if getattr(sys, 'frozen', False):
        # 打包后的环境
        return Path(sys.executable).parent
    else:
        # 开发环境
        return Path(__file__).parent.parent


def get_timestamp_dirname():
    """生成时间戳目录名"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def check_dependencies():
    """检查必需的依赖是否安装"""
    missing_deps = []

    deps = [
        ('PySide6', 'PySide6'),
        ('cv2', 'opencv-python'),
        ('onnxruntime', 'onnxruntime'),
        ('torch', 'torch'),
        ('ultralytics', 'ultralytics'),
    ]

    for import_name, package_name in deps:
        try:
            __import__(import_name)
        except ImportError:
            missing_deps.append(package_name)

    return missing_deps


def open_file_explorer(path):
    """打开系统文件浏览器"""
    if platform.system() == 'Windows':
        subprocess.Popen(['explorer', str(path)])
    elif platform.system() == 'Darwin':  # macOS
        subprocess.Popen(['open', str(path)])
    else:  # Linux
        subprocess.Popen(['xdg-open', str(path)])


def get_image_files(directory, extensions=('.jpg', '.jpeg', '.png', '.bmp')):
    """获取目录下所有图片文件"""
    if not Path(directory).exists():
        return []

    image_files = []
    seen_files = set()  # 用于去重

    for ext in extensions:
        # 只搜索小写扩展名，避免重复
        for file_path in Path(directory).glob(f'*{ext}'):
            # 使用完整路径作为唯一标识
            file_key = str(file_path).lower()
            if file_key not in seen_files:
                seen_files.add(file_key)
                image_files.append(file_path)

    return sorted(image_files, key=lambda x: x.name)


class ClickableLabel(QLabel):
    """可点击的图片标签，点击发射 clicked(path) 信号"""
    clicked = Signal(str)

    def __init__(self, image_path: str, pixmap: QPixmap = None, parent=None):
        super().__init__(parent)
        self.image_path = image_path
        if pixmap is not None:
            self.setPixmap(pixmap)
            self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('点击放大查看')

    def mousePressEvent(self, event):
        self.clicked.emit(self.image_path)


def create_section_frame(title: str, parent=None):
    """创建带标题的分区块，返回 (frame, content_layout)"""
    frame = QFrame(parent)
    frame.setStyleSheet('''
        QFrame {
            background-color: white;
            border-radius: 10px;
            border: 1px solid #ecf0f1;
        }
    ''')

    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    title_label = QLabel(title)
    title_label.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
    title_label.setStyleSheet('''
        QLabel {
            padding: 10px 15px;
            background-color: #f8f9fa;
            border-bottom: 1px solid #ecf0f1;
            border-radius: 10px 10px 0 0;
            color: #2c3e50;
        }
    ''')
    layout.addWidget(title_label)

    content = QWidget()
    content_layout = QVBoxLayout(content)
    content_layout.setContentsMargins(15, 15, 15, 15)
    content_layout.setSpacing(10)
    layout.addWidget(content, stretch=1)

    return frame, content_layout


def save_column_widths(config_section: str, header) -> None:
    """保存表头列宽到配置"""
    widths = []
    for i in range(header.count()):
        widths.append(header.sectionSize(i))
    from .config import config
    config.set(config_section, 'column_widths', ','.join(map(str, widths)))


def load_column_widths(config_section: str, header) -> None:
    """从配置加载表头列宽"""
    from .config import config
    widths_str = config.get(config_section, 'column_widths', '')
    if widths_str:
        widths = list(map(int, widths_str.split(',')))
        for i, width in enumerate(widths):
            if i < header.count():
                header.resizeSection(i, width)


def get_merged_types(db_manager=None) -> List[str]:
    """合并已入库类型和已定义类别，用于筛选下拉框"""
    from .category_manager import CategoryManager
    db_types = set()
    cat_types = set()
    if db_manager:
        try:
            db_types = set(db_manager.get_risk_types())
        except Exception:
            logger.warning('[工具] 获取数据库风险类型失败')
    try:
        cat_types = set(CategoryManager().get_all())
    except Exception:
        logger.warning('[工具] 获取类别管理器类型失败')
    return sorted(db_types | cat_types)


def apply_calendar_style(date_edit: QDateEdit):
    """对 QDateEdit 的日历控件应用统一样式"""
    cal = date_edit.calendarWidget()
    if cal:
        cal.setStyleSheet(CALENDAR_STYLE)


def import_results_from_folder(folder_path, project_name, reports_dir, risk_types, db_manager,
                                copy_images=True):
    """共享的导入识别结果逻辑：扫描文件夹中的 .png/.jpg + .txt，逐条写入数据库"""
    folder = Path(folder_path)
    reports_dir = Path(reports_dir)
    imported_count = 0

    for img_file in list(folder.glob('*.png')) + list(folder.glob('*.jpg')):
        txt_file = folder / f"{img_file.stem}.txt"
        if not txt_file.exists():
            continue

        try:
            with open(txt_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            if not lines:
                continue

            # 复制图片到 reports 目录
            if copy_images:
                new_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{img_file.name}"
                dest_path = reports_dir / new_name
                shutil.copy2(img_file, dest_path)
                # 同步复制标注文件
                if txt_file.exists():
                    shutil.copy2(txt_file, reports_dir / f"{Path(new_name).stem}.txt")
            else:
                dest_path = img_file

            # 解析每一行标注
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 6:
                    class_id = int(parts[0])
                    confidence = float(parts[5])
                    risk_type = risk_types[class_id] if class_id < len(risk_types) else f'Class {class_id}'

                    db_manager.insert_risk(
                        image_path=str(dest_path) if copy_images else str(img_file),
                        detection_time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        project=project_name,
                        risk_type=risk_type,
                        confidence=confidence,
                        source_folder=folder.name
                    )
                    imported_count += 1

        except Exception as e:
            logger.exception(f'[工具] 导入识别结果失败 {img_file}')

    return imported_count


class FilterBar(QFrame):
    """通用筛选栏组件（项目 + 类型 + 日期范围 + 确定/重置）"""
    filterApplied = Signal(str, str, str, str)  # project, type, start, end

    def __init__(self, parent=None, show_overlay=False):
        super().__init__(parent)
        self._show_overlay = show_overlay
        self.init_ui()

    def init_ui(self):
        self.setStyleSheet('''
            QFrame {
                background-color: white;
                border-radius: 8px;
                border: 1px solid #e8e8e8;
                padding: 0px;
            }
        ''')
        self.setFixedHeight(50)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 20, 0)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        lbl_project = QLabel('项目:')
        lbl_project.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_project)
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(140)
        self.project_combo.setMaximumWidth(180)
        self.project_combo.addItem('全部')
        layout.addWidget(self.project_combo)

        lbl_type = QLabel('风险类型:')
        lbl_type.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_type)
        self.type_combo = QComboBox()
        self.type_combo.setMinimumWidth(120)
        self.type_combo.setMaximumWidth(160)
        self.type_combo.addItem('全部')
        layout.addWidget(self.type_combo)

        lbl_start = QLabel('开始时间:')
        lbl_start.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_start)
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDate(QDate.currentDate().addYears(-1))
        self.start_date.setMaximumWidth(140)
        apply_calendar_style(self.start_date)
        layout.addWidget(self.start_date)

        lbl_end = QLabel('结束时间:')
        lbl_end.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_end)
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDate(QDate.currentDate())
        self.end_date.setMaximumWidth(140)
        apply_calendar_style(self.end_date)
        layout.addWidget(self.end_date)

        self.apply_btn = QPushButton('确定')
        self.apply_btn.setFont(QFont('Microsoft YaHei', 9, QFont.Bold))
        self.apply_btn.setFixedSize(70, 28)
        self.apply_btn.setStyleSheet('''
            QPushButton {
                background-color: #1abc9c; color: white;
                border: none; border-radius: 4px;
            }
            QPushButton:hover { background-color: #16a085; }
        ''')
        self.apply_btn.clicked.connect(self._emit_filter)
        layout.addWidget(self.apply_btn)

        self.reset_btn = QPushButton('重置')
        self.reset_btn.setFont(QFont('Microsoft YaHei', 9))
        self.reset_btn.setFixedSize(60, 28)
        self.reset_btn.clicked.connect(self._emit_reset)
        layout.addWidget(self.reset_btn)

        if self._show_overlay:
            self.overlay_checkbox = QCheckBox('风险叠加')
            self.overlay_checkbox.setChecked(True)
            self.overlay_checkbox.setFont(QFont('Microsoft YaHei', 9))
            layout.addWidget(self.overlay_checkbox)
        else:
            self.overlay_checkbox = None

    def _emit_filter(self):
        self.filterApplied.emit(
            self.project_combo.currentText(),
            self.type_combo.currentText(),
            self.start_date.date().toString('yyyy-MM-dd'),
            self.end_date.date().toString('yyyy-MM-dd')
        )

    def _emit_reset(self):
        self.project_combo.setCurrentText('全部')
        self.type_combo.setCurrentText('全部')
        self.start_date.setDate(QDate.currentDate().addYears(-1))
        self.end_date.setDate(QDate.currentDate())
        self._emit_filter()

    def update_projects(self, projects: List[str]):
        """更新项目下拉选项"""
        current = self.project_combo.currentText()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        self.project_combo.addItem('全部')
        self.project_combo.addItems(projects)
        if current in projects or current == '全部':
            self.project_combo.setCurrentText(current)
        self.project_combo.blockSignals(False)

    def update_types(self, types: List[str]):
        """更新类型下拉选项"""
        current = self.type_combo.currentText()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        self.type_combo.addItem('全部')
        self.type_combo.addItems(types)
        if current in types or current == '全部':
            self.type_combo.setCurrentText(current)
        self.type_combo.blockSignals(False)

    def set_start_date(self, date: QDate):
        self.start_date.setDate(date)

    def set_end_date(self, date: QDate):
        self.end_date.setDate(date)

    def get_start_date(self) -> QDate:
        return self.start_date.date()

    def get_end_date(self) -> QDate:
        return self.end_date.date()


def show_success_message(parent, title: str, message: str):
    """显示成功消息，使用自定义'好的'按钮"""
    msg_box = QMessageBox(parent)
    msg_box.setIcon(QMessageBox.Icon.Information)
    msg_box.setWindowTitle(title)
    msg_box.setText(message)

    # 移除默认按钮
    msg_box.setStandardButtons(QMessageBox.StandardButton.NoButton)

    # 添加自定义"好的"按钮
    ok_btn = QPushButton('好的')
    ok_btn.setFont(QFont('Microsoft YaHei', 10))
    ok_btn.setFixedSize(80, 35)
    ok_btn.setCursor(parent.cursor() if parent else None)
    ok_btn.setStyleSheet('''
        QPushButton {
            background-color: #1abc9c;
            color: white;
            border: none;
            border-radius: 6px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #16a085;
        }
    ''')
    ok_btn.clicked.connect(msg_box.accept)
    msg_box.addButton(ok_btn, QMessageBox.ButtonRole.AcceptRole)

    # 使文本可选
    for label in msg_box.findChildren(QLabel):
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)

    msg_box.exec()
