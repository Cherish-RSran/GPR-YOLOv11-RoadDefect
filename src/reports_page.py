# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：reports_page.py
@IDE ：PyCharm
@Purpose ：报表分析页面
@Blog ：https://rsran.blog.csdn.net/
"""
# 报表分析模块
import csv
from datetime import datetime
from pathlib import Path
from typing import List
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
                               QPushButton, QLabel,
                               QTableWidget, QTableWidgetItem, QHeaderView,
                               QFileDialog, QMessageBox, QInputDialog,
                               QFrame, QAbstractItemView,
                               QDialog, QFormLayout, QLineEdit, QTextEdit)
from PySide6.QtCore import Qt, QDate, Signal, QTimer
from PySide6.QtGui import QPixmap, QFont
from .database import DatabaseManager
from .utils import (get_application_path, open_file_explorer, show_success_message,
                    ClickableLabel, save_column_widths, load_column_widths,
                    get_merged_types, import_results_from_folder, FilterBar)
from .config import config
from .logger import log_operation, logger
from .inference_page import ImageViewerDialog


class ReportsPage(QWidget):
    """报表分析页面"""
    dataChanged = Signal()
    jumpToRisk = Signal(float, float)
    SORTABLE_COLUMNS = {0, 1, 4, 6}  # 可排序的列：项目, 类型, 检测时间, 备注

    def __init__(self, parent=None):
        super().__init__(parent)
        self.reports_dir = get_application_path() / 'reports'
        self.db_manager = DatabaseManager(str(get_application_path() / config.database_path))
        self._sort_column = -1
        self._sort_order = Qt.SortOrder.AscendingOrder

        self.init_ui()
        # 延迟加载数据，避免阻塞界面切换
        QTimer.singleShot(0, self.load_data)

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
        title_label = QLabel('报表分析')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setStyleSheet('color: #2c3e50;')
        toolbar_layout.addWidget(title_label)

        toolbar_layout.addStretch()

        # 导入按钮
        import_btn = QPushButton('📁 导入识别结果')
        import_btn.setFont(QFont('Microsoft YaHei', 9))
        import_btn.setFixedSize(120, 32)
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.setToolTip('将识别结果文件夹中的检测数据导入到报表数据库')
        import_btn.clicked.connect(self.import_results)
        toolbar_layout.addWidget(import_btn)

        # 刷新按钮
        refresh_btn = QPushButton('🔄 刷新')
        refresh_btn.setFont(QFont('Microsoft YaHei', 9))
        refresh_btn.setFixedSize(80, 32)
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setToolTip('重新加载报表数据并刷新表格显示')
        refresh_btn.clicked.connect(self.load_data)
        toolbar_layout.addWidget(refresh_btn)

        # 导出报表按钮
        export_csv_btn = QPushButton('📤 导出报表')
        export_csv_btn.setFont(QFont('Microsoft YaHei', 9))
        export_csv_btn.setFixedSize(100, 32)
        export_csv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_csv_btn.setToolTip('将当前报表数据导出为 CSV 文件')
        export_csv_btn.clicked.connect(self.export_to_csv)
        toolbar_layout.addWidget(export_csv_btn)

        layout.addWidget(toolbar)

        # 主内容区
        content = QWidget()
        content.setStyleSheet('background-color: #f8f9fa;')
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(15)

        # 筛选区
        self.filter_bar = FilterBar()
        self.filter_bar.filterApplied.connect(self._on_filter_applied)
        content_layout.addWidget(self.filter_bar)

        # 数据表格
        self.table = QTableWidget()
        self.table.setColumnCount(11)
        self.table.setHorizontalHeaderLabels([
            '项目 ↕', '类型 ↕', '经度', '纬度',
            '检测时间 ↕', '置信度', '备注 ↕', '操作', '缩略图',
            '图片名', '图片路径'
        ])

        # 所有列宽可调（用户可拖动调整，不再固定拉伸列）
        header = self.table.horizontalHeader()
        for i in range(11):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)

        self.table.setColumnWidth(7, 165)  # 操作列
        self.table.setColumnWidth(8, 80)   # 缩略图列
        self.table.setColumnWidth(9, 140)  # 图片名列
        self.table.setColumnWidth(10, 220) # 图片路径列

        # 设置行高（原来的70%）
        self.table.verticalHeader().setDefaultSectionSize(42)

        # 选择模式
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.table.setSortingEnabled(False)  # 手动控制排序
        self.table.horizontalHeader().sectionClicked.connect(self.on_reports_header_clicked)

        # 样式
        self.table.setStyleSheet('''
            QTableWidget {
                background-color: white;
                border: 1px solid #ecf0f1;
                border-radius: 8px;
                gridline-color: #ecf0f1;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                padding: 10px;
                border: none;
                border-bottom: 2px solid #1abc9c;
                font-weight: bold;
                color: #2c3e50;
            }
            QHeaderView::down-arrow {
                width: 8px; height: 8px;
                subcontrol-position: center right;
                padding-right: 4px;
            }
            QHeaderView::up-arrow {
                width: 8px; height: 8px;
                subcontrol-position: center right;
                padding-right: 4px;
            }
            QTableWidget::item:selected {
                background-color: #1abc9c;
                color: white;
            }
        ''')

        content_layout.addWidget(self.table)

        # 连接信号
        self._loading_data = False
        header.sectionResized.connect(self.save_column_widths)
        self.table.cellChanged.connect(self.on_cell_changed)

        # 底部操作栏
        action_layout = QHBoxLayout()

        self.edit_btn = QPushButton('✏️ 编辑选中')
        self.edit_btn.setFont(QFont('Microsoft YaHei', 10))
        self.edit_btn.setFixedSize(120, 40)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.edit_selected)
        action_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton('🗑️ 删除选中')
        self.delete_btn.setFont(QFont('Microsoft YaHei', 10))
        self.delete_btn.setFixedSize(120, 40)
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.setStyleSheet('background-color: #e74c3c; color: white; border: none; border-radius: 6px;')
        self.delete_btn.clicked.connect(self.delete_selected)
        action_layout.addWidget(self.delete_btn)

        action_layout.addStretch()

        # 统计信息
        self.stats_label = QLabel('共 0 条记录')
        self.stats_label.setFont(QFont('Microsoft YaHei', 9))
        self.stats_label.setStyleSheet('color: #7f8c8d;')
        action_layout.addWidget(self.stats_label)

        content_layout.addLayout(action_layout)

        layout.addWidget(content)

    def load_data(self):
        """全部刷新：重置筛选条件、刷新下拉选项、重新查询、恢复列宽"""
        self.reset_filters()
        self.update_filter_options()
        self.load_column_widths()

    def update_filter_options(self):
        """更新筛选选项"""
        projects = self.db_manager.get_projects()
        self.filter_bar.update_projects(projects)
        types = get_merged_types(self.db_manager)
        self.filter_bar.update_types(types)

    def _on_filter_applied(self, project, risk_type, start_time, end_time):
        """FilterBar 筛选信号处理"""
        if project == '全部':
            project = None
        if risk_type == '全部':
            risk_type = None
        risks = self.db_manager.get_risks(
            project=project, risk_type=risk_type,
            start_time=start_time, end_time=end_time
        )
        self.update_table(risks)

    def apply_filters(self):
        """应用筛选条件（对外接口，读取 FilterBar 当前值）"""
        project = self.filter_bar.project_combo.currentText()
        if project == '全部':
            project = None
        risk_type = self.filter_bar.type_combo.currentText()
        if risk_type == '全部':
            risk_type = None
        start_time = self.filter_bar.get_start_date().toString('yyyy-MM-dd')
        end_time = self.filter_bar.get_end_date().toString('yyyy-MM-dd')
        risks = self.db_manager.get_risks(
            project=project, risk_type=risk_type,
            start_time=start_time, end_time=end_time
        )
        self.update_table(risks)

    def reset_filters(self):
        """重置筛选条件"""
        self.filter_bar.project_combo.setCurrentText('全部')
        self.filter_bar.type_combo.setCurrentText('全部')
        self.filter_bar.set_start_date(QDate.currentDate().addYears(-1))
        self.filter_bar.set_end_date(QDate.currentDate())
        self.apply_filters()

    def save_column_widths(self):
        """保存列宽配置（加载数据时禁止保存，避免覆盖用户配置）"""
        if self._loading_data:
            return
        save_column_widths('Reports', self.table.horizontalHeader())

    def load_column_widths(self):
        """加载列宽配置"""
        load_column_widths('Reports', self.table.horizontalHeader())

    def update_table(self, risks: List[dict]):
        """更新表格数据"""
        self._current_risks = risks
        self._loading_data = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)

        for i, risk in enumerate(risks):
            self.table.insertRow(i)

            # 项目
            item = QTableWidgetItem(risk['project'] or '')
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 0, item)

            # 类型
            item = QTableWidgetItem(risk['type'] or '')
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 1, item)

            # 经度
            lng = risk['longitude']
            lng_text = f'{lng:.6f}' if lng is not None else ''
            item = QTableWidgetItem(lng_text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 2, item)

            # 纬度
            lat = risk['latitude']
            lat_text = f'{lat:.6f}' if lat is not None else ''
            item = QTableWidgetItem(lat_text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 3, item)

            # 检测时间
            item = QTableWidgetItem(risk['detection_time'] or '')
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 4, item)

            # 置信度
            conf = risk['confidence']
            conf_text = f'{conf:.2f}' if conf is not None else ''
            item = QTableWidgetItem(conf_text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 5, item)

            # 备注
            item = QTableWidgetItem(risk['note'] or '')
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 6, item)

            # 操作按钮
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(5, 5, 5, 5)

            edit_btn = QPushButton('编辑')
            edit_btn.setFont(QFont('Microsoft YaHei', 8))
            edit_btn.setFixedSize(45, 25)
            edit_btn.clicked.connect(lambda checked, r=risk: self.edit_record(r))
            btn_layout.addWidget(edit_btn)

            locate_btn = QPushButton('定位')
            locate_btn.setFont(QFont('Microsoft YaHei', 8))
            locate_btn.setFixedSize(45, 25)
            locate_btn.setStyleSheet('background-color: #3498db; color: white; border: none; border-radius: 4px;')
            lat_val = risk.get('latitude')
            lng_val = risk.get('longitude')
            if lat_val is not None and lng_val is not None:
                locate_btn.clicked.connect(lambda checked, lat=lat_val, lng=lng_val: self.jumpToRisk.emit(lat, lng))
            else:
                locate_btn.setEnabled(False)
                locate_btn.setToolTip('该记录无有效坐标')
            btn_layout.addWidget(locate_btn)

            delete_btn = QPushButton('删除')
            delete_btn.setFont(QFont('Microsoft YaHei', 8))
            delete_btn.setFixedSize(45, 25)
            delete_btn.setStyleSheet('background-color: #e74c3c; color: white; border: none; border-radius: 4px;')
            delete_btn.clicked.connect(lambda checked, r=risk: self.delete_record(r))
            btn_layout.addWidget(delete_btn)

            self.table.setCellWidget(i, 7, btn_widget)

            # 缩略图（从数据库读取路径）
            item = QTableWidgetItem()
            item.setData(Qt.UserRole, risk['id'])
            img_path = risk.get('image_path') or ''
            img_path_obj = Path(img_path) if img_path else None
            if img_path_obj and img_path_obj.exists():
                pixmap = QPixmap(str(img_path_obj))
                thumb = pixmap.scaled(60, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                label = ClickableLabel(str(img_path_obj), thumb)
                label.clicked.connect(self.show_full_image)
                self.table.setCellWidget(i, 8, label)
            else:
                item.setText('无图片')
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, 8, item)

            # 图片名（列 9，可编辑）
            item = QTableWidgetItem(img_path_obj.name if img_path_obj else '')
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 9, item)

            # 图片路径（列 10，可编辑）
            item = QTableWidgetItem(img_path)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 10, item)

        # 操作和缩略图列不可编辑
        for row in range(self.table.rowCount()):
            for col in (7, 8):
                item = self.table.item(row, col)
                if item:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        self._loading_data = False

        # 更新统计
        self.stats_label.setText(f'共 {len(risks)} 条记录')

    def on_cell_changed(self, row: int, col: int):
        """表格单元格编辑后自动保存至数据库"""
        if self._loading_data:
            return
        id_item = self.table.item(row, 8)
        if not id_item:
            return
        risk_id = id_item.data(Qt.UserRole)
        column_map = {0: 'project', 1: 'type', 2: 'longitude', 3: 'latitude',
                      4: 'detection_time', 5: 'confidence', 6: 'note'}
        new_value = self.table.item(row, col).text() if self.table.item(row, col) else ''
        try:
            if col == 9:
                # 图片名 → 拼接完整路径
                full_path = str(self.reports_dir / new_value)
                self.db_manager.update_risk(risk_id, image_path=full_path)
            elif col == 10:
                self.db_manager.update_risk(risk_id, image_path=new_value)
            else:
                field = column_map.get(col)
                if not field:
                    return
                if field in ('longitude', 'latitude', 'confidence'):
                    self.db_manager.update_risk(risk_id, **{field: float(new_value)})
                else:
                    self.db_manager.update_risk(risk_id, **{field: new_value})
        except ValueError:
            pass
        # 刷新筛选条件，保持当前选中
        self.update_filter_options()
        self.dataChanged.emit()

    def on_reports_header_clicked(self, logical_index: int):
        """表头点击排序（仅允许 SORTABLE_COLUMNS 内的列）"""
        if logical_index not in self.SORTABLE_COLUMNS:
            return
        order = Qt.SortOrder.DescendingOrder if (
            self._sort_column == logical_index and self._sort_order == Qt.SortOrder.AscendingOrder
        ) else Qt.SortOrder.AscendingOrder
        self._sort_column = logical_index
        self._sort_order = order
        self.table.sortByColumn(logical_index, order)
        self.table.horizontalHeader().setSortIndicator(logical_index, order)

    def import_results(self):
        """导入识别结果"""
        folder_path = QFileDialog.getExistingDirectory(
            self, '选择识别结果文件夹', str(get_application_path() / 'results')
        )
        if not folder_path:
            return

        project_name, ok = QInputDialog.getText(
            self, '项目名称', '请输入项目名称：', text='未命名项目'
        )
        if not ok or not project_name.strip():
            return
        project_name = project_name.strip()

        imported_count = import_results_from_folder(
            folder_path, project_name, self.reports_dir, config.risk_types, self.db_manager
        )

        if imported_count > 0:
            show_success_message(self, '导入成功', f'成功导入 {imported_count} 条记录')
            self.load_data()
            self.dataChanged.emit()
        else:
            QMessageBox.warning(self, '导入失败', '未找到有效的识别结果')

    def edit_selected(self):
        """编辑选中的记录"""
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, '提示', '请先选择要编辑的记录')
            return

        if len(selected_rows) == 1:
            # 单条编辑
            self.edit_row(selected_rows[0].row())
        else:
            # 批量编辑
            self.edit_batch([r.row() for r in selected_rows])

    def edit_batch(self, rows: List[int]):
        """批量编辑记录"""
        # 以第一条记录的值作为默认值
        dialog = QDialog(self)
        dialog.setWindowTitle(f'批量编辑 ({len(rows)} 条记录)')
        dialog.setMinimumWidth(400)

        layout = QFormLayout(dialog)

        # 获取第一条记录的值作为默认值
        first_row = rows[0]
        project = self.table.item(first_row, 0).text() if self.table.item(first_row, 0) else ''
        risk_type = self.table.item(first_row, 1).text() if self.table.item(first_row, 1) else ''
        note = self.table.item(first_row, 6).text() if self.table.item(first_row, 6) else ''

        project_input = QLineEdit(project)

        layout.addRow('项目:', project_input)

        # 类别改为可编辑下拉框
        type_input = QComboBox()
        type_input.setEditable(True)
        all_types = get_merged_types(self.db_manager)
        type_input.addItems(all_types)
        if risk_type in all_types:
            type_input.setCurrentText(risk_type)
        else:
            type_input.setEditText(risk_type)

        layout.addRow('类型:', type_input)

        note_input = QTextEdit(note)
        note_input.setMaximumHeight(100)

        layout.addRow('备注:', note_input)

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton('保存')
        ok_btn.clicked.connect(dialog.accept)
        cancel_btn = QPushButton('取消')
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addRow(btn_layout)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_project = project_input.text()
            new_type = type_input.currentText()
            new_note = note_input.toPlainText()

            self._loading_data = True
            for row in rows:
                id_item = self.table.item(row, 8)
                if not id_item:
                    continue
                risk_id = id_item.data(Qt.UserRole)
                # 获取原始值（用于数据库更新比较）
                old_project = self.table.item(row, 0).text() if self.table.item(row, 0) else ''
                old_type = self.table.item(row, 1).text() if self.table.item(row, 1) else ''
                old_note = self.table.item(row, 6).text() if self.table.item(row, 6) else ''

                # 更新表格（居中显示）
                item0 = QTableWidgetItem(new_project)
                item0.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 0, item0)
                item1 = QTableWidgetItem(new_type)
                item1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 1, item1)
                item6 = QTableWidgetItem(new_note)
                item6.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 6, item6)

                # 更新数据库（仅当值有变化时）
                update_data = {}
                if new_project != old_project:
                    update_data['project'] = new_project
                if new_type != old_type:
                    update_data['type'] = new_type
                if new_note != old_note:
                    update_data['note'] = new_note

                if update_data:
                    self.db_manager.update_risk(risk_id, **update_data)

            self._loading_data = False
            show_success_message(self, '成功', f'已更新 {len(rows)} 条记录')
            self.update_filter_options()
            self.dataChanged.emit()

    def edit_row(self, row: int):
        """编辑指定行"""
        # 获取当前数据
        project = self.table.item(row, 0).text() if self.table.item(row, 0) else ''
        risk_type = self.table.item(row, 1).text() if self.table.item(row, 1) else ''
        lng_text = self.table.item(row, 2).text() if self.table.item(row, 2) else ''
        lat_text = self.table.item(row, 3).text() if self.table.item(row, 3) else ''
        note = self.table.item(row, 6).text() if self.table.item(row, 6) else ''

        # 获取记录ID
        id_item = self.table.item(row, 8)
        risk_id = id_item.data(Qt.UserRole) if id_item else None

        # 创建编辑对话框
        dialog = QDialog(self)
        dialog.setWindowTitle('编辑记录')
        dialog.setMinimumWidth(400)

        layout = QFormLayout(dialog)

        project_input = QLineEdit(project)
        layout.addRow('项目:', project_input)

        # 类别改为可编辑下拉框
        type_input = QComboBox()
        type_input.setEditable(True)
        all_types_edit = get_merged_types(self.db_manager)
        type_input.addItems(all_types_edit)
        if risk_type in all_types_edit:
            type_input.setCurrentText(risk_type)
        else:
            type_input.setEditText(risk_type)
        layout.addRow('类型:', type_input)

        lng_input = QLineEdit(lng_text)
        layout.addRow('经度:', lng_input)

        lat_input = QLineEdit(lat_text)
        layout.addRow('纬度:', lat_input)

        note_input = QTextEdit(note)
        note_input.setMaximumHeight(100)
        layout.addRow('备注:', note_input)

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton('保存')
        ok_btn.clicked.connect(dialog.accept)
        cancel_btn = QPushButton('取消')
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addRow(btn_layout)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._loading_data = True
            # 更新表格（居中显示）
            item0 = QTableWidgetItem(project_input.text())
            item0.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 0, item0)
            item1 = QTableWidgetItem(type_input.currentText())
            item1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 1, item1)
            item2 = QTableWidgetItem(lng_input.text())
            item2.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, item2)
            item3 = QTableWidgetItem(lat_input.text())
            item3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, item3)
            item6 = QTableWidgetItem(note_input.toPlainText())
            item6.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 6, item6)

            # 更新数据库
            if risk_id:
                update_data = {}
                if project_input.text() != project:
                    update_data['project'] = project_input.text()
                if type_input.currentText() != risk_type:
                    update_data['type'] = type_input.currentText()
                if lng_input.text() != lng_text:
                    try:
                        update_data['longitude'] = float(lng_input.text())
                    except ValueError:
                        pass
                if lat_input.text() != lat_text:
                    try:
                        update_data['latitude'] = float(lat_input.text())
                    except ValueError:
                        pass
                if note_input.toPlainText() != note:
                    update_data['note'] = note_input.toPlainText()

                if update_data:
                    self.db_manager.update_risk(risk_id, **update_data)

            self._loading_data = False
            show_success_message(self, '成功', '记录已更新')
            self.update_filter_options()
            self.dataChanged.emit()

    def delete_selected(self):
        """删除选中的记录（含对应图片和标注文件）"""
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, '提示', '请先选择要删除的记录')
            return

        reply = QMessageBox.question(
            self, '确认删除',
            f'确定要删除选中的 {len(selected_rows)} 条记录吗？\n关联的图片和标注文件也将被删除。',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            for row_info in sorted(selected_rows, key=lambda x: x.row(), reverse=True):
                row = row_info.row()

                # 获取图片路径（列 10）并删除文件
                img_item = self.table.item(row, 10)
                if img_item and img_item.text():
                    self._delete_risk_files(img_item.text())

                # 删除数据库记录
                id_item = self.table.item(row, 8)
                if id_item:
                    risk_id = id_item.data(Qt.UserRole)
                    self.db_manager.delete_risk(risk_id)
                self.table.removeRow(row)

            self.stats_label.setText(f'共 {self.table.rowCount()} 条记录')
            self.dataChanged.emit()
            log_operation('报表分析', '批量删除', f'删除 {len(selected_rows)} 条风险记录')

    def export_to_csv(self):
        """导出当前报表数据至 CSV"""
        default_dir = get_application_path() / 'csv'
        default_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        default_path = str(default_dir / f'{timestamp}.csv')

        csv_path, _ = QFileDialog.getSaveFileName(
            self, '导出报表', default_path,
            'CSV 文件 (*.csv)'
        )
        if not csv_path:
            return

        # 收集表头（移除 ↕ 排序标记）
        headers = []
        for col in range(self.table.columnCount()):
            text = self.table.horizontalHeaderItem(col).text() if self.table.horizontalHeaderItem(col) else ''
            headers.append(text.replace(' ↕', ''))

        try:
            with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(headers)

                for row in range(self.table.rowCount()):
                    row_data = []
                    for col in range(self.table.columnCount()):
                        item = self.table.item(row, col)
                        row_data.append(item.text() if item else '')
                    writer.writerow(row_data)

            show_success_message(self, '导出成功', f'报表已导出至:\n{csv_path}')
            open_file_explorer(Path(csv_path).parent)
        except Exception as e:
            QMessageBox.critical(self, '导出失败', f'导出 CSV 失败:\n{str(e)}')
            logger.exception('导出CSV失败')

        log_operation('报表分析', '导出CSV', str(csv_path))

    def show_full_image(self, img_path: str):
        """使用 ImageViewerDialog 展示完整图片，支持按表格顺序翻页并同步选中"""
        # 从当前数据中收集所有有效图片路径
        paths = []
        current_idx = 0
        for risk in self._current_risks:
            p = risk.get('image_path', '')
            if p and Path(p).exists():
                if p == img_path:
                    current_idx = len(paths)
                paths.append(p)
        if not paths:
            return

        dialog = ImageViewerDialog(paths, current_idx, self)

        def _on_index_changed(idx: int):
            """切换图片时同步选中对应的表格行"""
            target_path = paths[idx]
            for row, risk in enumerate(self._current_risks):
                if risk.get('image_path') == target_path:
                    self.table.selectRow(row)
                    break

        dialog.currentIndexChanged.connect(_on_index_changed)
        _on_index_changed(current_idx)  # 初始选中
        dialog.exec()

    def edit_record(self, risk: dict):
        """编辑单条记录（通过ID匹配）"""
        risk_id = risk.get('id')
        if risk_id is None:
            return

        for row in range(self.table.rowCount()):
            id_item = self.table.item(row, 8)
            if id_item and id_item.data(Qt.UserRole) == risk_id:
                self.edit_row(row)
                break

    @staticmethod
    def _delete_risk_files(image_path: str):
        """删除风险记录关联的图片和标注文件"""
        path = Path(image_path)
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        # 删除对应的标注文件（相同文件名，.txt 后缀）
        txt_path = path.with_suffix('.txt')
        if txt_path.exists():
            try:
                txt_path.unlink()
            except OSError:
                pass

    def delete_record(self, risk: dict):
        """删除单条记录（含对应图片和标注文件）"""
        reply = QMessageBox.question(
            self, '确认删除',
            '确定要删除这条记录吗？\n关联的图片和标注文件也将被删除。',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            img_path = risk.get('image_path', '')
            if img_path:
                self._delete_risk_files(img_path)
            self.db_manager.delete_risk(risk['id'])
            self.load_data()
            self.dataChanged.emit()
            log_operation('报表分析', '删除记录', f'风险ID: {risk["id"]}')

