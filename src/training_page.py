# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：training_page.py
@IDE ：PyCharm
@Purpose ：模型训练页面
@Blog ：https://rsran.blog.csdn.net/
"""
# 模型训练模块
import gc
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QPushButton, QLabel, QComboBox, QSpinBox,
                               QDoubleSpinBox, QTextEdit, QCheckBox,
                               QFrame, QProgressBar, QScrollArea, QMessageBox, QLineEdit)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from .utils import get_application_path, create_section_frame
from .config import config
from .logger import log_operation, logger

# ANSI 转义码（颜色、清行等）
_ANSI_RE = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]|\x1b\[K')


def _strip_ansi(text: str) -> str:
    """去除 ANSI 转义码"""
    return _ANSI_RE.sub('', text)


class TrainingWorker(QThread):
    """训练工作线程"""

    log_updated = Signal(str)
    progress_updated = Signal(int, int)  # epoch, total_epochs
    finished = Signal(bool, str)  # success, message

    def __init__(self, params: dict):
        super().__init__()
        self.params = params
        self._stop_requested = False
        self._monitor_active = False

    def run(self):
        """执行训练（实时捕获 stdout/stderr，支持停止和进度更新）"""
        import os

        # 确保没有残留的 stop 文件
        save_dir = Path(self.params['project_dir']) / self.params['name']
        stop_file = save_dir / 'stop'
        if stop_file.exists():
            stop_file.unlink()

        # ── TeeStream：将 stdout/stderr 同时输出到控制台和日志信号 ──
        orig_stdout, orig_stderr = sys.stdout, sys.stderr

        class LogTee:
            def __init__(self, original):
                self.original = original
                self._buf = ''

            def write(self, text):
                try:
                    if self.original and hasattr(self.original, 'write'):
                        self.original.write(text)
                        self.original.flush()
                except (OSError, ValueError):
                    pass
                self._buf += text
                while '\n' in self._buf:
                    line, self._buf = self._buf.split('\n', 1)
                    clean = _strip_ansi(line).rstrip()
                    if clean:
                        self._emit(clean)

            def flush(self):
                try:
                    if self.original and hasattr(self.original, 'flush'):
                        self.original.flush()
                except (OSError, ValueError):
                    pass

        # 将 TrainingWorker 实例捕获到闭包
        worker = self

        class LogTeeForStdout(LogTee):
            def _emit(self, line):
                worker.log_updated.emit(line)
                worker._parse_epoch_line(line)

        class LogTeeForStderr(LogTee):
            def _emit(self, line):
                worker.log_updated.emit(line)

        sys.stdout = LogTeeForStdout(orig_stdout)
        sys.stderr = LogTeeForStderr(orig_stderr)

        try:
            # 导入 ultralytics
            from ultralytics import YOLO

            # 加载预训练模型
            model = YOLO(self.params['model'])

            # 回调：训练循环内直接注入 trainer.stop（最可靠的停止路径）
            def _check_stop(trainer):
                if self._stop_requested:
                    trainer.stop = True
            model.add_callback('on_train_batch_end', _check_stop)
            model.add_callback('on_train_epoch_end', _check_stop)

            # 监控线程：持续尝试获取 trainer 并设置停止（覆盖预加载阶段）
            self._monitor_active = True

            def _monitor():
                while self._monitor_active:
                    if self._stop_requested:
                        t = getattr(model, 'trainer', None)
                        if t is not None:
                            t.stop = True
                            return
                    time.sleep(0.3)

            threading.Thread(target=_monitor, daemon=True).start()

            # 检查是否在预加载阶段已被停止
            if self._stop_requested:
                self.log_updated.emit("训练已取消")
                self.finished.emit(False, "训练已取消")
                return

            # 训练参数
            train_args = {
                'data': self.params['data_yaml'],
                'epochs': self.params['epochs'],
                'batch': self.params['batch'],
                'imgsz': self.params['imgsz'],
                'lr0': self.params['lr'],
                'optimizer': self.params['optimizer'],
                'device': self.params['device'],
                'project': self.params['project_dir'],
                'name': self.params['name'],
                'exist_ok': True,
                'verbose': True,
            }

            # 添加数据增强参数
            if self.params.get('mosaic', True):
                train_args['mosaic'] = self.params['mosaic']
            if self.params.get('mixup', False):
                train_args['mixup'] = self.params['mixup']
            if 'hsv_h' in self.params:
                train_args['hsv_h'] = self.params['hsv_h']
            if 'hsv_s' in self.params:
                train_args['hsv_s'] = self.params['hsv_s']
            if 'hsv_v' in self.params:
                train_args['hsv_v'] = self.params['hsv_v']

            # 开始训练
            self.log_updated.emit("开始训练...")
            self.log_updated.emit(f"模型: {self.params['model']}")
            self.log_updated.emit(f"数据集: {self.params['data_yaml']}")
            self.log_updated.emit(f"轮次: {self.params['epochs']}")
            self.log_updated.emit(f"批大小: {self.params['batch']}")
            self.log_updated.emit(f"图片尺寸: {self.params['imgsz']}")
            self.log_updated.emit(f"学习率: {self.params['lr']}")
            self.log_updated.emit(f"优化器: {self.params['optimizer']}")
            self.log_updated.emit(f"设备: {self.params['device']}")
            self.log_updated.emit("-" * 50)

            # 训练模型（阻塞，但 stdout 会被 LogTee 实时捕获）
            results = model.train(**train_args)

            # 重命名权重文件：best.pt → {时间戳}.pt
            weights_dir = Path(results.save_dir) / 'weights'
            ts = self.params['name']
            best_pt = weights_dir / 'best.pt'
            if best_pt.exists():
                best_pt.rename(weights_dir / f'{ts}.pt')

            # 检查是否被用户停止
            if self._stop_requested:
                self.log_updated.emit("-" * 50)
                self.log_updated.emit("训练已被用户停止")
                self.finished.emit(False, f"训练已停止\n{ts}.pt")
                return

            # 训练完成
            self.log_updated.emit("-" * 50)
            self.log_updated.emit("训练完成！")
            self.log_updated.emit("训练完成，正在导出 ONNX...")

            # 导出 ONNX（打包环境直接导出，开发环境用子进程隔离）
            if self.params.get('export_onnx', True):
                self.log_updated.emit("正在导出 ONNX 模型...")

                # 释放 GPU 显存，防止 CUDA 冲突
                try:
                    import torch
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                        torch.cuda.synchronize()
                except ImportError:
                    pass
                del model
                gc.collect()

                try:
                    import shutil
                    import subprocess
                    pt_path = str(weights_dir / f'{ts}.pt')

                    if getattr(sys, 'frozen', False):
                        # 打包环境：直接在当前进程导出，避免子进程重新启动 exe
                        from ultralytics import YOLO as _YOLO
                        env_copy = os.environ.copy()
                        env_copy['CUDA_VISIBLE_DEVICES'] = '-1'
                        try:
                            _model = _YOLO(pt_path)
                            _model.export(format="onnx", dynamic=True, simplify=False, opset=17, device="cpu")
                            del _model
                            gc.collect()
                            export_ok = True
                        except Exception as e:
                            self.log_updated.emit(f"ONNX 导出异常: {e}")
                            export_ok = False
                    else:
                        # 开发环境：用子进程隔离，避免 onnx C++ 清理时段错误
                        import subprocess, json
                        pt_path_str = str(weights_dir / f'{ts}.pt')
                        export_code = (
                            'from ultralytics import YOLO;'
                            'YOLO({}).export(format="onnx",dynamic=True,simplify=False,opset=17,device="cpu")'
                        ).format(json.dumps(pt_path_str))
                        env = os.environ.copy()
                        env['CUDA_VISIBLE_DEVICES'] = '-1'
                        result = subprocess.run(
                            [sys.executable, '-c', export_code],
                            capture_output=True, text=True, timeout=180,
                            env=env
                        )
                        export_ok = result.returncode == 0

                    if export_ok:
                        renamed_onnx = weights_dir / f'{ts}.onnx'
                        best_onnx = weights_dir / 'best.onnx'
                        if best_onnx.exists():
                            best_onnx.rename(renamed_onnx)
                        if renamed_onnx.exists():
                            self.log_updated.emit(f"ONNX 已导出: {renamed_onnx}")
                            # 移动到 models/ 根目录，供风险预测页使用
                            target_dir = Path(self.params['project_dir']).parent
                            target_onnx = target_dir / f'{ts}.onnx'
                            shutil.move(str(renamed_onnx), str(target_onnx))
                            self.log_updated.emit(f"ONNX 已移动到: {target_onnx}")
                            # 保存 imgsz 到数据库
                            try:
                                from .database import DatabaseManager
                                db = DatabaseManager(
                                    str(get_application_path() / config.database_path))
                                db.save_model_metadata(
                                    target_onnx.name,
                                    self.params['imgsz'],
                                    target_onnx.stat().st_size
                                )
                            except Exception as db_err:
                                self.log_updated.emit(f"保存模型信息到数据库失败: {db_err}")
                        else:
                            self.log_updated.emit("ONNX 导出完成，但未找到输出文件")
                    else:
                        self.log_updated.emit("ONNX 导出异常（不影响训练结果）")
                except subprocess.TimeoutExpired:
                    self.log_updated.emit("ONNX 导出超时（不影响训练结果）")
                except Exception as onnx_err:
                    self.log_updated.emit(f"ONNX 导出失败（不影响训练结果）: {onnx_err}")

            self.finished.emit(True, f"训练成功完成！\n{ts}.pt\n{ts}.onnx")

        except Exception as e:
            import traceback
            self.log_updated.emit(f"训练失败: {str(e)}")
            self.log_updated.emit(traceback.format_exc())
            self.finished.emit(False, f"训练失败: {str(e)}")
            logger.exception('训练失败')

        finally:
            sys.stdout = orig_stdout
            sys.stderr = orig_stderr
            self._monitor_active = False
            # 清理 stop 文件
            try:
                if stop_file.exists():
                    stop_file.unlink()
            except Exception:
                pass

    def _parse_epoch_line(self, line: str):
        """解析 epoch 行（如 '  1/10         0G  ...'），更新进度条"""
        m = re.match(r'^\s*(\d+)/(\d+)\s+\S', line)
        if m:
            epoch = int(m.group(1))
            total = self.params.get('epochs', int(m.group(2)))
            self.progress_updated.emit(epoch, total)

    def stop(self):
        """停止训练"""
        self._stop_requested = True


class TrainingPage(QWidget):
    """模型训练页面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples_dir = get_application_path() / config.get('Training', 'default_dataset', 'samples')
        self.models_dir = get_application_path() / 'models'
        self.worker: Optional[TrainingWorker] = None

        self.init_ui()
        self.load_available_models()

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
        title_label = QLabel('模型训练')
        title_label.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title_label.setStyleSheet('color: #2c3e50;')
        toolbar_layout.addWidget(title_label)

        toolbar_layout.addStretch()

        reset_btn = QPushButton('🔄 重置')
        reset_btn.setFont(QFont('Microsoft YaHei', 9))
        reset_btn.setFixedSize(80, 32)
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setToolTip('将所有训练参数恢复为默认值')
        reset_btn.clicked.connect(self.reset_params)
        toolbar_layout.addWidget(reset_btn)

        layout.addWidget(toolbar)

        # 主内容区
        content = QWidget()
        content.setStyleSheet('background-color: #f8f9fa;')
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(15)

        # 参数配置区
        param_frame, param_content_layout = create_section_frame('训练参数')
        # 压缩参数区间距，让训练日志区更大
        param_content_layout.setContentsMargins(10, 10, 10, 10)
        param_content_layout.setSpacing(5)
        # 替换单标题为双标题（训练参数 | 参数说明）
        header_frame = QFrame()
        header_frame.setStyleSheet('''
            QFrame {
                background-color: #f8f9fa;
                border-bottom: 1px solid #ecf0f1;
                border-radius: 10px 10px 0 0;
            }
        ''')
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(15, 0, 15, 0)
        left_title = QLabel('训练参数')
        left_title.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        left_title.setStyleSheet('color: #2c3e50; border: none; padding: 10px 0;')
        header_layout.addWidget(left_title, 1)
        # 右侧标题容器，与下方参数说明文字对齐
        right_holder = QWidget()
        right_holder_layout = QHBoxLayout(right_holder)
        right_holder_layout.setContentsMargins(0, 0, 0, 0)
        right_title = QLabel('参数说明')
        right_title.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        right_title.setStyleSheet('color: #2c3e50; border: none; padding: 10px 0;')
        right_holder_layout.addWidget(right_title)
        right_holder_layout.addStretch()
        header_layout.addWidget(right_holder, 1)
        old_layout = param_frame.layout()
        old_title = old_layout.itemAt(0).widget()
        old_layout.removeWidget(old_title)
        old_title.deleteLater()
        old_layout.insertWidget(0, header_frame)

        param_row = QHBoxLayout()
        param_content_layout.addLayout(param_row)

        param_layout = QGridLayout()
        param_layout.setContentsMargins(0, 0, 0, 0)
        param_layout.setSpacing(10)
        param_layout.setColumnStretch(0, 0)
        param_layout.setColumnStretch(1, 1)
        param_row.addLayout(param_layout, stretch=1)

        # 数据集路径
        lbl = QLabel('数据集路径:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 0, 0)
        self.dataset_edit = QLineEdit(str(self.samples_dir))
        self.dataset_edit.setMaximumWidth(280)
        param_layout.addWidget(self.dataset_edit, 0, 1)

        # 模型选择
        lbl = QLabel('预训练模型:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 1, 0)
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(120)
        self.model_combo.setMaximumWidth(280)
        self.model_combo.setFont(QFont('Microsoft YaHei', 9))
        self.model_combo.setEditable(True)
        self.model_combo.lineEdit().setReadOnly(True)
        self.model_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.model_combo, 1, 1)

        # 训练轮次
        lbl = QLabel('训练轮次:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 2, 0)
        self.epochs_spin = QSpinBox()
        self.epochs_spin.setRange(1, 1000)
        self.epochs_spin.setValue(config.get_int('Training', 'default_epochs', 200))
        self.epochs_spin.setFixedWidth(150)
        self.epochs_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.epochs_spin, 2, 1)

        # 批大小
        lbl = QLabel('批大小:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 3, 0)
        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(1, 64)
        self.batch_spin.setValue(config.get_int('Training', 'default_batch', 8))
        self.batch_spin.setFixedWidth(150)
        self.batch_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.batch_spin, 3, 1)

        # 图片尺寸
        lbl = QLabel('图片尺寸:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 4, 0)
        self.imgsz_combo = QComboBox()
        self.imgsz_combo.addItems(['512', '640', '768', '800', '832', '1024', '1280'])
        self.imgsz_combo.setCurrentText(config.get('Training', 'default_imgsz', '640'))
        self.imgsz_combo.setFixedWidth(150)
        self.imgsz_combo.setEditable(True)
        self.imgsz_combo.lineEdit().setReadOnly(True)
        self.imgsz_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.imgsz_combo, 4, 1)

        # 学习率
        lbl = QLabel('学习率:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 5, 0)
        self.lr_spin = QDoubleSpinBox()
        self.lr_spin.setRange(0.0001, 1.0)
        self.lr_spin.setDecimals(4)
        self.lr_spin.setValue(config.get_float('Training', 'default_lr', 0.01))
        self.lr_spin.setSingleStep(0.001)
        self.lr_spin.setFixedWidth(150)
        self.lr_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.lr_spin, 5, 1)

        # 优化器
        lbl = QLabel('优化器:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 6, 0)
        self.optimizer_combo = QComboBox()
        self.optimizer_combo.addItems(['SGD', 'Adam', 'AdamW'])
        self.optimizer_combo.setCurrentText(config.get('Training', 'default_optimizer', 'SGD'))
        self.optimizer_combo.setFixedWidth(150)
        self.optimizer_combo.setEditable(True)
        self.optimizer_combo.lineEdit().setReadOnly(True)
        self.optimizer_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.optimizer_combo, 6, 1)

        # 设备
        lbl = QLabel('设备:')
        lbl.setMaximumWidth(160)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(lbl, 7, 0)
        self.device_label = QLabel('CPU')
        self.device_label.setMaximumWidth(280)
        self.device_label.setStyleSheet('color: #7f8c8d; padding: 5px 10px; '
                                        'background-color: #ecf0f1; border-radius: 4px;')
        self.device_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        param_layout.addWidget(self.device_label, 7, 1)

        # 数据增强
        self.mosaic_checkbox = QCheckBox('Mosaic 数据增强')
        self.mosaic_checkbox.setChecked(True)
        param_layout.addWidget(self.mosaic_checkbox, 8, 0)

        self.mixup_checkbox = QCheckBox('Mixup 数据增强')
        self.mixup_checkbox.setChecked(False)
        param_layout.addWidget(self.mixup_checkbox, 8, 1)

        # HSV 增强
        self.hsv_checkbox = QCheckBox('HSV 增强')
        _hsv_on = config.get_bool('Training', 'default_hsv_enabled', False)
        self.hsv_checkbox.setChecked(_hsv_on)
        self.hsv_checkbox.setMaximumWidth(160)
        self.hsv_checkbox.toggled.connect(self._toggle_hsv)
        param_layout.addWidget(self.hsv_checkbox, 9, 0)
        hsv_frame = QFrame()
        hsv_layout = QHBoxLayout(hsv_frame)
        hsv_layout.setContentsMargins(0, 0, 0, 0)

        self.hsv_h_spin = QDoubleSpinBox()
        self.hsv_h_spin.setRange(0, 1)
        self.hsv_h_spin.setDecimals(3)
        self.hsv_h_spin.setValue(config.get_float('Training', 'default_hsv_h', 0.015) if _hsv_on else 0.0)
        self.hsv_h_spin.setSingleStep(0.001)
        self.hsv_h_spin.setFixedWidth(72)
        self.hsv_h_spin.setSuffix(' H')
        self.hsv_h_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hsv_h_spin.setEnabled(_hsv_on)
        hsv_layout.addWidget(self.hsv_h_spin)

        self.hsv_s_spin = QDoubleSpinBox()
        self.hsv_s_spin.setRange(0, 1)
        self.hsv_s_spin.setDecimals(2)
        self.hsv_s_spin.setValue(config.get_float('Training', 'default_hsv_s', 0.7) if _hsv_on else 0.0)
        self.hsv_s_spin.setSingleStep(0.01)
        self.hsv_s_spin.setFixedWidth(72)
        self.hsv_s_spin.setSuffix(' S')
        self.hsv_s_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hsv_s_spin.setEnabled(_hsv_on)
        hsv_layout.addWidget(self.hsv_s_spin)

        self.hsv_v_spin = QDoubleSpinBox()
        self.hsv_v_spin.setRange(0, 1)
        self.hsv_v_spin.setDecimals(2)
        self.hsv_v_spin.setValue(config.get_float('Training', 'default_hsv_v', 0.4) if _hsv_on else 0.0)
        self.hsv_v_spin.setSingleStep(0.01)
        self.hsv_v_spin.setFixedWidth(72)
        self.hsv_v_spin.setSuffix(' V')
        self.hsv_v_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hsv_v_spin.setEnabled(_hsv_on)
        hsv_layout.addWidget(self.hsv_v_spin)

        param_layout.addWidget(hsv_frame, 9, 1)

        # 导出 ONNX
        self.export_onnx_checkbox = QCheckBox('训练完成后导出 ONNX')
        self.export_onnx_checkbox.setChecked(True)
        param_layout.addWidget(self.export_onnx_checkbox, 10, 0, 1, 4)

        # 统一所有参数组件高度
        for row in range(param_layout.rowCount()):
            for col in range(param_layout.columnCount()):
                item = param_layout.itemAtPosition(row, col)
                if item and item.widget():
                    item.widget().setFixedHeight(30)

        # 参数说明面板
        desc_panel = QWidget()
        desc_panel.setStyleSheet('border: 2px solid #ecf0f1;')
        desc_panel_layout = QVBoxLayout(desc_panel)
        desc_panel_layout.setContentsMargins(10, 10, 10, 10)
        desc_panel_layout.setSpacing(0)

        desc_scroll = QScrollArea()
        desc_scroll.setWidgetResizable(True)
        desc_scroll.setStyleSheet('QScrollArea { border: none; background: transparent; }')
        desc_inner = QWidget()
        desc_inner.setStyleSheet('border: none;')
        desc_inner_layout = QVBoxLayout(desc_inner)
        desc_inner_layout.setContentsMargins(0, 0, 5, 0)
        desc_inner_layout.setSpacing(10)

        descs = [
            ('数据集路径',
             '样本数据所在文件夹。软件根目录的 <b>samples/</b> 下：<br>'
             '&nbsp;&nbsp;├ <code>images/train/</code> — 训练图片<br>'
             '&nbsp;&nbsp;├ <code>images/val/</code> — 验证图片<br>'
             '&nbsp;&nbsp;├ <code>labels/train/</code> — 训练标注<br>'
             '&nbsp;&nbsp;└ <code>labels/val/</code> — 验证标注<br>'
             '路径错误将导致训练无法启动，请确保目录结构完整。'),
            ('预训练模型',
             'YOLO 权重文件（<code>.pt</code>），位于 <b>models/</b> 文件夹。<br>'
             '支持 <span style="color:#1abc9c;">yolo11n/s/m/l/x</span>。<br>'
             '模型越大（n→x）：精度越高，训练越慢，<span style="color:#e74c3c;">GPU 显存</span>需求越大。<br>'
             '显存不足时换用小模型或减小 <b>批大小</b>。'),
            ('训练轮次（Epochs）',
             '模型遍历整个数据集的次数。<br>'
             '轮次越多：拟合越充分，但 <span style="color:#e74c3c;">过拟合</span>风险增加。<br>'
             '硬件影响：更多轮次 = 更长训练时间，与 GPU 速度直接相关。<br>'
             '建议 100~300 轮，观察损失曲线停止下降时可提前停止。'),
            ('批大小（Batch）',
             '每批同时处理的图片数量。<br>'
             '越大：梯度更稳定，训练更快，但 <span style="color:#e74c3c;">GPU 显存</span>占用更高。<br>'
             '越小：对显存要求低，但梯度噪声大。若出现 <b>CUDA OOM</b> 错误请减小此值。<br>'
             '典型值：4~16（根据显存大小调整）。'),
            ('图片尺寸（imgsz）',
             '输入模型的图片分辨率（像素）。<br>'
             '越大：保留更多细节，小目标检测更好，但 <span style="color:#e74c3c;">显存和耗时</span>成倍增加。<br>'
             '推荐 <b>640×640</b>（YOLO 标准），显存充足可用 832。'),
            ('学习率（LR）',
             '梯度下降的步长大小，直接影响模型能否收敛。<br>'
             '过大：损失震荡不收敛<br>'
             '过小：收敛极慢或陷入局部最优<br>'
             '推荐范围 <span style="color:#e67e22;">0.001~0.01</span>，与硬件无关。'),
            ('优化器',
             '参数更新算法选择。<br>'
             '<b style="color:#2ecc71;">SGD</b>：经典稳定，需手动调整学习率<br>'
             '<b style="color:#3498db;">Adam</b>：自适应学习率，收敛快，对新手友好<br>'
             '<b style="color:#9b59b6;">AdamW</b>：Adam + 权重衰减，泛化更优<br>'
             '对硬件无直接影响。'),
            ('设备',
             '训练硬件选择。<br>'
             '<span style="color:#27ae60;">CUDA (GPU)</span>：训练速度比 CPU <b>快 10~50 倍</b>，大模型必须使用<br>'
             '<span style="color:#7f8c8d;">CPU</span>：通用但极慢，仅适合小数据集调试<br>'
             '系统自动检测，有 NVIDIA GPU 则默认使用 CUDA。'),
            ('Mosaic / Mixup',
             '数据增强技术。<br>'
             '<b>Mosaic</b>：将 4 张图拼为 1 张，大幅提升 <span style="color:#e74c3c;">小目标</span>检测能力<br>'
             '<b>Mixup</b>：按比例混合两张图，增强 <span style="color:#3498db;">泛化性</span><br>'
             'Mosaic 强烈建议开启，Mixup 可根据数据量选择。<br>'
             '增加轻微训练开销，与硬件关系不大。'),
            ('HSV 增强',
             '<b>H</b>色相 / <b>S</b>饱和度 / <b>V</b>明度 随机扰动。<br>'
             '推荐值：H=0.015, S=0.7, V=0.4（需勾选"HSV 增强"启用）<br>'
             '雷达 B-scan 灰度图不适用色彩增强，默认关闭。<br>'
             '模拟不同光照、天气、相机参数下的色彩变化。<br>'
             '增强模型在实拍场景中的 <span style="color:#27ae60;">鲁棒性</span>。<br>'
             '计算开销极小，不影响硬件选择。'),
            ('导出 ONNX',
             '训练完成后自动导出 <b>ONNX</b> 格式模型。<br>'
             '<span style="color:#e74c3c;">.pt</span>：PyTorch 原生格式，训练和推理均可使用，需 PyTorch 环境。<br>'
             '<span style="color:#3498db;">.onnx</span>：开放式神经网络交换格式，跨平台部署无需 PyTorch，<br>'
             '支持 <span style="color:#3498db;">TensorRT</span> 加速推理。<br>'
             '导出的 ONNX 将自动移到 <b>models/</b> 目录，可在风险预测页使用。'),
            ('结果保存路径',
             '训练结果保存在软件根目录的 <b style="color:#e74c3c;">models/train/{时间戳}/weights/</b><br>'
             '&nbsp;&nbsp;├ <code>{时间戳}.pt</code> — PyTorch 权重<br>'
             '&nbsp;&nbsp;└ ONNX 将自动移动到 <b style="color:#3498db;">models/{时间戳}.onnx</b><br>'
             '可在 <b>风险预测</b> 页点击刷新按钮加载新模型。'),
        ]

        for title, text in descs:
            tl = QLabel(f'<b>{title}</b>')
            tl.setStyleSheet('color: #2c3e50; font-size: 12px; border: none;')
            tl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            desc_inner_layout.addWidget(tl)
            dl = QLabel(text)
            dl.setWordWrap(True)
            dl.setStyleSheet('color: #7f8c8d; font-size: 11px; border: none; line-height: 1.3;')
            dl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            desc_inner_layout.addWidget(dl)

        desc_inner_layout.addStretch()
        desc_scroll.setWidget(desc_inner)
        desc_panel_layout.addWidget(desc_scroll)
        param_row.addWidget(desc_panel, stretch=1)

        content_layout.addWidget(param_frame)

        # 日志输出区（标题右侧带进度条）
        log_frame, log_content_layout = create_section_frame('训练日志')

        # 替换标题为：左"训练日志" + 右进度条
        old_title = log_frame.layout().itemAt(0).widget()
        header = QFrame()
        header.setStyleSheet('''
            QFrame {
                background-color: #f8f9fa;
                border-bottom: 1px solid #ecf0f1;
                border-radius: 10px 10px 0 0;
            }
        ''')
        hl = QHBoxLayout(header)
        hl.setContentsMargins(15, 0, 0, 0)
        lbl = QLabel('训练日志')
        lbl.setFont(QFont('Microsoft YaHei', 10, QFont.Bold))
        lbl.setStyleSheet('color: #2c3e50; border: none;')
        hl.addWidget(lbl)
        hl.addStretch()

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximum(self.epochs_spin.value())
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat(f'0/{self.epochs_spin.value()} 轮')
        self.progress_bar.setFixedWidth(350)
        self.progress_bar.setFixedHeight(22)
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
        hl.addWidget(self.progress_bar)

        # 训练轮次改变时同步更新进度条
        self.epochs_spin.valueChanged.connect(self._update_progress_max)

        log_frame.layout().removeWidget(old_title)
        old_title.deleteLater()
        log_frame.layout().insertWidget(0, header)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont('Consolas', 9))
        self.log_output.setStyleSheet('''
            QTextEdit {
                background-color: #2c3e50;
                color: #ecf0f1;
                border: none;
                padding: 10px;
                border-radius: 5px;
            }
        ''')
        log_content_layout.addWidget(self.log_output)

        content_layout.addWidget(log_frame, stretch=1)

        # 按钮区
        button_layout = QHBoxLayout()

        self.start_btn = QPushButton('🚀 开始训练')
        self.start_btn.setFont(QFont('Microsoft YaHei', 11, QFont.Bold))
        self.start_btn.setFixedSize(150, 45)
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.setStyleSheet('background-color: #1abc9c; color: white; '
                                    'border: none; border-radius: 8px;')
        self.start_btn.clicked.connect(self.start_training)
        button_layout.addWidget(self.start_btn)

        self.stop_btn = QPushButton('⏹️ 停止')
        self.stop_btn.setFont(QFont('Microsoft YaHei', 11))
        self.stop_btn.setFixedSize(120, 45)
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setStyleSheet('background-color: #e74c3c; color: white; '
                                   'border: none; border-radius: 8px;')
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_training)
        button_layout.addWidget(self.stop_btn)

        button_layout.addStretch()

        content_layout.addLayout(button_layout)

        layout.addWidget(content)

    def load_available_models(self):
        """加载可用的预训练模型"""
        self.model_combo.clear()

        # 添加 YOLOv11 预训练模型
        yolo_models = [
            'yolo11n.pt',
            'yolo11s.pt',
            'yolo11m.pt',
            'yolo11l.pt',
            'yolo11x.pt'
        ]

        for model_name in yolo_models:
            model_path = self.models_dir / model_name
            if model_path.exists():
                self.model_combo.addItem(model_name)
            else:
                self.model_combo.addItem(f'{model_name} (未安装)')

        # 添加自定义模型
        custom_models = list(self.models_dir.glob('*.pt'))
        for model_path in custom_models:
            if model_path.name not in yolo_models:
                self.model_combo.addItem(model_path.name)

        # 选中配置中的默认模型
        saved = config.get('Training', 'default_model', '')
        if saved:
            idx = self.model_combo.findText(saved, Qt.MatchFlag.MatchStartsWith)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)

        # 检测设备
        try:
            import torch
            if torch.cuda.is_available():
                self.device_label.setText('CUDA (GPU)')
                self.device_label.setStyleSheet('color: #27ae60; padding: 5px 10px; '
                                             'background-color: #d5f4e6; border-radius: 4px;')
        except ImportError:
            pass

    def start_training(self):
        """开始训练"""
        # 检查数据集
        data_dir = Path(self.dataset_edit.text())
        data_yaml = data_dir / 'data.yaml'
        if not data_yaml.exists():
            # 创建简单的 data.yaml
            self.create_data_yaml(data_yaml, data_dir)

        # 获取参数
        params = {
            'model': self.models_dir / self.model_combo.currentText().split(' ')[0],
            'data_yaml': str(data_yaml),
            'epochs': self.epochs_spin.value(),
            'batch': self.batch_spin.value(),
            'imgsz': int(self.imgsz_combo.currentText()),
            'lr': self.lr_spin.value(),
            'optimizer': self.optimizer_combo.currentText(),
            'device': 'cuda:0' if 'CUDA' in self.device_label.text() else 'cpu',
            'project_dir': str(self.models_dir / 'train'),
            'name': datetime.now().strftime('%Y%m%d_%H%M%S'),
            'mosaic': self.mosaic_checkbox.isChecked(),
            'mixup': self.mixup_checkbox.isChecked(),
            'export_onnx': self.export_onnx_checkbox.isChecked()
        }

        # 仅当 HSV 增强启用时才传递 HSV 参数
        if self.hsv_checkbox.isChecked():
            params['hsv_h'] = self.hsv_h_spin.value()
            params['hsv_s'] = self.hsv_s_spin.value()
            params['hsv_v'] = self.hsv_v_spin.value()

        # 创建工作线程
        self.worker = TrainingWorker(params)
        self.worker.log_updated.connect(self.on_log_updated)
        self.worker.progress_updated.connect(self.on_progress_updated)
        self.worker.finished.connect(self.on_training_finished)

        # 更新UI状态
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.log_output.clear()
        self.log_output.append("准备开始训练...")

        # 启动线程
        self.worker.start()
        log_operation('模型训练', '开始训练', f'模型={params["model"].name} 轮数={params["epochs"]} 设备={params["device"]}')

    def stop_training(self):
        """停止训练"""
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.log_output.append("\n正在停止训练...")
        log_operation('模型训练', '停止训练')
        # 不断开按钮，让用户可在预加载阶段多次点击
        # 训练真正结束后由 on_training_finished 禁用

    def create_data_yaml(self, yaml_path: Path, data_dir: Path = None):
        """创建 data.yaml 文件（从 classes.txt 读取类别）"""
        classes_path = get_application_path() / 'samples' / 'labels' / 'train' / 'classes.txt'
        class_names = []
        if classes_path.exists():
            with open(classes_path, 'r', encoding='utf-8') as f:
                class_names = [line.strip() for line in f if line.strip()]

        lines = ['# 数据集配置', f'path: {data_dir}', 'train: images/train', 'val: images/val', '', '# 类别', 'names:']
        for name in class_names:
            lines.append(f'  - {name}')
        yaml_content = '\n'.join(lines) + '\n'

        with open(yaml_path, 'w', encoding='utf-8') as f:
            f.write(yaml_content)

    def on_log_updated(self, message: str):
        """日志更新（同时输出到 UI 和日志文件）"""
        self.log_output.append(message)
        # 自动滚动到底部
        sb = self.log_output.verticalScrollBar()
        sb.setValue(sb.maximum())
        # 同步写入日志文件
        logger.info('[训练输出] %s', message)

    def on_progress_updated(self, epoch: int, total_epochs: int):
        """进度更新"""
        self.progress_bar.setMaximum(total_epochs)
        self.progress_bar.setValue(epoch)
        self.progress_bar.setFormat(f'{epoch}/{total_epochs} 轮')

    def _update_progress_max(self, epochs: int):
        """训练轮次参数改变时同步更新进度条最大值"""
        self.progress_bar.setMaximum(epochs)
        if self.progress_bar.value() == 0:
            self.progress_bar.setFormat(f'0/{epochs} 轮')

    def reset_params(self):
        """重置所有参数为默认值"""
        self.epochs_spin.setValue(config.get_int('Training', 'default_epochs', 200))
        self.batch_spin.setValue(config.get_int('Training', 'default_batch', 8))
        self.imgsz_combo.setCurrentText(config.get('Training', 'default_imgsz', '640'))
        self.lr_spin.setValue(config.get_float('Training', 'default_lr', 0.01))
        self.optimizer_combo.setCurrentText(config.get('Training', 'default_optimizer', 'SGD'))
        self.mosaic_checkbox.setChecked(True)
        self.mixup_checkbox.setChecked(False)
        _hsv_on = config.get_bool('Training', 'default_hsv_enabled', False)
        self.hsv_checkbox.setChecked(_hsv_on)
        self.hsv_h_spin.setValue(config.get_float('Training', 'default_hsv_h', 0.015) if _hsv_on else 0.0)
        self.hsv_s_spin.setValue(config.get_float('Training', 'default_hsv_s', 0.7) if _hsv_on else 0.0)
        self.hsv_v_spin.setValue(config.get_float('Training', 'default_hsv_v', 0.4) if _hsv_on else 0.0)
        self.export_onnx_checkbox.setChecked(True)
        self.dataset_edit.setText(str(self.samples_dir))
        # 重置默认模型
        saved = config.get('Training', 'default_model', '')
        if saved:
            idx = self.model_combo.findText(saved, Qt.MatchFlag.MatchStartsWith)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)

    def _toggle_hsv(self, checked: bool):
        """切换 HSV 增强启用状态"""
        self.hsv_h_spin.setEnabled(checked)
        self.hsv_s_spin.setEnabled(checked)
        self.hsv_v_spin.setEnabled(checked)
        if not checked:
            self.hsv_h_spin.setValue(0.0)
            self.hsv_s_spin.setValue(0.0)
            self.hsv_v_spin.setValue(0.0)

    def on_training_finished(self, success: bool, message: str):
        """训练完成"""
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)

        # 停止或失败时清空进度条
        if not success:
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat(f'0/{self.epochs_spin.value()} 轮')

        # 弹窗（文字可选中，方便复制路径）
        msg_box = QMessageBox(self)
        if success:
            msg_box.setIcon(QMessageBox.Icon.Information)
            msg_box.setWindowTitle('训练完成')
        else:
            msg_box.setIcon(QMessageBox.Icon.Warning)
            msg_box.setWindowTitle('训练失败')
        msg_box.setText(message)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Ok)
        for lbl in msg_box.findChildren(QLabel):
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        msg_box.exec()

        # 用户关闭弹窗后清理训练资源
        self._cleanup_training_resources()

    def _cleanup_training_resources(self):
        """清理训练相关内存和资源"""
        # 确保 worker 线程完全停止并释放
        if self.worker:
            if self.worker.isRunning():
                self.worker.quit()
                self.worker.wait(3000)
            self.worker.deleteLater()
            self.worker = None

        # 清理 GPU 显存
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except ImportError:
            pass

        # 强制垃圾回收
        gc.collect()


