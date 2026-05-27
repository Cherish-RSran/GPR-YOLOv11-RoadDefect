# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：onnx_inference.py
@IDE ：PyCharm
@Purpose ：ONNX 推理引擎
@Blog ：https://rsran.blog.csdn.net/
"""
# ONNX/PT 推理引擎（基于 ultralytics YOLO）
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Optional
from PySide6.QtCore import QObject, Signal
from .logger import logger
import cv2
import numpy as np

try:
    from ultralytics import YOLO
except ImportError:
    print("警告: 未安装 ultralytics，推理功能不可用")
    YOLO = None


class ONNXInferenceEngine(QObject):
    """推理引擎（支持 .onnx 和 .pt，基于 ultralytics YOLO）"""

    progress_updated = Signal(str)

    def __init__(self, model_path: str, conf_threshold: float = 0.25,
                 iou_threshold: float = 0.45, device: str = 'CPU',
                 imgsz: int = 800):
        super().__init__()
        self.model_path = Path(model_path)
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.device = device
        self.imgsz = imgsz
        self.model = None

        self._load_model()

    def _load_model(self):
        """加载模型（.onnx 或 .pt）"""
        try:
            self.model = YOLO(str(self.model_path))
            print(f"模型加载成功: {self.model_path}")
            print(f"推理 imgsz: {self.imgsz}")
            print(f"设备: {self.device}")
        except Exception as e:
            logger.exception('[ONNX推理] 模型加载失败')
            raise

    def infer_batch(self, image_paths: List[str], output_dir: str,
                    classes: List[str] = None) -> List[str]:
        """批量推理"""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        processed_files = []
        total = len(image_paths)

        for i, img_path in enumerate(image_paths):
            try:
                self.progress_updated.emit(f"{i+1}/{total}")

                img_path_str = str(img_path)
                image = cv2.imread(img_path_str)
                if image is None:
                    print(f"无法读取图片: {img_path_str}")
                    continue

                # 推理（直接使用 YOLO predict，返回原始 Results）
                yolo_results = self.model.predict(
                    source=image,
                    imgsz=self.imgsz,
                    conf=self.conf_threshold,
                    iou=self.iou_threshold,
                    device='cpu' if self.device == 'CPU' else 'cuda:0',
                    verbose=False
                )

                for result in yolo_results:
                    if result.boxes is None:
                        continue

                    # 使用 YOLO 内置绘制（更高品质，与 model.predict(save=True) 相同）
                    annotated_image = result.plot()

                    # 保存结果（文件名加时间戳避免重复）
                    img_name = Path(img_path).stem
                    result_name = f"{img_name}_{ts}"
                    save_path = output_path / f"{result_name}.png"
                    cv2.imwrite(str(save_path), annotated_image)

                    # 保存 YOLO 格式标注文件（与结果图片前缀一致）
                    self._save_yolo_labels(
                        output_path / f"{result_name}.txt",
                        result.boxes.xyxy.cpu().numpy(),
                        result.boxes.conf.cpu().numpy(),
                        result.boxes.cls.cpu().numpy().astype(int),
                        image.shape[:2]
                    )

                    processed_files.append(str(save_path))

            except Exception as e:
                print(f"处理图片失败 {img_path}: {str(e)}")

        self.progress_updated.emit("推理完成！")
        return processed_files

    @staticmethod
    def _save_yolo_labels(txt_path: Path, boxes_xyxy: np.ndarray,
                          confs: np.ndarray, cls_ids: np.ndarray,
                          img_shape: Tuple[int, int]):
        """保存 YOLO 格式标注"""
        h, w = img_shape[:2]
        with open(txt_path, 'w', encoding='utf-8') as f:
            for i in range(len(boxes_xyxy)):
                x1, y1, x2, y2 = boxes_xyxy[i].astype(float)
                x_c = ((x1 + x2) / 2) / w
                y_c = ((y1 + y2) / 2) / h
                bw = (x2 - x1) / w
                bh = (y2 - y1) / h
                f.write(f"{int(cls_ids[i])} {x_c:.6f} {y_c:.6f} {bw:.6f} {bh:.6f} {float(confs[i]):.6f}\n")


def get_model_expected_imgsz(model_path: str) -> Optional[int]:
    """读取 ONNX 模型文件的实际输入尺寸，PT 返回 None（动态尺寸）"""
    path = Path(model_path)
    if path.suffix == '.onnx':
        try:
            import onnxruntime as ort
            session = ort.InferenceSession(str(path))
            shape = session.get_inputs()[0].shape
            if len(shape) == 4 and isinstance(shape[2], int) and isinstance(shape[3], int):
                return shape[2]  # H == W for YOLO
        except Exception:
            logger.debug('[ONNX推理] 无法读取模型输入尺寸: %s', model_path)
    return None


def get_available_models(models_dir: str) -> List[str]:
    """获取可用的模型列表（.onnx 和 .pt）"""
    models_path = Path(models_dir)
    if not models_path.exists():
        return []
    exts = ('*.onnx', '*.pt')
    files = []
    for ext in exts:
        files.extend(models_path.glob(ext))
    return sorted(f.name for f in files)


def get_inference_device() -> str:
    """获取推理设备"""
    try:
        import torch
        if torch.cuda.is_available():
            return 'CUDA'
    except ImportError:
        pass
    return 'CPU'
