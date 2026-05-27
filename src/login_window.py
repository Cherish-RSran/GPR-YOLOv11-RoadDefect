# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：login_window.py
@IDE ：PyCharm
@Purpose ：登录界面
@Blog ：https://rsran.blog.csdn.net/
"""
# 登录界面模块
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QCheckBox, QMessageBox)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont, QPixmap, QIcon
from .config import config
from .utils import get_application_path


class LoginWindow(QWidget):
    """登录窗口"""

    # 登录成功信号
    login_success = Signal()

    def __init__(self):
        super().__init__()
        self.init_ui()
        self.apply_theme()
        # 延迟加载凭证，确保外部信号连接已完成
        QTimer.singleShot(200, self._load_credentials)

    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle('探地雷达 B-scan 图像智能分析系统')
        self.setFixedSize(400, 560)

        # 窗口图标
        icon_path = get_application_path() / 'resources' / 'logo.png'
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # 主布局
        layout = QVBoxLayout()
        layout.setContentsMargins(40, 40, 40, 40)

        # 左上角 logo
        logo_path = get_application_path() / 'resources' / 'logo.png'
        if logo_path.exists():
            logo_label = QLabel()
            pixmap = QPixmap(str(logo_path))
            logo_label.setPixmap(pixmap.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation))
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo_label)

        # 标题
        title_label = QLabel('探地雷达 B-scan 图像智能分析系统')
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont('Microsoft YaHei', 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet('color: #2c3e50;')
        layout.addWidget(title_label)
        layout.addSpacing(4)  # 标题 → 副标题

        # 副标题
        subtitle_label = QLabel('基于 YOLOv11 模型的道路隐患智能识别解决方案')
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_label.setFont(QFont('Microsoft YaHei', 10))
        subtitle_label.setStyleSheet('color: #7f8c8d;')
        layout.addWidget(subtitle_label)
        layout.addSpacing(30)  # 副标题 → 用户名标签

        # 用户名输入
        username_layout = QVBoxLayout()
        username_layout.setSpacing(12)  # 用户名标签 → 输入框
        username_label = QLabel('用户名')
        username_label.setFont(QFont('Microsoft YaHei', 9))
        username_layout.addWidget(username_label)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText('请输入用户名')
        self.username_input.setFont(QFont('Microsoft YaHei', 10))
        self.username_input.setFixedHeight(40)
        username_layout.addWidget(self.username_input)
        layout.addLayout(username_layout)
        layout.addSpacing(12)  # 用户名输入框 → 密码标签

        # 密码输入
        password_layout = QVBoxLayout()
        password_layout.setSpacing(12)  # 密码标签 → 输入框
        password_label = QLabel('密码')
        password_label.setFont(QFont('Microsoft YaHei', 9))
        password_layout.addWidget(password_label)

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText('请输入密码')
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setFont(QFont('Microsoft YaHei', 10))
        self.password_input.setFixedHeight(40)
        password_layout.addWidget(self.password_input)
        layout.addLayout(password_layout)
        layout.addSpacing(25)  # 密码输入框 → 记住账号密码

        # 记住账号密码
        self.remember_cb = QCheckBox('记住账号密码')
        self.remember_cb.setFont(QFont('Microsoft YaHei', 9))
        self.remember_cb.setStyleSheet('color: #7f8c8d; margin-left: 2px;')
        self.remember_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.remember_cb)
        layout.addSpacing(70)  # 记住账号密码 → 登录/注册按钮

        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.setSpacing(15)  # 登录按钮 ↔ 注册按钮

        # 登录按钮
        self.login_btn = QPushButton('登录')
        self.login_btn.setFont(QFont('Microsoft YaHei', 11, QFont.Bold))
        self.login_btn.setFixedHeight(45)
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self.handle_login)
        button_layout.addWidget(self.login_btn)

        # 注册按钮
        self.register_btn = QPushButton('注册')
        self.register_btn.setFont(QFont('Microsoft YaHei', 10))
        self.register_btn.setFixedHeight(45)
        self.register_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.register_btn.clicked.connect(self.handle_register)
        button_layout.addWidget(self.register_btn)

        layout.addLayout(button_layout)

        # 底部信息
        footer_label = QLabel('默认账号: admin / admin123')
        footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_label.setFont(QFont('Microsoft YaHei', 8))
        footer_label.setStyleSheet('color: #95a5a6; margin-top: 20px;')
        layout.addWidget(footer_label)

        # 弹簧推到底部
        layout.addStretch()

        self.setLayout(layout)

    def apply_theme(self):
        """应用主题"""
        # 自定义样式
        self.setStyleSheet('''
            QWidget {
                background-color: #f5f5f5;
            }
            QLineEdit {
                background-color: white;
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                padding: 8px;
                font-size: 14px;
            }
            QLineEdit:focus {
                border: 2px solid #1abc9c;
            }
            QPushButton {
                background-color: #1abc9c;
                color: white;
                border: none;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #16a085;
            }
            QPushButton:pressed {
                background-color: #149174;
            }
        ''')

    def _load_credentials(self):
        """加载已保存的账号密码"""
        remember = config.get_bool('Login', 'remember', False)
        self.remember_cb.setChecked(remember)
        if remember:
            saved_user = config.get('Login', 'username', '')
            saved_pwd = config.get('Login', 'password', '')
            if saved_user and saved_pwd:
                self.username_input.setText(saved_user)
                self.password_input.setText(saved_pwd)

    def _save_credentials(self):
        """保存账号密码到配置"""
        remember = self.remember_cb.isChecked()
        config.set('Login', 'remember', 'true' if remember else 'false')
        if remember:
            config.set('Login', 'username', self.username_input.text().strip())
            config.set('Login', 'password', self.password_input.text().strip())

    def handle_login(self):
        """处理登录"""
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()

        # 验证账号密码
        if username == 'admin' and password == 'admin123':
            self._save_credentials()
            self.login_success.emit()
        else:
            QMessageBox.warning(self, '登录失败', '用户名或密码错误！')

    def handle_register(self):
        """处理注册"""
        QMessageBox.information(self, '提示', '注册功能暂未开放，请使用默认账号登录。')

    def keyPressEvent(self, event):
        """回车键登录"""
        if event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            self.handle_login()
        super().keyPressEvent(event)


