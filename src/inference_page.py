# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：inference_page.py
@IDE ：PyCharm
@Purpose ：推理预测页面
@Blog ：https://rsran.blog.csdn.net/
"""
# 风险预测模块
import re
from pathlib import Path
from typing import List
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QPushButton, QLabel, QComboBox, QFileDialog,
                               QMessageBox, QRadioButton, QButtonGroup,
                               QDoubleSpinBox, QSlider, QProgressBar, QFrame,
                               QScrollArea, QDialog, QGraphicsView, QGraphicsScene,
                               QSizePolicy, QInputDialog)
from PySide6.QtCore import Qt, Signal, QThread, QTimer
from PySide6.QtGui import QPixmap, QFont, QPainter
from .onnx_inference import (ONNXInferenceEngine, get_available_models,
                              get_inference_device, get_model_expected_imgsz)
from .utils import (get_application_path, get_image_files, show_success_message,
                    ClickableLabel, create_section_frame, import_results_from_folder,
                    get_timestamp_dirname)
from .config import config
from .annotation_utils import AnnotationManager
from .database import DatabaseManager
from .logger import log_operation, log_warning, logger


class ZoomableGraphicsView(QGraphicsView):
    """支持滚轮缩放的图形视图"""
    def wheelEvent(self, event):
        factor = 1.15
        if event.angleDelta().y() > 0:
            self.scale(factor, factor)
        else:
            self.scale(1 / factor, 1 / factor)


class ImageViewerDialog(QDialog):
    """图片查看器对话框，支持切换上一张/下一张、缩放、平移"""
    currentIndexChanged = Signal(int)

    def __init__(self, image_paths: List[str], current_index: int, parent=None):
        super().__init__(parent)
        self.image_paths = image_paths
        self.current_index = current_index
        self.setMinimumSize(900, 650)
        self.resize(1100, 750)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 工具栏
        toolbar = QFrame()
        toolbar.setFixedHeight(44)
        toolbar.setStyleSheet('background-color: #f8f9fa; border-bottom: 1px solid #ecf0f1;')
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(10, 5, 10, 5)

        zoom_out_btn = QPushButton('🔍−')
        zoom_out_btn.setFixedSize(36, 32)
        zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        zoom_out_btn.clicked.connect(lambda: self.view.scale(1 / 1.2, 1 / 1.2))
        toolbar_layout.addWidget(zoom_out_btn)

        zoom_in_btn = QPushButton('🔍+')
        zoom_in_btn.setFixedSize(36, 32)
        zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        zoom_in_btn.clicked.connect(lambda: self.view.scale(1.2, 1.2))
        toolbar_layout.addWidget(zoom_in_btn)

        fit_btn = QPushButton('适应窗口')
        fit_btn.setFixedSize(80, 32)
        fit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fit_btn.clicked.connect(self.fit_image)
        toolbar_layout.addWidget(fit_btn)

        toolbar_layout.addStretch()

        self.prev_btn = QPushButton('◀ 上一张')
        self.prev_btn.setFixedSize(90, 32)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.clicked.connect(self.show_prev)
        toolbar_layout.addWidget(self.prev_btn)

        self.next_btn = QPushButton('下一张 ▶')
        self.next_btn.setFixedSize(90, 32)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self.show_next)
        toolbar_layout.addWidget(self.next_btn)

        layout.addWidget(toolbar)

        # 图片视图
        self.scene = QGraphicsScene()
        self.view = ZoomableGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.view.setStyleSheet('border: none; background-color: #2c3e50;')
        layout.addWidget(self.view)

        # 延迟加载图片，窗口先显示再加载，避免启动卡顿
        QTimer.singleShot(0, self.load_current_image)

    def load_current_image(self):
        """加载当前索引的图片"""
        path = self.image_paths[self.current_index]
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        self.scene.clear()
        self.pixmap_item = self.scene.addPixmap(pixmap)
        self.scene.setSceneRect(pixmap.rect())
        self.setWindowTitle(f'图片查看 - {Path(path).name}')
        self.currentIndexChanged.emit(self.current_index)
        QTimer.singleShot(50, self.fit_image)

    def show_prev(self):
        """上一张"""
        if self.current_index > 0:
            self.current_index -= 1
            self.load_current_image()
        else:
            QMessageBox.information(self, '提示', '已是第一张图片')

    def show_next(self):
        """下一张"""
        if self.current_index < len(self.image_paths) - 1:
            self.current_index += 1
            self.load_current_image()
        else:
            QMessageBox.information(self, '提示', '已是最后一张图片')

    def keyPressEvent(self, event):
        """键盘切换图片"""
        if event.key() == Qt.Key.Key_A:
            self.show_prev()
        elif event.key() == Qt.Key.Key_D:
            self.show_next()
        else:
            super().keyPressEvent(event)

    def fit_image(self):
        """适应窗口"""
        self.view.fitInView(self.pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)


class InferenceWorker(QThread):
    """推理工作线程"""

    progress_updated = Signal(str)
    finished = Signal(list, str)

    def __init__(self, engine: ONNXInferenceEngine, image_paths: List[str],
                 output_dir: str, classes: List[str]):
        super().__init__()
        self.engine = engine
        self.image_paths = image_paths
        self.output_dir = output_dir
        self.classes = classes

    def run(self):
        """执行推理"""
        try:
            results = self.engine.infer_batch(
                self.image_paths,
                self.output_dir,
                self.classes
            )
            self.finished.emit(results, self.output_dir)
        except Exception as e:
            logger.exception('[风险预测] 推理异常')
            self.progress_updated.emit(f"推理失败: {str(e)}")
            self.finished.emit([], self.output_dir)


class InferencePage(QWidget):
    """风险预测页面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.models_dir = get_application_path() / 'models'
        self.results_dir = get_application_path() / 'results'
        self.samples_dir = get_application_path() / 'samples' / 'labels' / 'train'

        self.current_images: List[str] = []
        self.engine: ONNXInferenceEngine = None
        self.worker: InferenceWorker = None
        self._viewer_images: List[str] = []
        self._current_output_dir: str = ''
        self._inference_total = 0
        self._inference_current = 0
        self.db_manager = DatabaseManager(str(get_application_path() / config.database_path))

        self.init_ui()
        self.refresh_models()
        # 从配置恢复上次选择的模型
        saved = config.get('Inference', 'default_model', '')
        if saved:
            idx = self.model_combo.findData(saved)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)

    def init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 工具栏
        toolbar = QFrame()
        toolbar.setFixedHeight(50)
        toolbar.setStyleSheet('background-color: white; border-bottom: 1px solid #ecf0f1;')
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(20, 10, 20, 10)

        # 标题
        title_label = QLabel('风险预测')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setStyleSheet('color: #2c3e50;')
        toolbar_layout.addWidget(title_label)

        toolbar_layout.addStretch()

        # 推理设备显示
        device = get_inference_device()
        self.device_label = QLabel(f'推理设备: {device}')
        self.device_label.setFont(QFont('Microsoft YaHei', 9))
        self.device_label.setStyleSheet('color: #7f8c8d; padding: 5px 10px; '
                                     'background-color: #ecf0f1; border-radius: 4px;')
        toolbar_layout.addWidget(self.device_label)

        layout.addWidget(toolbar)

        # 主内容区
        content = QWidget()
        content.setStyleSheet('background-color: #f8f9fa;')
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(20)

        # 左侧参数区
        left_widget = QWidget()
        left_widget.setFixedWidth(400)
        left_widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        left_widget.setStyleSheet('background-color: white; border-radius: 10px; border: 1px solid #ecf0f1;')
        left_layout = QVBoxLayout(left_widget)
        left_layout.setSpacing(15)

        # 模型选择区
        model_frame, model_content_layout = create_section_frame('模型选择')
        model_layout = QGridLayout()
        model_layout.setContentsMargins(0, 0, 0, 0)
        model_layout.setSpacing(10)
        model_content_layout.addLayout(model_layout)

        lbl = QLabel('模型文件:')
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setFixedWidth(90)
        model_layout.addWidget(lbl, 0, 0)
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(200)
        self.model_combo.setFont(QFont('Microsoft YaHei', 9))
        self.model_combo.setEditable(True)
        self.model_combo.lineEdit().setReadOnly(True)
        self.model_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        model_layout.addWidget(self.model_combo, 0, 1)
        self.model_combo.currentIndexChanged.connect(self._on_model_selected)

        self.refresh_btn = QPushButton('🔄')
        self.refresh_btn.setFont(QFont('Microsoft YaHei', 9))
        self.refresh_btn.setFixedSize(32, 32)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.setToolTip('重新扫描模型目录并刷新可用模型列表')
        self.refresh_btn.setStyleSheet(
            'QPushButton { background-color: #ecf0f1; border: none; border-radius: 4px; }'
            'QPushButton:hover { background-color: #bdc3c7; }')
        self.refresh_btn.clicked.connect(self.refresh_models)
        model_layout.addWidget(self.refresh_btn, 0, 2)

        lbl = QLabel('模型说明:')
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setFixedWidth(90)
        model_layout.addWidget(lbl, 1, 0)
        self.model_info_label = QLabel('请选择 ONNX 模型文件')
        self.model_info_label.setFont(QFont('Microsoft YaHei', 8))
        self.model_info_label.setStyleSheet('color: #7f8c8d;')
        self.model_info_label.setWordWrap(True)
        self.model_info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        model_layout.addWidget(self.model_info_label, 1, 1, 1, 2)

        # 模型文件说明（放在 grid 外层的 VBoxLayout 中，与参数说明宽度一致）
        model_desc = QLabel(
            '<b>ONNX</b> — 轻量、跨平台、推理速度快，<span style="color:#27ae60;font-weight:bold;">推荐优先使用</span><br>'
            '<b>PT</b> — PyTorch 原始格式，加载慢、体积大，仅建议用于验证<br>'
            '<span style="color:#7f8c8d;font-size:7pt;">'
            '下拉列表中已标注文件大小供参考</span>'
        )
        model_desc.setFont(QFont('Microsoft YaHei', 8))
        model_desc.setStyleSheet('color: #7f8c8d; line-height: 1.3;')
        model_desc.setWordWrap(True)
        model_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        model_desc.setTextInteractionFlags(Qt.TextSelectableByMouse)
        model_content_layout.addWidget(model_desc)

        left_layout.addWidget(model_frame)
        model_frame.setObjectName('model_frame')
        model_frame.setStyleSheet(
            'QFrame#model_frame { background-color: transparent; border: none; }')

        # 参数配置区
        param_frame, param_content_layout = create_section_frame('参数配置')
        param_layout = QGridLayout()
        param_layout.setContentsMargins(0, 0, 0, 0)
        param_layout.setSpacing(10)
        param_content_layout.addLayout(param_layout)

        # 置信度阈值
        lbl = QLabel('置信度:')
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setFixedWidth(90)
        param_layout.addWidget(lbl, 0, 0)
        conf_layout = QHBoxLayout()
        self.conf_slider = QSlider(Qt.Orientation.Horizontal)
        self.conf_slider.setRange(0, 100)
        self.conf_slider.setValue(int(float(config.get('Inference', 'default_conf', '0.6')) * 100))
        self.conf_slider.valueChanged.connect(self.on_conf_slider_changed)
        conf_layout.addWidget(self.conf_slider)

        self.conf_spin = QDoubleSpinBox()
        self.conf_spin.setRange(0.0, 1.0)
        self.conf_spin.setSingleStep(0.05)
        self.conf_spin.setValue(config.get_float('Inference', 'default_conf', 0.6))
        self.conf_spin.setDecimals(2)
        self.conf_spin.setFixedWidth(70)
        self.conf_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.conf_spin.valueChanged.connect(self.on_conf_spin_changed)
        conf_layout.addWidget(self.conf_spin)

        param_layout.addLayout(conf_layout, 0, 1)

        # IoU 阈值
        lbl = QLabel('IoU 阈值:')
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setFixedWidth(90)
        param_layout.addWidget(lbl, 1, 0)
        iou_layout = QHBoxLayout()
        self.iou_slider = QSlider(Qt.Orientation.Horizontal)
        self.iou_slider.setRange(0, 100)
        self.iou_slider.setValue(int(float(config.get('Inference', 'default_iou', '0.45')) * 100))
        self.iou_slider.valueChanged.connect(self.on_iou_slider_changed)
        iou_layout.addWidget(self.iou_slider)

        self.iou_spin = QDoubleSpinBox()
        self.iou_spin.setRange(0.0, 1.0)
        self.iou_spin.setSingleStep(0.05)
        self.iou_spin.setValue(config.get_float('Inference', 'default_iou', 0.45))
        self.iou_spin.setDecimals(2)
        self.iou_spin.setFixedWidth(70)
        self.iou_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.iou_spin.valueChanged.connect(self.on_iou_spin_changed)
        iou_layout.addWidget(self.iou_spin)

        param_layout.addLayout(iou_layout, 1, 1)

        # imgsz（推理尺寸）
        lbl = QLabel('imgsz:')
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setFixedWidth(90)
        param_layout.addWidget(lbl, 2, 0)
        imgsz_row = QHBoxLayout()
        self.imgsz_combo = QComboBox()
        self.imgsz_combo.addItems(['512', '640', '768', '800', '832', '1024', '1280'])
        self.imgsz_combo.setCurrentText(config.get('Inference', 'default_imgsz', '800'))
        self.imgsz_combo.setFixedWidth(100)
        self.imgsz_combo.setEditable(True)
        self.imgsz_combo.lineEdit().setReadOnly(True)
        self.imgsz_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        imgsz_row.addWidget(self.imgsz_combo)
        imgsz_desc = QLabel('推理时的图片尺寸<br>'
                            '<span style="color:#e74c3c;font-weight:bold;">切换模型时自动从数据库匹配</span>')
        imgsz_desc.setFont(QFont('Microsoft YaHei', 6))
        imgsz_desc.setStyleSheet('color: #7f8c8d;')
        imgsz_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        imgsz_row.addWidget(imgsz_desc, stretch=1)
        param_layout.addLayout(imgsz_row, 2, 1)

        # 间距参考模型选择区
        param_content_layout.setSpacing(12)

        # 说明文字（放在 grid 外层的 VBoxLayout 中，避免行高计算问题）
        conf_desc = QLabel(
            '高于阈值的检测框才会显示<br>'
            '<span style="color:#e74c3c;font-weight:bold;">▸ 偏高 0.7~0.9</span> 误检少，但可能 <span style="color:#e67e22;">漏检</span><br>'
            '<span style="color:#27ae60;font-weight:bold;">▸ 偏低 0.3~0.5</span> 检出多，但 <span style="color:#e74c3c;">误检</span> 增加'
        )
        conf_desc.setFont(QFont('Microsoft YaHei', 8))
        conf_desc.setStyleSheet('color: #7f8c8d; line-height: 1.3;')
        conf_desc.setWordWrap(True)
        conf_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        conf_desc.setTextInteractionFlags(Qt.TextSelectableByMouse)
        param_content_layout.addWidget(conf_desc)

        # IoU 说明
        iou_desc = QLabel(
            '用于去除重叠的检测框<br>'
            '<span style="color:#e74c3c;font-weight:bold;">▸ 偏低 0.3~0.4</span> 去重更严格，框更精简<br>'
            '<span style="color:#27ae60;font-weight:bold;">▸ 偏高 0.5~0.6</span> 保留更多重叠框<br>'
            '默认 <b style="color:#3498db;">0.45</b> 多数场景表现最佳'
        )
        iou_desc.setFont(QFont('Microsoft YaHei', 8))
        iou_desc.setStyleSheet('color: #7f8c8d; line-height: 1.3;')
        iou_desc.setWordWrap(True)
        iou_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        iou_desc.setTextInteractionFlags(Qt.TextSelectableByMouse)
        param_content_layout.addWidget(iou_desc)

        left_layout.addWidget(param_frame)
        param_frame.setObjectName('param_frame')
        param_frame.setStyleSheet(
            'QFrame#param_frame { background-color: transparent; border: none; }')

        # 输入选择区
        input_frame, input_content_layout = create_section_frame('输入选择')
        input_layout = QGridLayout()
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(10)
        input_content_layout.addLayout(input_layout)

        self.input_type_group = QButtonGroup()
        self.input_type_group.buttonClicked.connect(self.on_input_type_changed)

        folder_radio = QRadioButton('文件夹 (批量)')
        folder_radio.setChecked(True)
        self.input_type_group.addButton(folder_radio, 1)
        input_layout.addWidget(folder_radio, 0, 1)

        single_radio = QRadioButton('单张图片')
        self.input_type_group.addButton(single_radio, 0)
        input_layout.addWidget(single_radio, 0, 0)

        # 选择按钮
        self.select_input_btn = QPushButton('📁 选择输入')
        self.select_input_btn.setFont(QFont('Microsoft YaHei', 9))
        self.select_input_btn.setFixedSize(100, 32)
        self.select_input_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.select_input_btn.setToolTip('选择单张图片或文件夹作为推理输入')
        self.select_input_btn.setStyleSheet('''
            QPushButton {
                background-color: #3498db; color: white;
                border: none; border-radius: 4px;
                outline: none;
            }
            QPushButton:hover { background-color: #2980b9; }
        ''')
        self.select_input_btn.clicked.connect(self.select_input)
        input_layout.addWidget(self.select_input_btn, 1, 0)

        # 选中的输入显示
        self.selected_input_label = QLabel('未选择')
        self.selected_input_label.setFont(QFont('Microsoft YaHei', 8))
        self.selected_input_label.setStyleSheet('color: #7f8c8d;')
        self.selected_input_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.selected_input_label.setWordWrap(True)
        input_layout.addWidget(self.selected_input_label, 1, 1)

        left_layout.addWidget(input_frame)
        input_frame.setObjectName('input_frame')
        input_frame.setStyleSheet(
            'QFrame#input_frame { background-color: transparent; border: none; }')

        # 弹性空间：将下方进度条和按钮推到底部，与右侧预览区对齐
        left_layout.addStretch(1)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFixedHeight(22)
        self.progress_bar.setFormat('')
        self.progress_bar.setStyleSheet('''
            QProgressBar {
                border: 1px solid #ddd;
                border-radius: 8px;
                text-align: center;
                font-size: 11px;
                background-color: #ecf0f1;
            }
            QProgressBar::chunk {
                background-color: #1abc9c;
                border-radius: 6px;
            }
        ''')
        left_layout.addWidget(self.progress_bar)

        # 按钮区
        button_layout = QHBoxLayout()

        self.start_btn = QPushButton('🚀 开始识别')
        self.start_btn.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        self.start_btn.setFixedSize(120, 40)
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.setStyleSheet('background-color: #1abc9c; color: white; '
                                    'border: none; border-radius: 8px;')
        self.start_btn.clicked.connect(self.start_inference)
        button_layout.addWidget(self.start_btn)

        self.stop_btn = QPushButton('⏹️ 停止')
        self.stop_btn.setFont(QFont('Microsoft YaHei', 10))
        self.stop_btn.setFixedSize(100, 40)
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setStyleSheet('background-color: #e74c3c; color: white; '
                                   'border: none; border-radius: 8px;')
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_inference)
        button_layout.addWidget(self.stop_btn)

        left_layout.addLayout(button_layout)

        # 统一左侧交互组件高度（跳过滑块、数值框、说明文字）
        UNIFORM_HEIGHT = 30
        for grid, exclude_rows in [
            (model_layout, {2}),
            (param_layout, set()),
        ]:
            for row in range(grid.rowCount()):
                if row in exclude_rows:
                    continue
                for col in range(grid.columnCount()):
                    item = grid.itemAtPosition(row, col)
                    if item and item.widget():
                        item.widget().setFixedHeight(UNIFORM_HEIGHT)
        # 滑块保持自身高度，仅设左边标签对齐
        # 输入选择区组件
        self.select_input_btn.setFixedHeight(UNIFORM_HEIGHT)
        self.selected_input_label.setFixedHeight(UNIFORM_HEIGHT)

        # 右侧预览区
        right_widget = QWidget()
        right_widget.setStyleSheet('background-color: white; border-radius: 10px; border: 1px solid #ecf0f1;')
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # 预览标题
        preview_header = QFrame()
        preview_header.setFixedHeight(40)
        preview_header.setStyleSheet('background-color: #f8f9fa; '
                                    'border-bottom: 1px solid #ecf0f1; '
                                    'border-radius: 10px 10px 0 0;')
        header_layout = QHBoxLayout(preview_header)
        header_layout.setContentsMargins(15, 0, 15, 0)

        preview_title = QLabel('预览结果')
        preview_title.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        preview_title.setStyleSheet('color: #2c3e50; border: none;')
        header_layout.addWidget(preview_title)

        header_layout.addStretch()

        import_btn = QPushButton('📥 导入')
        import_btn.setFont(QFont('Microsoft YaHei', 9))
        import_btn.setFixedSize(80, 28)
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.setToolTip('加载已有识别结果的目录作为预览')
        import_btn.setStyleSheet('''
            QPushButton {
                background-color: #3498db; color: white;
                border: none; border-radius: 4px;
            }
            QPushButton:hover { background-color: #2980b9; }
        ''')
        import_btn.clicked.connect(self.import_for_preview)
        header_layout.addWidget(import_btn)

        export_btn = QPushButton('📤 导出')
        export_btn.setFont(QFont('Microsoft YaHei', 9))
        export_btn.setFixedSize(80, 28)
        export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_btn.setToolTip('将识别结果文件夹导入至报表分析中')
        export_btn.setStyleSheet('''
            QPushButton {
                background-color: #3498db; color: white;
                border: none; border-radius: 4px;
            }
            QPushButton:hover { background-color: #2980b9; }
        ''')
        export_btn.clicked.connect(self.export_to_reports)
        header_layout.addWidget(export_btn)

        right_layout.addWidget(preview_header)

        # 预览内容区
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setStyleSheet('border: none;')

        self.preview_widget = QWidget()
        self.preview_layout = QVBoxLayout(self.preview_widget)
        self.preview_layout.setSpacing(10)
        self.preview_layout.setContentsMargins(10, 10, 10, 10)

        self.preview_label = QLabel('暂无预览')
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet('color: #95a5a6; font-size: 14px;')
        self.preview_layout.addWidget(self.preview_label, stretch=1)

        self.preview_scroll.setWidget(self.preview_widget)
        right_layout.addWidget(self.preview_scroll)

        content_layout.addWidget(left_widget)
        content_layout.addWidget(right_widget, stretch=1)

        layout.addWidget(content)

    def refresh_models(self):
        """刷新模型列表，同时重置置信度和阈值为默认值"""
        models = get_available_models(self.models_dir)
        self.model_combo.clear()

        for name in models:
            path = self.models_dir / name
            size_text = ''
            if path.exists():
                size = path.stat().st_size
                for unit in ['B', 'KB', 'MB', 'GB']:
                    if size < 1024:
                        size_text = f"{size:.1f} {unit}"
                        break
                    size /= 1024
            display = f"{name}  ({size_text})" if size_text else name
            self.model_combo.addItem(display, userData=name)

        if self.model_combo.count() == 0:
            self.model_info_label.setText('未找到模型文件')
            self.model_info_label.setStyleSheet('color: #e74c3c;')
        else:
            onnx_count = sum(1 for n in models if n.endswith('.onnx'))
            pt_count = sum(1 for n in models if n.endswith('.pt'))
            self.model_info_label.setText(f'{onnx_count}个onnx模型、{pt_count}个pt模型')
            self.model_info_label.setStyleSheet('color: #27ae60;')

            # 刷新时选中配置中的默认模型
            saved = config.get('Inference', 'default_model', '')
            idx = self.model_combo.findData(saved) if saved else -1
            self.model_combo.setCurrentIndex(max(0, idx))

        # 从配置读取置信度、IoU 默认值
        self.conf_slider.setValue(int(float(config.get('Inference', 'default_conf', '0.6')) * 100))
        self.conf_spin.setValue(config.get_float('Inference', 'default_conf', 0.6))
        self.iou_slider.setValue(int(float(config.get('Inference', 'default_iou', '0.45')) * 100))
        self.iou_spin.setValue(config.get_float('Inference', 'default_iou', 0.45))

        # 重置 imgsz 并从数据库匹配
        self.imgsz_combo.setCurrentText(config.get('Inference', 'default_imgsz', '800'))
        idx = self.model_combo.currentIndex()
        self._on_model_selected(idx)

    def _on_model_selected(self, index: int):
        """模型选择变更时，从数据库或 ONNX 元数据匹配 imgsz"""
        name = self.model_combo.itemData(index)
        if name:
            # 优先从数据库匹配
            try:
                imgsz = self.db_manager.get_model_imgsz(name)
                if imgsz is not None:
                    self.imgsz_combo.setCurrentText(str(imgsz))
                    return
            except Exception:
                logger.debug('[风险预测] 数据库未匹配模型 %s，尝试 ONNX 元数据', name)
            # 回退到 ONNX 元数据检测
            try:
                model_file = self.models_dir / name
                detected = get_model_expected_imgsz(str(model_file))
                if detected is not None:
                    self.imgsz_combo.setCurrentText(str(detected))
            except Exception:
                logger.debug('[风险预测] ONNX 元数据也未匹配模型 %s，使用默认 imgsz', name)

    def on_conf_slider_changed(self, value: int):
        """置信度滑块改变"""
        self.conf_spin.setValue(value / 100.0)

    def on_conf_spin_changed(self, value: float):
        """置信度输入框改变"""
        self.conf_slider.setValue(int(value * 100))

    def on_iou_slider_changed(self, value: int):
        """IoU 滑块改变"""
        self.iou_spin.setValue(value / 100.0)

    def on_iou_spin_changed(self, value: float):
        """IoU 输入框改变"""
        self.iou_slider.setValue(int(value * 100))

    def on_input_type_changed(self, button):
        """输入类型改变"""
        self.selected_input_label.setText('未选择')
        self.current_images.clear()
        self._clear_preview()
        self._stop_pulse()
        self.progress_bar.setFormat('')

    def select_input(self):
        """选择输入"""
        input_type = self.input_type_group.checkedId()
        predict_dir = get_application_path() / 'predict'

        if input_type == 0:  # 单张图片
            default_dir = str(predict_dir)
            file_path, _ = QFileDialog.getOpenFileName(
                self, '选择图片', default_dir,
                '图片文件 (*.jpg *.jpeg *.png *.bmp)'
            )
            if file_path:
                self.current_images = [file_path]
                self.selected_input_label.setText(Path(file_path).name)
        else:  # 文件夹
            default_dir = str(predict_dir)
            folder_path = QFileDialog.getExistingDirectory(
                self, '选择图片文件夹', default_dir
            )
            if folder_path:
                self.current_images = get_image_files(folder_path)
                self.selected_input_label.setText(f'{len(self.current_images)} 张图片')

        if self.current_images:
            total = len(self.current_images)
            self.progress_bar.setFormat(f'0 / {total}')
            self.progress_bar.setValue(0)

        # 方案B：选择输入后同步预览并脉冲提示可开始
        if self.current_images:
            self._show_input_preview(self.current_images)
            self._start_pulse()
        else:
            self._stop_pulse()

    def _start_pulse(self):
        """开始按钮脉冲动画"""
        self._stop_pulse()
        self._pulse_on = False
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._toggle_pulse)
        self._pulse_timer.start(800)

    def _toggle_pulse(self):
        """切换脉冲边框（绿色背景不变，边框色闪烁）"""
        self._pulse_on = not self._pulse_on
        if self._pulse_on:
            self.start_btn.setStyleSheet(
                'background-color: #1abc9c; color: white; '
                'border: 4px solid #e67e22; border-radius: 8px;')
        else:
            self.start_btn.setStyleSheet(
                'background-color: #1abc9c; color: white; '
                'border: none; border-radius: 8px;')

    def _stop_pulse(self):
        """停止脉冲动画"""
        t = getattr(self, '_pulse_timer', None)
        if t:
            t.stop()
            t.deleteLater()
            self._pulse_timer = None
        self.start_btn.setStyleSheet(
            'background-color: #1abc9c; color: white; '
            'border: none; border-radius: 8px;')

    def _show_input_preview(self, images):
        """在右侧预览区显示输入图片"""
        self._clear_preview()
        if len(images) == 1:
            self._show_single_preview(images[0])
        else:
            self._show_grid_preview(images)

    def start_inference(self):
        """开始推理"""
        if not self.current_images:
            QMessageBox.warning(self, '警告', '请先选择输入图片！')
            return

        model_name = self.model_combo.currentData()
        if not model_name:
            model_name = self.model_combo.currentText()
            QMessageBox.warning(self, '警告', '请先选择模型！')
            return

        model_path = self.models_dir / model_name
        if not model_path.exists():
            QMessageBox.warning(self, '警告', f'模型文件不存在: {model_path}')
            return

        # 创建推理引擎
        try:
            self.engine = ONNXInferenceEngine(
                str(model_path),
                conf_threshold=self.conf_spin.value(),
                iou_threshold=self.iou_spin.value(),
                device=get_inference_device(),
                imgsz=int(self.imgsz_combo.currentText())
            )
            self.engine.progress_updated.connect(self.on_progress_updated)
        except Exception as e:
            QMessageBox.critical(self, '错误', f'模型加载失败: {str(e)}')
            logger.exception('推理模型加载失败: %s', model_path)
            return

        # 加载类别
        ann_manager = AnnotationManager(self.samples_dir)
        classes = ann_manager.classes

        # 创建输出目录
        output_dir = self.results_dir / get_timestamp_dirname()

        # 创建工作线程
        self.worker = InferenceWorker(
            self.engine, self.current_images, str(output_dir), classes
        )
        self.worker.progress_updated.connect(self.on_progress_updated)
        self.worker.finished.connect(self.on_inference_finished)

        # 更新UI状态（停止脉冲、禁用开始按钮、启用停止按钮）
        self._stop_pulse()
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        total = len(self.current_images)
        self._inference_total = total
        self._inference_current = 0
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat(f'0 / {total}')

        # 启动线程
        self.worker.start()
        log_operation('风险预测', '开始推理', f'模型={model_name} 图片数={len(self.current_images)}')

    def stop_inference(self):
        """停止推理"""
        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()
            self._stop_pulse()
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            completed = self._inference_current
            remaining = self._inference_total - completed
            QMessageBox.information(
                self, '推理已停止',
                f'已完成 {completed} 张推理，未完成 {remaining} 张'
            )
            self.progress_bar.setFormat(f'已停止（{completed}/{self._inference_total}）')
        log_operation('风险预测', '停止推理')

    def on_progress_updated(self, message: str):
        """进度更新"""
        self.progress_bar.setFormat(message)

        # 更新进度条（格式: "3/10" 或 "处理 3/10: xxx.jpg"）
        m = re.search(r'(\d+)\s*/\s*(\d+)', message)
        if m:
            current = int(m.group(1))
            total = int(m.group(2))
            self._inference_current = current
            self._inference_total = total
            progress = int((current / total) * 100)
            self.progress_bar.setValue(progress)

    def on_inference_finished(self, results: List[str], output_dir: str):
        """推理完成"""
        self._stop_pulse()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress_bar.setValue(100)

        if results:
            show_success_message(
                self, '完成',
                f'推理完成！处理了 {len(results)} 张图片\n\n'
                f'结果保存在:\n{output_dir}'
            )

            # 在预览窗口中显示结果（与输入预览一致的单张/网格布局）
            self._show_input_preview(results)
            self._current_output_dir = output_dir
            log_operation('风险预测', '推理完成', f'处理 {len(results)} 张图片')
        else:
            QMessageBox.warning(self, '完成', '推理完成，但没有处理任何图片。')
            log_warning('风险预测', '推理完成', '无图片被处理')

        self.progress_bar.setFormat('✓ 完成')

    def export_to_reports(self):
        """导出识别结果至报表分析"""
        default_dir = self._current_output_dir or str(get_application_path() / 'results')
        folder_path = QFileDialog.getExistingDirectory(
            self, '选择识别结果文件夹', default_dir
        )
        if not folder_path:
            return

        project_name, ok = QInputDialog.getText(
            self, '项目名称', '请输入项目名称：', text='未命名项目'
        )
        if not ok or not project_name.strip():
            return
        project_name = project_name.strip()

        reports_dir = get_application_path() / 'reports'
        reports_dir.mkdir(parents=True, exist_ok=True)
        imported_count = import_results_from_folder(
            folder_path, project_name, reports_dir, config.risk_types, self.db_manager
        )

        if imported_count > 0:
            show_success_message(self, '导入成功', f'成功导入 {imported_count} 条记录到报表')
        else:
            QMessageBox.warning(self, '导入失败', '未找到有效的识别结果（.png/.jpg + .txt）')

    def import_for_preview(self):
        """导入图片到预览窗口"""
        msg = QMessageBox(self)
        msg.setWindowTitle('导入图片')
        msg.setText('请选择导入方式：')
        single_btn = msg.addButton('单张图片', QMessageBox.ButtonRole.ActionRole)
        folder_btn = msg.addButton('图片文件夹', QMessageBox.ButtonRole.ActionRole)
        msg.addButton(QMessageBox.StandardButton.Cancel)
        msg.exec()

        predict_dir = str(get_application_path() / 'results')

        if msg.clickedButton() == single_btn:
            file_path, _ = QFileDialog.getOpenFileName(
                self, '选择图片', predict_dir,
                '图片文件 (*.jpg *.jpeg *.png *.bmp)'
            )
            if file_path:
                self._clear_preview()
                self._show_single_preview(file_path)
        elif msg.clickedButton() == folder_btn:
            folder_path = QFileDialog.getExistingDirectory(
                self, '选择图片文件夹', predict_dir
            )
            if folder_path:
                images = get_image_files(folder_path)
                if images:
                    self._clear_preview()
                    self._show_grid_preview(images)

    def _clear_preview(self):
        """清除预览内容"""
        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _show_single_preview(self, image_path: str):
        """显示单张图片预览"""
        self._viewer_images = [image_path]
        pixmap = QPixmap(image_path)
        if pixmap.isNull():
            return

        # 图片外框
        frame = QFrame()
        frame.setStyleSheet('''
            QFrame {
                background-color: white;
                border: 1px solid #ecf0f1;
                border-radius: 8px;
            }
        ''')
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(10, 10, 10, 10)

        scaled = pixmap.scaled(
            600, 500,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        label = ClickableLabel(image_path)
        label.setPixmap(scaled)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.clicked.connect(lambda p: self._open_viewer(p))
        frame_layout.addWidget(label)

        self.preview_layout.addWidget(frame, stretch=1)

        # 文件名
        name_label = QLabel(Path(image_path).name)
        name_label.setFont(QFont('Microsoft YaHei', 9))
        name_label.setStyleSheet('color: #7f8c8d;')
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_layout.addWidget(name_label)

        # 提示
        hint = QLabel('点击图片放大查看（支持缩放、平移、滚轮）')
        hint.setFont(QFont('Microsoft YaHei', 8))
        hint.setStyleSheet('color: #bdc3c7;')
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_layout.addWidget(hint)

        self.preview_layout.addStretch()

    def _show_grid_preview(self, image_paths: list):
        """显示文件夹网格预览（每行3张）"""
        self._viewer_images = [str(p) for p in image_paths]
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setSpacing(12)

        for i, path in enumerate(image_paths):
            row = i // 3
            col = i % 3

            path_str = str(path)
            pixmap = QPixmap(path_str)
            if pixmap.isNull():
                continue

            scaled = pixmap.scaled(
                200, 150,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            item_frame = QFrame()
            item_frame.setStyleSheet('''
                QFrame {
                    background-color: white;
                    border: 1px solid #ecf0f1;
                    border-radius: 6px;
                }
                QFrame:hover { border-color: #1abc9c; }
            ''')
            item_layout = QVBoxLayout(item_frame)
            item_layout.setContentsMargins(5, 5, 5, 5)
            item_layout.setSpacing(3)

            label = ClickableLabel(path_str)
            label.setPixmap(scaled)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.clicked.connect(lambda p: self._open_viewer(p))
            item_layout.addWidget(label)

            name = QLabel(Path(path_str).name)
            name.setFont(QFont('Microsoft YaHei', 7))
            name.setStyleSheet('color: #7f8c8d; border: none;')
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setWordWrap(True)
            item_layout.addWidget(name)

            grid.addWidget(item_frame, row, col)

        self.preview_layout.addWidget(grid_widget)
        self.preview_layout.addStretch()

    def _open_viewer(self, image_path: str):
        """打开图片查看器对话框"""
        try:
            current_index = self._viewer_images.index(image_path)
        except ValueError:
            current_index = 0
        dialog = ImageViewerDialog(self._viewer_images, current_index, self)
        dialog.exec()


