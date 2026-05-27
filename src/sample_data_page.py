# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：sample_data_page.py
@IDE ：PyCharm
@Purpose ：样本数据页面
@Blog ：https://rsran.blog.csdn.net/
"""
# 样本数据模块
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from typing import List
from PySide6.QtCore import Qt, Signal, QSize, QRectF, QRect, QPoint, QEvent
from PySide6.QtGui import QPixmap, QFont, QFontMetrics, QPainter, QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QPushButton, QLabel, QScrollArea, QFileDialog,
                               QButtonGroup, QMessageBox, QRadioButton, QFrame,
                               QTableWidget, QTableWidgetItem, QHeaderView,
                               QRubberBand, QApplication)
from .utils import (get_image_files, get_application_path, show_success_message,
                    save_column_widths, load_column_widths)
from .logger import log_operation
import shutil


class SizeTableItem(QTableWidgetItem):
    """文件大小排序项：按字节数排序而非格式化字符串"""
    def __init__(self, text: str, bytes_val: int):
        super().__init__(text)
        self.bytes_val = bytes_val

    def __lt__(self, other):
        if isinstance(other, SizeTableItem):
            return self.bytes_val < other.bytes_val
        return super().__lt__(other)


class ImageThumbnail(QFrame):
    """图片缩略图控件（自定义绘制）"""

    clicked = Signal(str)  # 单击选中信号
    double_clicked = Signal(str)  # 双击打开信号

    def __init__(self, image_path: str, thumb_size: int = 100, scaled_pixmap=None, parent=None):
        super().__init__(parent)
        self.image_path = image_path
        self.thumb_size = thumb_size
        self.is_selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

        # 使用外部传入的已缩放图片（缓存），避免重复加载
        self._scaled = scaled_pixmap

        # 文字
        fm = QFontMetrics(QFont('Microsoft YaHei', 10))
        name_height = fm.height()
        self.name_height = name_height
        self._elided_name = fm.elidedText(Path(image_path).name, Qt.TextElideMode.ElideRight, thumb_size)
        self.setToolTip(Path(image_path).name)

        # 可变高度：上方留白 60% + 图片 + 4px 间距 + 文字 + 底部 5px
        sh = self._scaled.height() if self._scaled else thumb_size + 2
        top_ws = (thumb_size - sh) * 3 // 5
        self._img_y = 1 + top_ws
        self._text_y = self._img_y + sh + 4
        widget_h = self._text_y + name_height + 5

        self.setFixedSize(thumb_size + 4, widget_h)
        self.update_style()

    def update_style(self):
        """更新样式"""
        if self.is_selected:
            self.setStyleSheet('''
                QFrame { background-color: rgba(26, 188, 156, 0.08);
                         border: 2px solid #1abc9c; border-radius: 4px; }
            ''')
        else:
            self.setStyleSheet('''
                QFrame { background-color: transparent;
                         border: 2px solid transparent; border-radius: 4px; }
                QFrame:hover { background-color: rgba(26, 188, 156, 0.05);
                               border: 2px solid #1abc9c; }
            ''')

    def paintEvent(self, event):
        """自绘：图片在上方，文字在底部"""
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._scaled:
            x = (self.width() - self._scaled.width()) // 2
            painter.drawPixmap(x, self._img_y, self._scaled)

        text_rect = QRectF(1, self._text_y, self.width() - 2, self.name_height)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, self._elided_name)

    def set_selected(self, selected: bool):
        """设置选中状态"""
        self.is_selected = selected
        self.update_style()
        self.update()

    def mousePressEvent(self, event):
        """单击选中"""
        self.clicked.emit(self.image_path)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        """双击打开编辑器"""
        self.double_clicked.emit(self.image_path)
        super().mouseDoubleClickEvent(event)


class SampleDataPage(QWidget):
    """样本数据页面"""

    # 双击图片信号
    image_double_clicked = Signal(str)

    SORTABLE_COLUMNS = {0, 1, 2}  # 可排序的列：文件名, 文件大小, 修改时间

    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples_dir = get_application_path() / 'samples' / 'images'
        self.labels_dir = get_application_path() / 'samples' / 'labels'
        self.current_images: List[str] = []
        self.thumbnails: List[ImageThumbnail] = []
        self.view_mode = 'grid'  # grid, list, large
        self._sort_column = -1
        self._sort_order = Qt.SortOrder.AscendingOrder
        self._pixmap_cache: dict = {}  # (path, size) -> QPixmap，缓存缩放图片
        self._selected_images: set = set()  # 多选：选中的图片路径集合
        self.init_ui()
        # 橡皮筋框选（在 init_ui 之后，scroll_area 已创建）
        self._rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self.scroll_area)
        self._rubber_band_origin = QPoint()
        self._is_rubber_banding = False
        self.scroll_area.viewport().installEventFilter(self)
        # Del / Backspace 快捷键删除
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, self.delete_selected_image)
        QShortcut(QKeySequence(Qt.Key.Key_Backspace), self, self.delete_selected_image)
        self.load_images()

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
        title_label = QLabel('样本数据')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setStyleSheet('color: #2c3e50;')
        toolbar_layout.addWidget(title_label)

        toolbar_layout.addStretch()

        # 视图模式切换
        view_label = QLabel('视图:')
        view_label.setFont(QFont('Microsoft YaHei', 9))
        toolbar_layout.addWidget(view_label)

        self.view_buttons = QButtonGroup()
        self.view_buttons.buttonClicked.connect(self.change_view_mode)

        grid_btn = QRadioButton('缩略图')
        grid_btn.setChecked(True)
        self.view_buttons.addButton(grid_btn, 0)
        toolbar_layout.addWidget(grid_btn)

        large_btn = QRadioButton('大图')
        self.view_buttons.addButton(large_btn, 1)
        toolbar_layout.addWidget(large_btn)

        list_btn = QRadioButton('列表')
        self.view_buttons.addButton(list_btn, 2)
        toolbar_layout.addWidget(list_btn)

        # 刷新按钮
        refresh_btn = QPushButton('🔄 刷新')
        refresh_btn.setFont(QFont('Microsoft YaHei', 9))
        refresh_btn.setFixedSize(80, 32)
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setToolTip('重新扫描样本目录并刷新图片列表')
        refresh_btn.clicked.connect(self.load_images)
        toolbar_layout.addWidget(refresh_btn)

        # 导入图片按钮
        import_btn = QPushButton('📁 导入图片')
        import_btn.setFont(QFont('Microsoft YaHei', 9))
        import_btn.setFixedSize(100, 32)
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.setToolTip('从文件夹导入新的样本图片')
        import_btn.clicked.connect(self.import_images)
        toolbar_layout.addWidget(import_btn)

        # 删除图片按钮
        delete_btn = QPushButton('🗑️ 删除图片')
        delete_btn.setFont(QFont('Microsoft YaHei', 9))
        delete_btn.setFixedSize(100, 32)
        delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_btn.setStyleSheet('''
            QPushButton {
                background-color: #e74c3c; color: white;
            }
        ''')
        delete_btn.setToolTip('删除选中的图片及对应的标注文件')
        delete_btn.clicked.connect(self.delete_selected_image)
        toolbar_layout.addWidget(delete_btn)

        layout.addWidget(toolbar)

        # 图片显示区
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet('background-color: #f8f9fa; border: none;')

        self.content_widget = QWidget()
        self.grid_layout = QGridLayout(self.content_widget)
        self.grid_layout.setSpacing(0)
        self.grid_layout.setContentsMargins(2, 1, 2, 1)

        self.scroll_area.setWidget(self.content_widget)
        layout.addWidget(self.scroll_area)

        # 列表视图（默认隐藏）
        self.table_widget = QTableWidget()
        self.table_widget.setColumnCount(5)
        self.table_widget.setHorizontalHeaderLabels(['文件名 ↕', '文件大小 ↕', '修改时间 ↕', '标注数量', '路径'])
        # 所有列宽可调，无固定拉伸列
        header = self.table_widget.horizontalHeader()
        header.setStretchLastSection(False)
        for i in range(5):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
        self.table_widget.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_widget.setAlternatingRowColors(True)
        self.table_widget.setSortingEnabled(False)  # 手动控制排序
        self.table_widget.horizontalHeader().sectionClicked.connect(self.on_sample_header_clicked)
        self.table_widget.setStyleSheet('''
            QTableWidget {
                background-color: white;
                border: none;
                gridline-color: #ecf0f1;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QTableWidget::item:selected {
                background-color: #1abc9c;
                color: white;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                padding: 10px;
                border: none;
                border-bottom: 2px solid #ecf0f1;
                font-weight: bold;
            }
        ''')
        # 连接列宽变化信号
        header.sectionResized.connect(self.save_column_widths)
        self.table_widget.cellDoubleClicked.connect(self.on_table_double_clicked)
        self.table_widget.verticalHeader().setMinimumWidth(35)
        self.table_widget.verticalHeader().setDefaultSectionSize(36)
        self.table_widget.setVisible(False)
        layout.addWidget(self.table_widget)

        # 底部状态栏
        self.status_label = QLabel('就绪')
        self.status_label.setFont(QFont('Microsoft YaHei', 9))
        self.status_label.setStyleSheet('color: #7f8c8d; padding: 10px;')
        layout.addWidget(self.status_label)

        # 应用样式
        self.apply_styles()

    def apply_styles(self):
        """应用样式"""
        self.setStyleSheet('''
            QRadioButton {
                font-size: 9px;
                margin-left: 10px;
            }
        ''')

    def load_images(self):
        """加载图片（每次重新扫描目录，确保列表最新）"""
        self.current_images = []
        train_dir = self.samples_dir / 'train'
        val_dir = self.samples_dir / 'val'
        if train_dir.exists():
            self.current_images.extend(get_image_files(train_dir))
        if val_dir.exists():
            self.current_images.extend(get_image_files(val_dir))
        self._pixmap_cache.clear()  # 目录重新扫描时清理缓存
        self._selected_images.clear()  # 重新扫描后清空选中状态
        self.update_status(f'找到 {len(self.current_images)} 张图片')
        self.display_images()
        log_operation('样本数据', '刷新', f'共 {len(self.current_images)} 张图片')

    def _get_scaled(self, image_path: str, thumb_size: int):
        """从缓存获取缩放后的 pixmap，缓存未命中则加载并缩放"""
        key = (image_path, thumb_size)
        if key not in self._pixmap_cache:
            pixmap = QPixmap(image_path)
            if not pixmap.isNull():
                self._pixmap_cache[key] = pixmap.scaled(
                    thumb_size, thumb_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
        return self._pixmap_cache.get(key)

    def display_images(self):
        """显示图片缩略图"""
        # 清除现有缩略图
        for thumb in self.thumbnails:
            thumb.deleteLater()
        self.thumbnails.clear()

        # 清空布局
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()


        QCoreApplication.processEvents()  # 释放旧图片显存再加载新图

        if not self.current_images:
            self.update_status('暂无图片，请导入图片')
            return

        # 根据视图模式显示图片
        if self.view_mode == 'list':
            # 显示列表视图
            self.display_list_view()
            self.load_column_widths()  # 加载保存的列宽配置
        else:
            # 显示网格视图
            is_large = (self.view_mode == 'large')
            columns = 4 if is_large else 8
            thumb_size = 200 if is_large else 100

            row, col = 0, 0
            for img_path in self.current_images:
                scaled = self._get_scaled(str(img_path), thumb_size)
                thumb = ImageThumbnail(str(img_path), thumb_size=thumb_size, scaled_pixmap=scaled)
                thumb.clicked.connect(self.on_image_clicked)
                thumb.double_clicked.connect(self.image_double_clicked.emit)
                self.grid_layout.addWidget(thumb, row, col, Qt.AlignmentFlag.AlignBottom)
                self.thumbnails.append(thumb)

                col += 1
                if col >= columns:
                    col = 0
                    row += 1

            # 末尾添加弹性行，吸收多余空间，防止图片行被拉大
            self.grid_layout.setRowStretch(row + 1, 1)

    def display_list_view(self):
        """显示列表视图（内容居中）"""
        self.table_widget.setSortingEnabled(False)
        self.table_widget.setRowCount(len(self.current_images))

        for row, img_path in enumerate(self.current_images):
            path = Path(img_path)

            # 文件名
            name_item = QTableWidgetItem(path.name)
            name_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_widget.setItem(row, 0, name_item)

            # 文件大小（按字节数排序）
            size = path.stat().st_size if path.exists() else 0
            size_str = self.format_file_size(size)
            size_item = SizeTableItem(size_str, size)
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_widget.setItem(row, 1, size_item)

            # 修改时间
            if path.exists():
                mtime = path.stat().st_mtime
                mtime_str = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')
            else:
                mtime_str = '-'
            time_item = QTableWidgetItem(mtime_str)
            time_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_widget.setItem(row, 2, time_item)

            # 标注数量
            label_path = self.labels_dir / f"{path.stem}.txt"
            if label_path.exists():
                with open(label_path, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                    ann_count = len([l for l in lines if l.strip()])
            else:
                ann_count = 0
            count_item = QTableWidgetItem(str(ann_count))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_widget.setItem(row, 3, count_item)

            # 路径
            path_item = QTableWidgetItem(str(path))
            path_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_widget.setItem(row, 4, path_item)

        # 不打开 setSortingEnabled，手动排序由 on_sample_header_clicked 控制

    def format_file_size(self, size: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def on_table_double_clicked(self, row: int, column: int):
        """表格双击事件（从路径列取实际路径，避免排序后索引错乱）"""
        item = self.table_widget.item(row, 4)
        if item and item.text():
            self.image_double_clicked.emit(item.text())

    def on_image_clicked(self, image_path: str):
        """图片点击事件：Ctrl+点击切换多选，普通点击单选"""
        ctrl_held = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)

        if ctrl_held:
            if image_path in self._selected_images:
                self._selected_images.discard(image_path)
            else:
                self._selected_images.add(image_path)
        else:
            self._selected_images.clear()
            self._selected_images.add(image_path)

        self._update_selection_ui()

    def _update_selection_ui(self):
        """同步缩略图选中状态"""
        for thumb in self.thumbnails:
            thumb.set_selected(thumb.image_path in self._selected_images)

    def eventFilter(self, obj, event):
        """橡皮筋框选：在 scroll_area 空白处拖拽多选"""
        if obj is self.scroll_area.viewport() and self.view_mode != 'list' and self.thumbnails:
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    # 检查点击位置是否在缩略图上
                    content = self.scroll_area.widget()
                    content_pos = content.mapFrom(self.scroll_area.viewport(), event.position().toPoint())
                    if content.childAt(content_pos) is None:
                        # 点在空白区域：清空选中，开始框选
                        self._selected_images.clear()
                        self._update_selection_ui()
                        self._rubber_band_origin = event.position().toPoint()
                        self._is_rubber_banding = True
                        self._rubber_band.setGeometry(QRect(self._rubber_band_origin, QSize()))
                        self._rubber_band.show()
                        return True

            elif event.type() == QEvent.Type.MouseMove:
                if self._is_rubber_banding:
                    rect = QRect(self._rubber_band_origin, event.position().toPoint()).normalized()
                    self._rubber_band.setGeometry(rect)
                    return True

            elif event.type() == QEvent.Type.MouseButtonRelease:
                if self._is_rubber_banding:
                    self._is_rubber_banding = False
                    self._rubber_band.hide()
                    sel_rect = QRect(self._rubber_band_origin, event.position().toPoint()).normalized()
                    viewport = self.scroll_area.viewport()
                    for thumb in self.thumbnails:
                        thumb_pos = thumb.mapTo(viewport, QPoint(0, 0))
                        thumb_rect = QRect(thumb_pos, thumb.size())
                        if sel_rect.intersects(thumb_rect):
                            self._selected_images.add(thumb.image_path)
                    self._update_selection_ui()
                    return True

        return super().eventFilter(obj, event)

    def delete_selected_image(self):
        """删除选中的图片及对应的标注文件（支持批量）"""
        if self.view_mode == 'list':
            rows = self.table_widget.selectionModel().selectedRows()
            if not rows:
                QMessageBox.warning(self, '提示', '请先在列表中选择要删除的图片')
                return
            img_paths = [self.table_widget.item(row.row(), 4).text() for row in rows]
        else:
            if not self._selected_images:
                QMessageBox.warning(self, '提示', '请先选中要删除的图片')
                return
            img_paths = list(self._selected_images)

        if len(img_paths) == 1:
            msg = f'确定要删除图片"{Path(img_paths[0]).name}"及其标注文件吗？\n此操作不可撤销！'
        else:
            msg = f'确定要删除 {len(img_paths)} 张图片及其标注文件吗？\n此操作不可撤销！'

        reply = QMessageBox.question(
            self, '确认删除', msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        failed = 0
        for img_path in img_paths:
            try:
                Path(img_path).unlink()
            except OSError:
                failed += 1
                continue

            label_path = self.labels_dir / f"{Path(img_path).stem}.txt"
            if label_path.exists():
                try:
                    label_path.unlink()
                except OSError:
                    pass

        self._selected_images.clear()
        self.load_images()

        if failed:
            QMessageBox.warning(self, '删除失败', f'有 {failed} 张图片删除失败')
        log_operation('样本数据', '批量删除', f'目标 {len(img_paths)} 张，失败 {failed} 张')

    def on_sample_header_clicked(self, logical_index: int):
        """表头点击排序（仅允许 SORTABLE_COLUMNS 内的列）"""
        if logical_index not in self.SORTABLE_COLUMNS:
            return
        order = Qt.SortOrder.DescendingOrder if (
            self._sort_column == logical_index and self._sort_order == Qt.SortOrder.AscendingOrder
        ) else Qt.SortOrder.AscendingOrder
        self._sort_column = logical_index
        self._sort_order = order
        self.table_widget.sortByColumn(logical_index, order)

    def change_view_mode(self, button):
        """切换视图模式"""
        modes = {0: 'grid', 1: 'large', 2: 'list'}
        self.view_mode = modes.get(self.view_buttons.id(button), 'grid')
        self._selected_images.clear()  # 切换视图清空选中
        log_operation('样本数据', '切换视图', self.view_mode)

        # 切换显示
        if self.view_mode == 'list':
            self.scroll_area.setVisible(False)
            self.table_widget.setVisible(True)
            self.display_list_view()
            self.load_column_widths()  # 加载保存的列宽
        else:
            self.table_widget.setVisible(False)
            self.scroll_area.setVisible(True)
            self.display_images()

    def save_column_widths(self):
        """保存列宽配置"""
        if self.view_mode != 'list':
            return
        save_column_widths('SampleData', self.table_widget.horizontalHeader())

    def load_column_widths(self):
        """加载列宽配置"""
        load_column_widths('SampleData', self.table_widget.horizontalHeader())

    def import_images(self):
        """导入图片"""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            '选择图片',
            str(self.samples_dir),
            '图片文件 (*.jpg *.jpeg *.png *.bmp)'
        )

        if files:
            # 复制图片到 samples/images/train
            imported_count = 0
            for src_path in files:
                src = Path(src_path)
                dst = self.samples_dir / 'train' / src.name
                # 避免覆盖
                if dst.exists():
                    base_name = src.stem
                    ext = src.suffix
                    counter = 1
                    while dst.exists():
                        dst = self.samples_dir / f"{base_name}_{counter}{ext}"
                        counter += 1
                shutil.copy2(src_path, dst)
                imported_count += 1

            self.load_images()
            show_success_message(self, '导入成功', f'成功导入 {imported_count} 张图片')
            log_operation('样本数据', '导入图片', f'导入 {imported_count} 张')

    def update_status(self, message: str):
        """更新状态栏"""
        self.status_label.setText(message)

    def get_current_images(self) -> List[str]:
        """获取当前图片列表"""
        return self.current_images


