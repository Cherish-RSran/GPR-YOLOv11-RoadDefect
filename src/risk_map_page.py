# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：risk_map_page.py
@IDE ：PyCharm
@Purpose ：风险大屏页面
@Blog ：https://rsran.blog.csdn.net/
"""
# 风险大屏模块
import json
from pathlib import Path
from typing import List
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
                               QPushButton, QLabel, QFrame, QStackedWidget)
from PySide6.QtCore import Qt, QDate, QUrl, QObject, Signal, Slot
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtGui import QFont
from .database import DatabaseManager
from .utils import get_application_path, FilterBar, get_merged_types
from .config import config
from .logger import logger


class IgnoreSslPage(QWebEnginePage):
    """忽略 SSL 错误的页面"""
    def certificateError(self, error):
        return True
    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        print(f'[JS] {message}')



class PythonBridge(QObject):
    """Python 与 JavaScript 通信桥接"""

    # 信号
    initialDataRequested = Signal()
    resetCenterRequested = Signal()
    mapReady = Signal()

    @Slot()
    def requestInitialData(self):
        """请求初始数据"""
        self.initialDataRequested.emit()

    @Slot()
    def requestResetCenter(self):
        """请求回中"""
        self.resetCenterRequested.emit()

    @Slot()
    def onMapReady(self):
        """地图初始化完成回调（由 JS initMap 末尾调用）"""
        self.mapReady.emit()


class RiskMapPage(QWidget):
    """风险大屏页面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.reports_dir = get_application_path() / 'reports'
        self.db_manager = DatabaseManager(str(get_application_path() / config.database_path))

        self.python_bridge = PythonBridge()
        self.current_risks = []
        self._page_loaded = False
        self._pending_map_data = None

        self.init_ui()
        self.setup_web_channel()
        self.load_initial_data()

    def showEvent(self, event):
        """切换到此页面时不做任何操作，保留用户当前状态"""
        super().showEvent(event)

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
        title_label = QLabel('风险大屏')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setStyleSheet('color: #2c3e50;')
        toolbar_layout.addWidget(title_label)

        toolbar_layout.addStretch()

        # 刷新按钮
        refresh_btn = QPushButton('🔄 刷新')
        refresh_btn.setFont(QFont('Microsoft YaHei', 9))
        refresh_btn.setFixedSize(80, 32)
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setToolTip('重新加载所有风险数据和地图标记')
        refresh_btn.clicked.connect(self.refresh_all)
        toolbar_layout.addWidget(refresh_btn)

        layout.addWidget(toolbar)

        # 主内容区
        content = QWidget()
        content.setStyleSheet('background-color: #f8f9fa;')
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 0)
        content_layout.setSpacing(5)

        # 筛选区
        self.filter_bar = FilterBar(show_overlay=True)
        self.filter_bar.filterApplied.connect(self._on_filter_applied)
        self.filter_bar.overlay_checkbox.stateChanged.connect(self.toggle_overlay)
        content_layout.addWidget(self.filter_bar)

        # 地图容器（QStackedWidget：加载文字 → web_view）
        map_container = QFrame()
        map_container.setStyleSheet('''
            QFrame {
                background-color: #eef3f7;
                border-radius: 10px;
                border: 1px solid #ecf0f1;
            }
        ''')
        map_container.setMinimumHeight(300)
        map_layout = QVBoxLayout(map_container)
        map_layout.setContentsMargins(0, 0, 0, 0)

        self.map_stack = QStackedWidget()

        # 第 0 页：加载文字
        loading_page = QWidget()
        loading_layout = QVBoxLayout(loading_page)
        self.loading_label = QLabel('底图正在加载，请稍后......')
        self.loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading_label.setFont(QFont('Microsoft YaHei', 14))
        self.loading_label.setStyleSheet('color: #7f8c8d;')
        loading_layout.addWidget(self.loading_label)
        self.map_stack.addWidget(loading_page)

        # 第 1 页：web_view
        self.web_view = QWebEngineView()
        self.web_view.setPage(IgnoreSslPage(self))
        self.web_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        settings = self.web_view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        html_path = Path(__file__).parent.parent / 'resources' / 'map.html'
        self.web_view.setUrl(QUrl.fromLocalFile(str(html_path)))
        self.map_stack.addWidget(self.web_view)

        self.map_stack.setCurrentIndex(0)
        map_layout.addWidget(self.map_stack)
        content_layout.addWidget(map_container, stretch=1)

        # 底部统计
        self.stats_label = QLabel('共 0 个风险点位')
        self.stats_label.setFont(QFont('Microsoft YaHei', 9))
        self.stats_label.setStyleSheet('color: #7f8c8d; padding: 10px;')
        self.stats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content_layout.addWidget(self.stats_label)

        layout.addWidget(content)

    def setup_web_channel(self):
        """设置 WebChannel"""
        channel = QWebChannel(self)
        channel.registerObject('pythonBridge', self.python_bridge)

        # 设置到页面
        self.web_view.page().setWebChannel(channel)

        # 连接信号
        self.python_bridge.initialDataRequested.connect(self.send_initial_data)
        self.python_bridge.resetCenterRequested.connect(self.on_reset_center)
        self.python_bridge.mapReady.connect(self.on_map_ready)

        # 页面加载完成后发送 API Key
        self.web_view.loadFinished.connect(self.on_page_loaded)
        html_path = Path(__file__).parent.parent / 'resources' / 'map.html'
        logger.info('[风险大屏] 开始加载地图页面: %s (存在: %s)', html_path, html_path.exists())

    def on_page_loaded(self, success):
        """页面加载完成回调"""
        if success:
            logger.info('[风险大屏] 地图页面加载完成，开始发送配置')
            self._page_loaded = True
            self.send_config_to_map()
            # 刷新缓存的初始数据
            if self._pending_map_data:
                self._flush_map_data(self._pending_map_data)
                self._pending_map_data = None
        else:
            logger.warning('[风险大屏] 地图页面加载失败，请检查网络或 map.html 文件')

    def on_map_ready(self):
        """地图就绪后切换到 web_view，隐藏加载文字"""
        logger.info('[风险大屏] 地图初始化完成（onMapReady 回调）')
        self.map_stack.setCurrentIndex(1)

    def send_config_to_map(self):
        """将当前配置（经纬度、缩放等）发送到地图"""
        if not self._page_loaded:
            logger.warning('[风险大屏] send_config_to_map 跳过：页面未就绪')
            return
        api_key = config.tianditu_key
        default_lng = config.get_float('Map', 'default_longitude', 121.4737)
        default_lat = config.get_float('Map', 'default_latitude', 31.2304)
        default_zoom = config.get_int('Map', 'default_zoom', 12)
        dblclick_zoom = config.get_int('Map', 'dblclick_zoom', 20)
        logger.info('[风险大屏] 发送地图配置: key_len=%d, lat=%s, lng=%s, zoom=%d',
                     len(api_key), default_lat, default_lng, default_zoom)
        js = f'setApiKey("{api_key}", {default_lat}, {default_lng}, {default_zoom}, {dblclick_zoom});'
        self.web_view.page().runJavaScript(js)

    def navigate_to_risk(self, lat: float, lng: float):
        """飞入到指定风险点"""
        if self._page_loaded:
            self.web_view.page().runJavaScript(f'flyToRisk({lat}, {lng});')

    def on_reset_center(self):
        """回中按钮：重读配置并重置地图视图"""
        self.send_config_to_map()
        self.web_view.page().runJavaScript('resetCenter();')

    def load_initial_data(self):
        """加载初始数据"""
        # 更新筛选选项
        self.update_filter_options()

        # 应用筛选
        self.apply_filters()

    def refresh_all(self):
        """全部刷新：重置筛选条件、重置地图视图、重绘标记"""
        logger.info('[风险大屏] 手动刷新全部')
        self.reset_filters()
        if self._page_loaded:
            self.send_config_to_map()
            self.web_view.page().runJavaScript('refreshBaseMap();')
        else:
            logger.warning('[风险大屏] 刷新跳过：页面未就绪')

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
        self._do_filter(project, risk_type, start_time, end_time)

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
        self._do_filter(project, risk_type, start_time, end_time)

    def _do_filter(self, project, risk_type, start_time, end_time):
        risks = self.db_manager.get_risks(
            project=project,
            risk_type=risk_type,
            start_time=start_time,
            end_time=end_time
        )

        self.current_risks = risks
        logger.info('[风险大屏] 筛选查询: project=%s, type=%s, %s~%s → %d 条',
                     project or '全部', risk_type or '全部', start_time, end_time, len(risks))

        # 更新统计
        self.stats_label.setText(f'共 {len(risks)} 个风险点位')

        # 发送标记数据到地图（不重置地图视图）
        self.send_data_to_map(risks)
        self.toggle_overlay()

    def toggle_overlay(self):
        """切换叠加显示状态"""
        if not self._page_loaded:
            return
        visible = str(self.filter_bar.overlay_checkbox.isChecked()).lower()
        self.web_view.page().runJavaScript(f'toggleMarkers({visible});')

    def reset_filters(self):
        """重置筛选条件"""
        self.filter_bar.project_combo.setCurrentText('全部')
        self.filter_bar.type_combo.setCurrentText('全部')
        self.filter_bar.set_start_date(QDate.currentDate().addYears(-1))
        self.filter_bar.set_end_date(QDate.currentDate())
        self.filter_bar.overlay_checkbox.setChecked(True)
        self.apply_filters()

    def send_initial_data(self):
        """发送初始数据到地图"""
        self.send_data_to_map(self.current_risks)

    def send_data_to_map(self, risks: List[dict]):
        """发送数据到地图（页面未就绪时缓存，等 on_page_loaded 刷新）"""
        map_data = []
        for risk in risks:
            img_path = None
            if risk.get('image_path'):
                img_path = QUrl.fromLocalFile(risk['image_path']).toString()
            map_data.append({
                'id': risk['id'],
                'project': risk['project'],
                'type': risk['type'],
                'longitude': risk['longitude'],
                'latitude': risk['latitude'],
                'detection_time': risk['detection_time'],
                'confidence': risk['confidence'],
                'image_path': img_path,
                'note': risk['note']
            })

        if not self._page_loaded:
            self._pending_map_data = map_data
            logger.info('[风险大屏] 页面未就绪，缓存 %d 条标记数据待发送', len(map_data))
            return

        logger.info('[风险大屏] 发送 %d 条标记数据到地图', len(map_data))
        self._flush_map_data(map_data)

    def _flush_map_data(self, map_data: list):
        """实际执行 JS 发送数据到地图"""
        js_code = f'setMapData({json.dumps(map_data)});'
        self.web_view.page().runJavaScript(js_code)
