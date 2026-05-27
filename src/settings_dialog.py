# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：settings_dialog.py
@IDE ：PyCharm
@Purpose ：设置对话框
@Blog ：https://rsran.blog.csdn.net/
"""
# 设置对话框模块
import urllib.error
import urllib.request
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QWidget,
                               QTabWidget, QLineEdit, QLabel, QPushButton,
                               QFormLayout, QMessageBox, QSpinBox,
                               QDoubleSpinBox, QListWidget,
                               QListWidgetItem, QAbstractItemView,
                               QTextBrowser)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from .logger import logger
from .config import config
from .utils import show_success_message
from .category_manager import CategoryManager


class SettingsDialog(QDialog):
    """设置对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = config
        self.cat_manager = CategoryManager()
        self._map_changed = False
        self.init_ui()
        self.load_settings()
        self.apply_theme()

    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle('系统设置')
        self.setMinimumSize(750, 600)

        # 主布局
        layout = QVBoxLayout(self)
        layout.setSpacing(0)

        # 选项卡
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.create_map_tab(), '地图设置')
        self.tab_widget.addTab(self.create_sample_types_tab(), '样本类别')
        self.tab_widget.addTab(self.create_manual_tab(), '操作说明')
        self.tab_widget.addTab(self.create_about_tab(), '关于')
        layout.addWidget(self.tab_widget)

        # 底部按钮
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.save_btn = QPushButton('保存')
        self.save_btn.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        self.save_btn.setFixedSize(80, 35)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_settings)
        button_layout.addWidget(self.save_btn)

        self.cancel_btn = QPushButton('取消')
        self.cancel_btn.setFont(QFont('Microsoft YaHei', 10))
        self.cancel_btn.setFixedSize(80, 35)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_btn)

        layout.addLayout(button_layout)

    # ==================== 地图设置 ====================

    def create_map_tab(self) -> QWidget:
        """创建地图设置选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(20)
        layout.setContentsMargins(30, 30, 30, 30)

        form = QFormLayout()
        form.setSpacing(15)

        # 天地图 Key
        self.tianditu_key_input = QLineEdit()
        self.tianditu_key_input.setPlaceholderText('请输入天地图 API Key')
        self.tianditu_key_input.setFixedHeight(35)
        form.addRow('天地图 API Key:', self.tianditu_key_input)

        # 测试按钮
        test_btn = QPushButton('测试连接')
        test_btn.setFont(QFont('Microsoft YaHei', 9))
        test_btn.setFixedSize(80, 30)
        test_btn.clicked.connect(self.test_map_connection)
        form.addRow('', test_btn)

        # 默认经度
        self.longitude_spin = QDoubleSpinBox()
        self.longitude_spin.setRange(-180, 180)
        self.longitude_spin.setDecimals(6)
        self.longitude_spin.setFixedHeight(35)
        form.addRow('默认经度:', self.longitude_spin)

        # 默认纬度
        self.latitude_spin = QDoubleSpinBox()
        self.latitude_spin.setRange(-90, 90)
        self.latitude_spin.setDecimals(6)
        self.latitude_spin.setFixedHeight(35)
        form.addRow('默认纬度:', self.latitude_spin)

        # 默认缩放级别
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(1, 20)
        self.zoom_spin.setFixedHeight(35)
        form.addRow('默认缩放:', self.zoom_spin)

        # 双击缩放级别
        self.dblclick_zoom_spin = QSpinBox()
        self.dblclick_zoom_spin.setRange(1, 22)
        self.dblclick_zoom_spin.setFixedHeight(35)
        form.addRow('双击缩放:', self.dblclick_zoom_spin)

        layout.addLayout(form)
        layout.addStretch()

        # 说明
        note_label = QLabel('注意: 天地图 API Key 需要自行申请，请访问天地图官网获取。')
        note_label.setWordWrap(True)
        note_label.setStyleSheet('color: #7f8c8d; font-size: 11px;')
        layout.addWidget(note_label)

        return widget



    # ==================== 样本类别 ====================

    def create_sample_types_tab(self) -> QWidget:
        """创建样本类别设置选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)

        label = QLabel('管理类别列表，用于样本标注时的类型下拉选择、推理导入的类型映射、报表分析和风险大屏的筛选条件。顺序决定 YOLO class_id 索引，长按拖拽可调整顺序。')
        label.setWordWrap(True)
        label.setStyleSheet('color: #7f8c8d; font-size: 11px;')
        layout.addWidget(label)

        self.types_list = QListWidget()
        self.types_list.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.types_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.types_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.types_list.setDragEnabled(True)
        self.types_list.setAcceptDrops(True)
        self.types_list.setDropIndicatorShown(True)
        self.types_list.setStyleSheet('''
            QListWidget {
                background-color: white;
                border: 2px solid #e0e0e0;
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 6px;
                border-bottom: 1px solid #ecf0f1;
            }
            QListWidget::item:selected {
                background-color: #1abc9c;
                color: white;
            }
        ''')
        layout.addWidget(self.types_list)

        # 按钮行
        btn_layout = QHBoxLayout()
        add_btn = QPushButton('+ 添加')
        add_btn.setFont(QFont('Microsoft YaHei', 9))
        add_btn.setFixedSize(90, 32)
        add_btn.clicked.connect(self.add_sample_type)
        btn_layout.addWidget(add_btn)

        remove_btn = QPushButton('- 删除')
        remove_btn.setFont(QFont('Microsoft YaHei', 9))
        remove_btn.setFixedSize(90, 32)
        remove_btn.setStyleSheet('background-color: #e74c3c; color: white;')
        remove_btn.clicked.connect(self.remove_sample_type)
        btn_layout.addWidget(remove_btn)

        btn_layout.addStretch()

        reset_default_btn = QPushButton('恢复默认')
        reset_default_btn.setFont(QFont('Microsoft YaHei', 9))
        reset_default_btn.setFixedSize(90, 32)
        reset_default_btn.clicked.connect(self.reset_sample_types)
        btn_layout.addWidget(reset_default_btn)

        layout.addLayout(btn_layout)
        return widget

    def add_sample_type(self):
        """添加样本类别"""
        item = QListWidgetItem('新类别')
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        item.setSelected(True)
        self.types_list.addItem(item)
        self.types_list.scrollToItem(item)
        self.types_list.editItem(item)

    def remove_sample_type(self):
        """删除选中的样本类别"""
        for item in self.types_list.selectedItems():
            self.types_list.takeItem(self.types_list.row(item))

    def reset_sample_types(self):
        """恢复默认样本类别"""
        self.types_list.clear()
        for t in CategoryManager.DEFAULT_TYPES:
            item = QListWidgetItem(t)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            self.types_list.addItem(item)

    # ==================== 操作说明 ====================

    def create_manual_tab(self) -> QWidget:
        """创建操作说明选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setStyleSheet('''
            QTextBrowser {
                background-color: #fafafa;
                border: none;
                padding: 10px;
            }
        ''')
        browser.setHtml(self._build_manual_html())
        layout.addWidget(browser)
        return widget

    def _build_manual_html(self) -> str:
        """构建操作说明 HTML"""
        return '''
        <div style="font-family: 'Microsoft YaHei', sans-serif; color: #2c3e50; line-height: 1.8; max-width: 680px; margin: 0 auto;">

        <div style="background-color: #16a085; color: white; padding: 24px; border-radius: 10px; text-align: center; margin-bottom: 24px;">
            <h1 style="margin: 0; font-size: 22px;">📋 操作说明</h1>
            <p style="margin: 8px 0 0 0; font-size: 13px; opacity: 0.9;">探地雷达 B-scan 图像智能分析系统 — 用户指南</p>
        </div>

        <div style="background: #fff; border: 1px solid #e8e8e8; border-radius: 8px; padding: 16px; margin-bottom: 20px;">
            <h3 style="margin: 0 0 8px 0; color: #1abc9c; font-size: 14px;">📑 目录</h3>
            <ul style="margin: 0; padding-left: 20px; font-size: 13px;">
                <li><a href="#s1" style="color: #1abc9c; text-decoration: none;">一、风险大屏模块</a></li>
                <li><a href="#s2" style="color: #1abc9c; text-decoration: none;">二、样本标注模块</a></li>
                <li><a href="#s3" style="color: #1abc9c; text-decoration: none;">三、模型训练模块</a></li>
                <li><a href="#s4" style="color: #1abc9c; text-decoration: none;">四、风险预测模块</a></li>
                <li><a href="#s5" style="color: #1abc9c; text-decoration: none;">五、报表分析模块</a></li>
            </ul>
        </div>

<hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">

        <!-- ============ 一、风险大屏模块 ============ -->
        <h2 id="s1" style="color: #1abc9c; font-size: 18px; margin: 24px 0 12px 0;">一、风险大屏模块</h2>

        <div style="background: #e8f8f5; border-left: 4px solid #1abc9c; padding: 12px 16px; border-radius: 4px; margin-bottom: 16px;">
            <b style="font-size: 14px;">功能概述</b><br>
            <span style="font-size: 13px;">以天地图为底图，在地图上可视化展示所有风险点位，支持按条件筛选、切换底图、点击查看详情等。</span>
        </div>

        <div style="font-size: 13px;">
            <p><b>▸ 操作步骤：</b></p>
            <ol>
                <li>在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px; font-weight: bold;">风险大屏</span> 页面，地图自动加载所有风险点位（彩色水滴标记）。</li>
                <li>不同类型项目使用 <b>不同颜色</b> 标记，便于区分。</li>
                <li>使用筛选栏按 <b>项目</b>、<b>类型</b>、<b>日期范围</b> 过滤显示的点位。</li>
                <li>点击标记点弹出详情卡片，显示类型、项目、置信度、时间、坐标和检测图片。</li>
                <li>双击标记点 <b>放大</b> 到该点位。</li>
                <li>右上角 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">🏠 回中</span> 按钮重置视图到默认中心位置。</li>
                <li>右下角可切换 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">矢量</span> / <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">卫星</span> 底图。</li>
            </ol>

            <div style="background: #fef9e7; border: 1px solid #f9e79f; padding: 10px 14px; border-radius: 4px; margin: 12px 0;">
                <span style="font-weight: bold; color: #d4ac0d;">⚠ 注意事项</span>
                <ul style="margin: 4px 0 0 0; padding-left: 20px;">
                    <li>地图需要有效的 <b>天地图 API Key</b>，在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">系统设置 → 地图设置</span> 中配置并测试。</li>
                    <li>矢量底图若缺少道路名称等标注，请检查 API Key 是否支持矢量标注服务。</li>
                    <li>首次加载时若网络较慢，请耐心等待地图瓦片加载完成。</li>
                </ul>
            </div>
        </div>

        <hr style="border: none; border-top: 2px solid #1abc9c; margin: 20px 0;">

        <!-- ============ 二、样本标注模块 ============ -->
        <h2 id="s2" style="color: #1abc9c; font-size: 18px; margin: 24px 0 12px 0;">二、样本标注模块</h2>

        <div style="background: #e8f8f5; border-left: 4px solid #1abc9c; padding: 12px 16px; border-radius: 4px; margin-bottom: 16px;">
            <b style="font-size: 14px;">功能概述</b><br>
            <span style="font-size: 13px;">用于在 GPR 雷达图像上绘制矩形标注框并指定类别，生成 YOLO 格式的训练数据。标注结果保存在 <code style="background: #ecf0f1; padding: 1px 6px; border-radius: 3px;">samples/labels/train/</code> 目录下。</span>
        </div>

        <div style="font-size: 13px;">
            <p><b>▸ 操作步骤：</b></p>
            <ol>
                <li>在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px; font-weight: bold;">样本数据</span> 页面中，图片列表选择一个图片，双击或点击 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">打开标注</span> 进入标注编辑器。</li>
                <li>按住鼠标左键拖拽绘制矩形框，松开后自动弹出类别选择对话框。</li>
                <li>选择目标类别（类别列表在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">系统设置 → 样本类别</span> 中管理）。</li>
                <li>标注框可拖拽移动、拖动边角调整大小、右键删除。</li>
                <li>点击 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">保存</span> 按钮，标注结果自动写入对应 <code>.txt</code> 文件。</li>
            </ol>

            <div style="background: #fef9e7; border: 1px solid #f9e79f; padding: 10px 14px; border-radius: 4px; margin: 12px 0;">
                <span style="font-weight: bold; color: #d4ac0d;">⚠ 注意事项</span>
                <ul style="margin: 4px 0 0 0; padding-left: 20px;">
                    <li><b>类别顺序</b> 决定 YOLO class_id 索引（0, 1, 2...），<span style="color: #e74c3c; font-weight: bold;">修改类别顺序后已训练的模型需要重新训练</span>。</li>
                    <li>标注文件格式：<code style="background: #ecf0f1; padding: 1px 6px; border-radius: 3px;">class_id x_center y_center width height</code>（归一化坐标）。</li>
                    <li>支持 <b>鼠标滚轮</b> 缩放图片、<b>按住 Ctrl+滚轮</b> 调整图片亮度对比度。</li>
                </ul>
            </div>
        </div>

        <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">

        <!-- ============ 三、模型训练模块 ============ -->
        <h2 id="s3" style="color: #1abc9c; font-size: 18px; margin: 24px 0 12px 0;">三、模型训练模块</h2>

        <div style="background: #e8f8f5; border-left: 4px solid #1abc9c; padding: 12px 16px; border-radius: 4px; margin-bottom: 16px;">
            <b style="font-size: 14px;">功能概述</b><br>
            <span style="font-size: 13px;">使用已标注的样本数据训练 YOLOv11 目标检测模型，训练完成后自动导出 ONNX 格式用于推理预测。</span>
        </div>

        <div style="font-size: 13px;">
            <p><b>▸ 操作步骤：</b></p>
            <ol>
                <li>在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px; font-weight: bold;">模型训练</span> 页面配置数据集路径（指向包含 <code>images/</code> 和 <code>labels/</code> 子目录的文件夹，需含 <code>train/</code> 和 <code>val/</code> 拆分）。</li>
                <li>选择预训练模型（<code>.pt</code> 文件），系统自动从 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">models/</span> 目录加载。</li>
                <li>调整训练参数：轮次、批大小、图片尺寸、学习率、优化器等。鼠标悬停参数名称可查看说明。</li>
                <li>勾选 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">Mosaic</span> 可增强模型泛化能力。<span style="color: #7f8c8d;">HSV 增强对雷达灰度图作用有限，建议保持关闭。</span></li>
                <li>点击 <span style="background: #2ecc71; color: white; padding: 1px 10px; border-radius: 3px; font-weight: bold;">开始训练</span>，训练过程实时显示日志和进度。</li>
                <li>训练完成后模型自动保存，并导出 <code>.onnx</code> 文件用于后续推理。</li>
            </ol>

            <div style="background: #fef9e7; border: 1px solid #f9e79f; padding: 10px 14px; border-radius: 4px; margin: 12px 0;">
                <span style="font-weight: bold; color: #d4ac0d;">⚠ 注意事项</span>
                <ul style="margin: 4px 0 0 0; padding-left: 20px;">
                    <li>训练前确保 <span style="font-weight: bold;">样本类别顺序</span> 与标注时一致。</li>
                    <li>推理尺寸（imgsz）建议与训练尺寸一致，以获得最佳检测效果。</li>
                    <li>数据增强参数可在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">config.ini</span> 中配置默认值。</li>
                </ul>
            </div>
        </div>

        <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">

        <!-- ============ 四、风险预测模块 ============ -->
        <h2 id="s4" style="color: #1abc9c; font-size: 18px; margin: 24px 0 12px 0;">四、风险预测模块</h2>

        <div style="background: #e8f8f5; border-left: 4px solid #1abc9c; padding: 12px 16px; border-radius: 4px; margin-bottom: 16px;">
            <b style="font-size: 14px;">功能概述</b><br>
            <span style="font-size: 13px;">加载训练好的 ONNX 模型，对 GPR 雷达图像进行批量推理预测，识别道路塌陷风险目标，结果自动导入报表。</span>
        </div>

        <div style="font-size: 13px;">
            <p><b>▸ 操作步骤：</b></p>
            <ol>
                <li>在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px; font-weight: bold;">风险预测</span> 页面选择要使用的 ONNX 模型。</li>
                <li>调整置信度阈值和 IoU 阈值（<span style="color: #2980b9;">推荐默认值 0.6 / 0.45</span>）。</li>
                <li>选择 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">单张图片</span> 或 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">图片文件夹</span> 进行预测。</li>
                <li>点击 <span style="background: #2ecc71; color: white; padding: 1px 10px; border-radius: 3px; font-weight: bold;">开始识别</span>，系统对每张图片进行推理并在结果区域展示。</li>
                <li>推理结果自动保存到 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">results/</span> 目录，同时导入报表数据库。</li>
                <li>可在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">报表分析</span> 页面查看、编辑、导出所有检测记录。</li>
            </ol>

            <div style="background: #fef9e7; border: 1px solid #f9e79f; padding: 10px 14px; border-radius: 4px; margin: 12px 0;">
                <span style="font-weight: bold; color: #d4ac0d;">⚠ 注意事项</span>
                <ul style="margin: 4px 0 0 0; padding-left: 20px;">
                    <li>ONNX 模型放置在 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">models/</span> 目录下，系统自动识别加载。</li>
                    <li>推理尺寸（imgsz）切换模型时自动从数据库匹配该模型上次使用的尺寸。</li>
                    <li>检测到的目标类型通过 <code>class_id</code> 映射为类别名称，映射顺序与 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">样本类别</span> 列表一致。</li>
                </ul>
            </div>
        </div>

        <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">

        <!-- ============ 五、报表分析模块 ============ -->
        <h2 id="s5" style="color: #1abc9c; font-size: 18px; margin: 24px 0 12px 0;">五、报表分析模块</h2>

        <div style="background: #e8f8f5; border-left: 4px solid #1abc9c; padding: 12px 16px; border-radius: 4px; margin-bottom: 16px;">
            <b style="font-size: 14px;">功能概述</b><br>
            <span style="font-size: 13px;">集中管理所有检测记录，支持导入标注文件、编辑记录、按条件筛选、导出报表、查看检测图片等。</span>
        </div>

        <div style="font-size: 13px;">
            <p><b>▸ 核心功能：</b></p>

            <p style="margin: 8px 0 4px 0;"><b>📥 导入</b></p>
            <ul>
                <li>点击 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">导入</span> 按钮，选择需要导入的标注图片和对应的 <code>.txt</code> 标注文件。</li>
                <li>导入时提示输入 <b>项目名称</b>，该目录下所有记录使用此项目名。</li>
                <li>系统自动解析 YOLO 标注文件中的检测框，逐条写入数据库。</li>
            </ul>

            <p style="margin: 8px 0 4px 0;"><b>🔍 筛选</b></p>
            <ul>
                <li>按 <b>项目</b>、<b>类型</b>、<b>日期范围</b> 组合筛选，快速定位目标记录。</li>
                <li>项目下拉框从数据库已有项目中读取；类型下拉框合并 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">已入库类型</span> 和 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">所有已定义类别</span>。</li>
            </ul>

            <p style="margin: 8px 0 4px 0;"><b>✏️ 编辑</b></p>
            <ul>
                <li>表格中大部分列支持 <b>双击直接编辑</b>，修改后自动保存到数据库。</li>
                <li>右键点击记录可 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">编辑</span> 或 <span style="background: #e74c3c; color: white; padding: 1px 8px; border-radius: 3px;">删除</span>。</li>
            </ul>

            <p style="margin: 8px 0 4px 0;"><b>📤 导出</b></p>
            <ul>
                <li>点击 <span style="background: #d5f5e3; padding: 1px 8px; border-radius: 3px;">导出 CSV</span> 按钮，将当前筛选结果导出为 <code>.csv</code> 文件。</li>
                <li>导出时可选择保存位置和文件名。</li>
            </ul>

            <p style="margin: 8px 0 4px 0;"><b>🖼 图片查看</b></p>
            <ul>
                <li>表格中显示检测图片缩略图，点击可放大查看原图（支持拖拽和滚轮缩放）。</li>
            </ul>
        </div>

        <hr style="border: none; border-top: 2px solid #1abc9c; margin: 24px 0;">

        <div style="text-align: center; color: #95a5a6; font-size: 12px; padding: 16px 0;">
            探地雷达 B-scan 图像智能分析系统 v2.0.1<br>
            如有疑问请联系技术支持
        </div>

        </div>
        '''

    # ==================== 关于 ====================

    def create_about_tab(self) -> QWidget:
        """创建关于选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(20)
        layout.setContentsMargins(30, 30, 30, 30)

        layout.addStretch()

        # 应用信息
        title_label = QLabel('探地雷达 B-scan 图像智能分析系统')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        version_label = QLabel('版本: 2.0.1')
        version_label.setFont(QFont('Microsoft YaHei', 12))
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_label.setStyleSheet('color: #7f8c8d;')
        layout.addWidget(version_label)

        # 程序描述
        desc_label = QLabel(
            '本系统基于深度学习和 GPR 探地雷达技术，'
            '实现对道路地下空洞、脱空、管线等塌陷风险的智能识别与可视化。'
            '支持样本标注、模型训练、批量推理预测、空间大屏展示及报表分析，'
            '为道路病害检测提供全流程信息化解决方案。'
        )
        desc_label.setFont(QFont('Microsoft YaHei', 10))
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet('color: #555;')
        layout.addWidget(desc_label)

        layout.addStretch()

        # 技术栈
        tech_info = QLabel(
            '<div style="text-align: center;">'
            '<b style="font-size: 13px; color: #2c3e50;">技术栈</b><br><br>'
            '<span style="color: #34495e;">'
            'Python 3.10+ · PySide6 · YOLOv11<br>'
            'ONNX Runtime · OpenCV · SQLite<br>'
            'Leaflet · 天地图 API'
            '</span></div>'
        )
        tech_info.setFont(QFont('Microsoft YaHei', 10))
        tech_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tech_info.setStyleSheet('color: #34495e;')
        layout.addWidget(tech_info)

        # 作者与版权
        author_label = QLabel(
            '<div style="text-align: center; color: #7f8c8d; font-size: 11px; line-height: 1.8;">'
            '作者：RS迷途小书童<br>'
            '邮箱：<a href="mailto:rscherishran@gmail.com" style="color: #1abc9c; text-decoration: none;">rscherishran@gmail.com</a><br><br>'
            '&copy; 2026 RS迷途小书童. All Rights Reserved.'
            '</div>'
        )
        author_label.setFont(QFont('Microsoft YaHei', 10))
        author_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author_label.setOpenExternalLinks(True)
        layout.addWidget(author_label)

        layout.addStretch()

        # 检查更新按钮
        update_btn = QPushButton('检查更新')
        update_btn.setFont(QFont('Microsoft YaHei', 9))
        update_btn.setFixedSize(120, 35)
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        update_btn.clicked.connect(self.check_updates)
        layout.addWidget(update_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        return widget

    # ==================== 加载 & 保存 ====================

    def apply_theme(self):
        """应用主题"""
        self.setStyleSheet('''
            QDialog {
                background-color: #f5f5f5;
            }
            QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {
                background-color: white;
                border: 2px solid #e0e0e0;
                border-radius: 6px;
                padding: 6px;
            }
            QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {
                border: 2px solid #1abc9c;
            }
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

    def load_settings(self):
        """加载设置"""
        # 地图设置
        self.tianditu_key_input.setText(self.config.tianditu_key)
        self.longitude_spin.setValue(self.config.get_float('Map', 'default_longitude'))
        self.latitude_spin.setValue(self.config.get_float('Map', 'default_latitude'))
        self.zoom_spin.setValue(self.config.get_int('Map', 'default_zoom', 12))
        self.dblclick_zoom_spin.setValue(self.config.get_int('Map', 'dblclick_zoom', 20))

        # 样本类别（从 CategoryManager 读取）
        self.types_list.clear()
        for t in self.cat_manager.get_all():
            item = QListWidgetItem(t)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            self.types_list.addItem(item)

    def save_settings(self):
        """保存设置"""
        # 检查地图参数是否变更
        self._map_changed = (
            self.config.tianditu_key != self.tianditu_key_input.text() or
            self.config.get_float('Map', 'default_longitude') != self.longitude_spin.value() or
            self.config.get_float('Map', 'default_latitude') != self.latitude_spin.value() or
            self.config.get_int('Map', 'default_zoom') != self.zoom_spin.value() or
            self.config.get_int('Map', 'dblclick_zoom') != self.dblclick_zoom_spin.value()
        )
        # 地图设置
        self.config.tianditu_key = self.tianditu_key_input.text()
        self.config.set('Map', 'default_longitude', str(self.longitude_spin.value()))
        self.config.set('Map', 'default_latitude', str(self.latitude_spin.value()))
        self.config.set('Map', 'default_zoom', str(self.zoom_spin.value()))
        self.config.set('Map', 'dblclick_zoom', str(self.dblclick_zoom_spin.value()))

        # 样本类别（保存到 CategoryManager）
        types = []
        for i in range(self.types_list.count()):
            t = self.types_list.item(i).text().strip()
            if t:
                types.append(t)
        if types:
            self.cat_manager.replace_all(types)

        show_success_message(self, '成功', '设置已保存！')
        self.accept()

    # ==================== 工具方法 ====================

    def test_map_connection(self):
        """测试地图连接"""
        key = self.tianditu_key_input.text().strip()

        if not key or key == 'your_tianditu_key_here':
            QMessageBox.warning(self, '提示', '请先输入有效的天地图 API Key')
            return

        test_url = f'http://api.tianditu.gov.cn/api?v=4.0&tk={key}'
        try:
            request = urllib.request.Request(test_url, method='GET')
            request.add_header('User-Agent', 'Mozilla/5.0')
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status == 200:
                    content = response.read().decode('utf-8')
                    if 'T.Map' in content or 'TMAP' in content or 'tianditu' in content.lower():
                        QMessageBox.information(self, '测试成功', '天地图 API Key 有效，连接正常！')
                    else:
                        QMessageBox.warning(self, '测试失败', 'API Key 可能无效，返回内容异常。')
                else:
                    QMessageBox.warning(self, '测试失败', f'服务器返回状态码: {response.status}')
        except urllib.error.HTTPError as e:
            if e.code == 401 or e.code == 403:
                QMessageBox.warning(self, '测试失败', 'API Key 无效或已过期，请检查后重试。')
            else:
                QMessageBox.warning(self, '测试失败', f'连接失败: HTTP {e.code}')
        except urllib.error.URLError:
            QMessageBox.warning(self, '测试失败', '网络连接失败，请检查网络设置。')
        except Exception as e:
            logger.exception('[设置] 地图连接测试异常')
            QMessageBox.warning(self, '测试失败', f'测试出错: {str(e)}')

    def check_updates(self):
        """检查更新"""
        QMessageBox.information(self, '检查更新', '当前已是最新版本 (v2.0.1)')


