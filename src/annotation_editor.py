# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：annotation_editor.py
@IDE ：PyCharm
@Purpose ：标注编辑器
@Blog ：https://rsran.blog.csdn.net/
"""
# 标注编辑界面
from pathlib import Path
from typing import List, Optional
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout,
                               QGraphicsView, QGraphicsScene, QGraphicsRectItem,
                               QPushButton, QLabel, QComboBox, QScrollArea,
                               QMessageBox, QGraphicsPixmapItem, QFrame)
from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QTimer
from PySide6.QtGui import QPixmap, QPen, QColor, QFont, QPainter, QTransform
from .annotation_utils import Annotation, AnnotationManager
from .utils import get_application_path, show_success_message
from .logger import logger


class AnnotationItem(QGraphicsRectItem):
    """标注框图形项"""

    def __init__(self, x: float, y: float, w: float, h: float,
                 annotation: Annotation, index: int = 0, class_name: str = '',
                 parent=None):
        super().__init__(x, y, w, h, parent)
        self.annotation = annotation
        self.index = index
        self.class_name = class_name
        self.is_selected = False
        self.setFlags(
            QGraphicsRectItem.ItemIsSelectable |
            QGraphicsRectItem.ItemIsMovable |
            QGraphicsRectItem.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.update_style()

    def update_style(self):
        """更新样式"""
        if self.is_selected:
            pen = QPen(QColor('#1abc9c'), 3)
        else:
            pen = QPen(QColor('#e74c3c'), 2)
        self.setPen(pen)

        # 设置半透明填充
        color = QColor(0x1a, 0xbc, 0x9c) if self.is_selected else QColor(0xe7, 0x4c, 0x3c)
        color.setAlpha(30)
        self.setBrush(color)

    def set_selected(self, selected: bool):
        """设置选中状态"""
        self.is_selected = selected
        self.update_style()

    def boundingRect(self):
        """扩展 boundingRect 为上方标签预留空间，防止被裁剪"""
        r = super().boundingRect()
        return QRectF(r.x(), r.y() - 28, r.width(), r.height() + 28)

    def paint(self, painter, option, widget):
        """绘制标注框"""
        super().paint(painter, option, widget)

        rect = self.rect()

        # 绘制标签（编号 + 类别名称）
        label = f"#{self.index + 1}: {self.class_name}"
        painter.setFont(QFont('Microsoft YaHei', 10))
        label_size = painter.boundingRect(QRectF(0, 0, 200, 22), label)
        text_x = int(rect.x())
        text_y = int(rect.y() - label_size.height() - 2)
        # 如果标签会跑到视图外，就画在框内顶部
        if text_y < 0:
            text_y = int(rect.y() + 2)
        label_rect = QRectF(text_x, text_y,
                          max(label_size.width(), 4) + 6, label_size.height() + 4)
        painter.setBrush(QColor('#1abc9c'))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(label_rect, 3, 3)
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, label)

        # 如果选中，绘制删除按钮（×）
        if self.is_selected:
            delete_size = 15
            x = rect.right() - delete_size
            y = rect.top()

            painter.setPen(QPen(QColor('#c0392b'), 2))
            painter.setBrush(QColor('#e74c3c'))
            painter.drawEllipse(QPointF(x + delete_size/2, y + delete_size/2),
                            delete_size/2, delete_size/2)

            # 绘制 ×
            painter.setPen(QPen(Qt.GlobalColor.white, 2))
            painter.drawLine(int(x + 3), int(y + 3),
                          int(x + delete_size - 3), int(y + delete_size - 3))
            painter.drawLine(int(x + delete_size - 3), int(y + 3),
                          int(x + 3), int(y + delete_size - 3))


class ImageGraphicsView(QGraphicsView):
    """图片显示视图"""

    annotation_added = Signal(float, float, float, float)  # 新增标注框信号
    delete_requested = Signal()  # 删除标注框请求信号

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.drawing = False
        self.start_point = QPointF()
        self.current_rect = None
        self.temp_item = None
        self.scale_factor = 1.0
        self._first_show = True

        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def set_pixmap(self, pixmap: QPixmap):
        """设置图片"""
        self.scene.clear()
        self.pixmap_item = QGraphicsPixmapItem(pixmap)
        self.scene.addItem(self.pixmap_item)
        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())
        self.fitInView()

    def fitInView(self):
        """适应视图"""
        super().fitInView(self.scene.sceneRect(),
                          Qt.AspectRatioMode.KeepAspectRatio)

    def showEvent(self, event):
        """首次显示时自适应视图，之后不再重置缩放"""
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            if hasattr(self, 'pixmap_item') and self.pixmap_item:
                self.fitInView()

    def resizeEvent(self, event):
        """窗口大小变化时保持当前缩放（不再强制适应视图）"""
        super().resizeEvent(event)

    def wheelEvent(self, event):
        """鼠标滚轮缩放（不调用 super，避免与默认滚动冲突）"""
        factor = 1.15 if event.angleDelta().y() > 0 else 0.85
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.scale(factor, factor)
        # 限制最小缩放，防止缩太小
        total = self.transform().m11()
        if total < 0.05:
            self.scale(0.05 / total, 0.05 / total)

    def mousePressEvent(self, event):
        """鼠标按下事件"""
        if event.button() == Qt.MouseButton.LeftButton:
            # 检查是否点击了删除按钮
            scene_pos = self.mapToScene(event.pos())
            item = self.scene.itemAt(scene_pos, QTransform())

            if isinstance(item, AnnotationItem):
                # 检查是否点击了删除区域
                rect = item.rect()
                delete_size = 15
                x = rect.right() - delete_size
                y = rect.top()

                delete_rect = QRectF(x, y, delete_size, delete_size)
                if delete_rect.contains(scene_pos):
                    self.delete_requested.emit()
                    return

            # 如果点击的是空白区域，开始画框
            if not item or not isinstance(item, AnnotationItem):
                self.drawing = True
                self.start_point = scene_pos

                self.temp_item = QGraphicsRectItem(
                    scene_pos.x(), scene_pos.y(), 0, 0
                )
                self.temp_item.setPen(QPen(QColor('#1abc9c'), 2, Qt.PenStyle.DashLine))
                self.scene.addItem(self.temp_item)

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """鼠标移动事件"""
        if self.drawing and self.temp_item:
            scene_pos = self.mapToScene(event.pos())
            width = scene_pos.x() - self.start_point.x()
            height = scene_pos.y() - self.start_point.y()

            self.temp_item.setRect(
                min(self.start_point.x(), scene_pos.x()),
                min(self.start_point.y(), scene_pos.y()),
                abs(width), abs(height)
            )

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """鼠标释放事件"""
        if event.button() == Qt.MouseButton.LeftButton and self.drawing:
            self.drawing = False

            if self.temp_item:
                rect = self.temp_item.rect()
                self.scene.removeItem(self.temp_item)
                self.temp_item = None

                # 如果框太小，忽略
                if rect.width() > 5 and rect.height() > 5:
                    self.annotation_added.emit(
                        rect.x(), rect.y(), rect.width(), rect.height()
                    )

        super().mouseReleaseEvent(event)

    def get_scene_rect(self):
        """获取场景矩形（图片尺寸）"""
        return self.scene.sceneRect()

    def clear_annotations(self):
        """清除所有标注项"""
        items = self.scene.items()
        for item in items:
            if isinstance(item, AnnotationItem):
                self.scene.removeItem(item)

    def add_annotation_item(self, item: AnnotationItem):
        """添加标注项"""
        self.scene.addItem(item)


class AnnotationItemRow(QFrame):
    """标注列表行"""

    edited = Signal(int, int)  # 标注索引, 类别 ID
    delete_clicked = Signal(int)  # 标注索引

    def __init__(self, index: int, class_name: str, class_names: List[str],
                 parent=None):
        super().__init__(parent)
        self.index = index
        self.class_names = class_names
        self.is_highlighted = False
        self.init_ui(class_name)

    def init_ui(self, class_name: str):
        """初始化界面"""
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_style()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)

        # 序号
        index_label = QLabel(f'#{self.index + 1}')
        index_label.setFont(QFont('Microsoft YaHei', 9, QFont.Bold))
        index_label.setFixedWidth(40)
        layout.addWidget(index_label)

        # 类别下拉框
        self.class_combo = QComboBox()
        self.class_combo.addItems(self.class_names)
        self.class_combo.setCurrentText(class_name)
        self.class_combo.currentTextChanged.connect(self.on_class_changed)
        layout.addWidget(self.class_combo)

        # 删除按钮
        delete_btn = QPushButton('×')
        delete_btn.setFixedSize(30, 30)
        delete_btn.setFont(QFont('Microsoft YaHei', 14))
        delete_btn.setStyleSheet('''
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                border-radius: 15px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        ''')
        delete_btn.clicked.connect(self.on_delete)
        layout.addWidget(delete_btn)

    def update_style(self):
        """更新样式"""
        if self.is_highlighted:
            self.setStyleSheet('''
                QFrame {
                    background-color: #1abc9c;
                    border-radius: 6px;
                    margin: 2px;
                }
            ''')
        else:
            self.setStyleSheet('''
                QFrame {
                    background-color: white;
                    border: 1px solid #ecf0f1;
                    border-radius: 6px;
                    margin: 2px;
                }
                QFrame:hover {
                    border: 1px solid #1abc9c;
                }
            ''')

    def set_highlighted(self, highlighted: bool):
        """设置高亮状态"""
        self.is_highlighted = highlighted
        self.update_style()

    def on_class_changed(self, class_name: str):
        """类别改变事件"""
        class_id = self.class_names.index(class_name)
        self.edited.emit(self.index, class_id)

    def on_delete(self):
        """删除事件"""
        self.delete_clicked.emit(self.index)


class AnnotationEditor(QWidget):
    """标注编辑器"""

    close_requested = Signal()
    next_image = Signal()
    previous_image = Signal()
    image_deleted = Signal()  # 删除图片后通知主窗口刷新

    def __init__(self, image_path: str, all_images: List[str], parent=None,
                 window_state: dict = None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Window)
        self.setWindowTitle('标注编辑')
        self._window_state = window_state
        self.image_path = Path(image_path)
        self.all_images = [Path(img) for img in all_images]
        # 使用更可靠的方式查找图片索引
        self.current_image_index = self._find_image_index(self.image_path)

        self.labels_dir = get_application_path() / 'samples' / 'labels'
        self.ann_manager = AnnotationManager(
            self.labels_dir,
            classes_path=str(get_application_path() / 'samples' / 'labels' / 'train' / 'classes.txt')
        )

        self.annotations: List[Annotation] = []
        self.annotation_items: List[AnnotationItem] = []
        self.current_class_id = 0

        self.init_ui()
        # 预先计算并设置窗口几何尺寸，避免显示后再resize导致视觉闪烁
        self._preset_geometry()
        QTimer.singleShot(0, self._delayed_load)

    def _preset_geometry(self):
        """在窗口显示前预设几何尺寸，避免显示后resize导致的视觉抖动"""
        if self._window_state:
            return  # 有保存的状态时由 _position_window 处理
        parent = self.parent()
        if parent:
            parent_geo = parent.geometry()
            w = int(parent_geo.width() * 0.8)
            h = int(parent_geo.height() * 0.8)
            self.setGeometry(
                parent_geo.x() + (parent_geo.width() - w) // 2,
                parent_geo.y() + (parent_geo.height() - h) // 2,
                w, h
            )

    def _delayed_load(self):
        """窗口显示后再加载图片，避免启动卡顿"""
        self.load_image_and_annotations()

    def _find_image_index(self, image_path: Path) -> int:
        """查找图片在列表中的索引"""
        # 首先尝试精确匹配
        for i, img in enumerate(self.all_images):
            if str(img) == str(image_path):
                return i

        # 如果精确匹配失败，尝试匹配文件名
        for i, img in enumerate(self.all_images):
            if img.name == image_path.name:
                return i

        # 如果都失败，返回 0
        return 0

    def _position_window(self):
        """将窗口居中于父窗口，并设为父窗口的 80%"""
        if self._window_state:
            if self._window_state.get('fullscreen'):
                self.showFullScreen()
                return
            elif self._window_state.get('maximized'):
                self.showMaximized()
                return
            geo = self._window_state.get('geometry')
            if geo:
                self.setGeometry(geo)
                self.image_view.fitInView()
                return
        parent = self.parent()
        if parent:
            parent_geo = parent.geometry()
            w = int(parent_geo.width() * 0.8)
            h = int(parent_geo.height() * 0.8)
            self.resize(w, h)
            x = parent_geo.x() + (parent_geo.width() - w) // 2
            y = parent_geo.y() + (parent_geo.height() - h) // 2
            self.move(x, y)
        self.image_view.fitInView()

    def init_ui(self):
        """初始化界面"""

        # 主布局
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 左侧图片显示区
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        # 顶部工具栏
        toolbar = QFrame()
        toolbar.setFixedHeight(45)
        toolbar.setStyleSheet('background-color: white; border-bottom: 1px solid #ecf0f1;')
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(15, 8, 15, 8)

        # 文件名
        self.filename_label = QLabel(self.image_path.name)
        self.filename_label.setFont(QFont('Microsoft YaHei', 11, QFont.Bold))
        toolbar_layout.addWidget(self.filename_label)

        toolbar_layout.addStretch()

        # 上一张/下一张按钮
        prev_btn = QPushButton('← 上一张')
        prev_btn.setFont(QFont('Microsoft YaHei', 9))
        prev_btn.setFixedSize(80, 30)
        prev_btn.clicked.connect(self.previous_image.emit)
        toolbar_layout.addWidget(prev_btn)

        next_btn = QPushButton('下一张 →')
        next_btn.setFont(QFont('Microsoft YaHei', 9))
        next_btn.setFixedSize(80, 30)
        next_btn.clicked.connect(self.next_image.emit)
        toolbar_layout.addWidget(next_btn)

        # 新增按钮
        add_btn = QPushButton('+ 新增标注')
        add_btn.setFont(QFont('Microsoft YaHei', 9))
        add_btn.setFixedSize(100, 30)
        add_btn.setStyleSheet('background-color: #2ecc71; color: white; border: none; border-radius: 6px;')
        add_btn.clicked.connect(self.start_drawing)
        toolbar_layout.addWidget(add_btn)

        # 删除当前图片按钮
        delete_btn = QPushButton('🗑️ 删除')
        delete_btn.setFont(QFont('Microsoft YaHei', 9))
        delete_btn.setFixedSize(80, 30)
        delete_btn.setStyleSheet('background-color: #e74c3c; color: white; border: none; border-radius: 6px;')
        delete_btn.setToolTip('删除当前图片及对应的标注文件，自动显示下一张')
        delete_btn.clicked.connect(self.delete_current_image)
        toolbar_layout.addWidget(delete_btn)

        left_layout.addWidget(toolbar)

        # 图片视图
        self.image_view = ImageGraphicsView()
        self.image_view.annotation_added.connect(self.on_annotation_added)
        self.image_view.delete_requested.connect(self.on_delete_request)
        left_layout.addWidget(self.image_view)

        # 右侧标注列表
        right_widget = QWidget()
        right_widget.setFixedWidth(300)
        right_widget.setStyleSheet('background-color: white; border-left: 1px solid #ecf0f1;')
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # 列表标题
        list_header = QLabel('标注列表')
        list_header.setFont(QFont('Microsoft YaHei', 11, QFont.Bold))
        list_header.setFixedHeight(45)
        list_header.setStyleSheet('background-color: #f8f9fa; padding: 12px; border-bottom: 1px solid #ecf0f1;')
        list_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(list_header)

        # 标注列表滚动区
        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setStyleSheet('border: none;')

        self.list_widget = QWidget()
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setSpacing(5)
        self.list_layout.setContentsMargins(10, 10, 10, 10)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.list_scroll.setWidget(self.list_widget)
        right_layout.addWidget(self.list_scroll)

        # 底部保存按钮
        save_btn = QPushButton('保存标注')
        save_btn.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        save_btn.setFixedHeight(45)
        save_btn.setStyleSheet('background-color: #1abc9c; color: white; border: none; border-radius: 0;')
        save_btn.clicked.connect(self.save_annotations)
        right_layout.addWidget(save_btn)

        layout.addWidget(left_widget)
        layout.addWidget(right_widget)

    def load_image_and_annotations(self):
        """加载图片和标注"""
        # 加载图片
        pixmap = QPixmap(str(self.image_path))
        if not pixmap.isNull():
            self.image_view.set_pixmap(pixmap)
        else:
            print(f"警告: 无法加载图片 {self.image_path}")
            # 显示占位标签
            placeholder = QLabel(f"无法加载图片:\n{self.image_path.name}")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet('color: #e74c3c; font-size: 14px;')

        # 加载标注
        self.annotations = self.ann_manager.load_annotations(str(self.image_path))
        self.update_annotation_list()
        self.render_annotations()

    def load_new_image(self, image_path: Path):
        """加载新图片（保留窗口位置，不重建窗口）"""
        self.image_path = Path(image_path)
        self.current_image_index = self._find_image_index(self.image_path)
        self.filename_label.setText(self.image_path.name)
        self.load_image_and_annotations()

    def render_annotations(self):
        """渲染标注框到图片上"""
        self.image_view.clear_annotations()
        self.annotation_items.clear()

        scene_rect = self.image_view.get_scene_rect()
        img_width = int(scene_rect.width())
        img_height = int(scene_rect.height())

        for i, ann in enumerate(self.annotations):
            x, y, w, h = ann.to_xywh(img_width, img_height)
            class_name = self.ann_manager.get_class_name(ann.class_id)
            item = AnnotationItem(x, y, w, h, ann, index=i, class_name=class_name)
            item.set_selected(False)
            self.image_view.add_annotation_item(item)
            self.annotation_items.append(item)

    def update_annotation_list(self):
        """更新标注列表"""
        # 清除现有行
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # 添加新行
        for i, ann in enumerate(self.annotations):
            class_name = self.ann_manager.get_class_name(ann.class_id)
            row = AnnotationItemRow(i, class_name, self.ann_manager.classes)
            row.edited.connect(self.on_annotation_edited)
            row.delete_clicked.connect(self.on_annotation_deleted)
            self.list_layout.addWidget(row)

    def on_annotation_added(self, x: float, y: float, w: float, h: float):
        """新增标注框 - 弹出类别选择并自动保存"""
        # 弹出类别选择对话框
        dialog = QDialog(self)
        dialog.setWindowTitle('选择类别')
        dlg_layout = QVBoxLayout(dialog)
        dlg_layout.addWidget(QLabel('请选择标注类别:'))
        combo = QComboBox()
        combo.addItems(self.ann_manager.classes)
        dlg_layout.addWidget(combo)
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton('确定')
        ok_btn.clicked.connect(dialog.accept)
        cancel_btn = QPushButton('取消')
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        dlg_layout.addLayout(btn_layout)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        class_name = combo.currentText()
        class_id = self.ann_manager.get_class_id(class_name)
        if class_id < 0:
            return

        scene_rect = self.image_view.get_scene_rect()
        img_width = int(scene_rect.width())
        img_height = int(scene_rect.height())

        ann = Annotation(0, 0, 0, 0, 0)
        ann.from_xywh(int(x), int(y), int(w), int(h), img_width, img_height)
        ann.class_id = class_id

        self.annotations.append(ann)
        self.render_annotations()
        self.update_annotation_list()
        self._auto_save()

    def on_annotation_edited(self, index: int, class_id: int):
        """标注类别被编辑 - 自动保存"""
        if 0 <= index < len(self.annotations):
            self.annotations[index].class_id = class_id
            self.render_annotations()
            self._auto_save()

    def on_annotation_deleted(self, index: int):
        """删除标注 - 自动保存"""
        if 0 <= index < len(self.annotations):
            del self.annotations[index]
            self.render_annotations()
            self.update_annotation_list()
            self._auto_save()

    def on_delete_request(self):
        """删除按钮被点击"""
        # 找到选中的标注项
        for i, item in enumerate(self.annotation_items):
            if item.is_selected:
                self.on_annotation_deleted(i)
                break

    def start_drawing(self):
        """开始绘制模式"""
        QMessageBox.information(self, '提示', '在图片上按住左键拖动来绘制标注框')

    def save_annotations(self):
        """保存标注"""
        try:
            self.ann_manager.save_annotations(str(self.image_path), self.annotations)
            self._sync_categories_to_file()
            show_success_message(self, '成功', '标注已保存！')
        except Exception as e:
            logger.exception('[标注编辑器] 保存标注失败')
            QMessageBox.warning(self, '错误', f'保存失败: {str(e)}')

    def delete_current_image(self):
        """删除当前图片及标注文件，自动显示下一张"""
        reply = QMessageBox.question(
            self, '确认删除',
            f'确定要删除图片"{self.image_path.name}"及其标注文件吗？\n此操作不可撤销！',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # 删除图片文件
        try:
            self.image_path.unlink()
        except OSError as e:
            QMessageBox.warning(self, '删除失败', f'图片删除失败：{e}')
            return

        # 删除对应的标注文件
        label_path = self.ann_manager._get_label_path(str(self.image_path))
        if label_path.exists():
            try:
                label_path.unlink()
            except OSError:
                pass

        # 从列表中移除当前图片
        if 0 <= self.current_image_index < len(self.all_images):
            del self.all_images[self.current_image_index]

        # 通知主窗口刷新样本数据
        self.image_deleted.emit()

        # 显示下一张或关闭
        if self.current_image_index < len(self.all_images):
            self.load_new_image(self.all_images[self.current_image_index])
        elif self.all_images:
            self.current_image_index = len(self.all_images) - 1
            self.load_new_image(self.all_images[self.current_image_index])
        else:
            QMessageBox.information(self, '提示', '所有图片已删除完毕')
            self.close_requested.emit()

    def _auto_save(self):
        """自动保存（静默，不出成功提示，出错时弹警告）"""
        try:
            self.ann_manager.save_annotations(str(self.image_path), self.annotations)
            self._sync_categories_to_file()
        except Exception as e:
            logger.exception('[标注编辑器] 自动保存失败')
            QMessageBox.warning(self, '错误', f'自动保存失败: {str(e)}')

    def _sync_categories_to_file(self):
        """将 CategoryManager 中的类别同步到 classes.txt"""
        if not hasattr(self, '_cat_manager') or self._cat_manager is None:
            from .category_manager import CategoryManager
            self._cat_manager = CategoryManager()
        cm = self._cat_manager
        categories = cm.get_all()
        classes_path = self.labels_dir / 'train' / 'classes.txt'
        with open(classes_path, 'w', encoding='utf-8') as f:
            for cat in categories:
                f.write(cat + '\n')
        # 重新加载类别
        self.ann_manager.classes = categories

    def keyPressEvent(self, event):
        """键盘事件"""
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_A):
            self.previous_image.emit()
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_D):
            self.next_image.emit()
        else:
            super().keyPressEvent(event)


