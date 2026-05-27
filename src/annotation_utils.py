# -*- coding: utf-8 -*-
"""
@Time ： 2026/05/20 13:14
@Auth ： RS迷途小书童
@File ：annotation_utils.py
@IDE ：PyCharm
@Purpose ：标注工具类
@Blog ：https://rsran.blog.csdn.net/
"""
# 标注工具类
from pathlib import Path
from typing import List, Tuple
from .logger import logger
from .config import config


class Annotation:
    """标注框类"""

    def __init__(self, class_id: int, cx: float, cy: float, w: float, h: float):
        self.class_id = class_id
        self.cx = cx  # 中心点 x (归一化 0-1)
        self.cy = cy  # 中心点 y (归一化 0-1)
        self.w = w    # 宽度 (归一化 0-1)
        self.h = h    # 高度 (归一化 0-1)

    def to_tuple(self) -> Tuple[int, float, float, float, float]:
        """转换为元组格式"""
        return (self.class_id, self.cx, self.cy, self.w, self.h)

    def to_xywh(self, img_width: int, img_height: int) -> Tuple[int, int, int, int]:
        """转换为像素坐标的 xywh 格式"""
        x = int((self.cx - self.w / 2) * img_width)
        y = int((self.cy - self.h / 2) * img_height)
        w = int(self.w * img_width)
        h = int(self.h * img_height)
        return (x, y, w, h)

    def from_xywh(self, x: int, y: int, w: int, h: int, img_width: int, img_height: int):
        """从像素坐标更新归一化坐标"""
        self.cx = (x + w / 2) / img_width
        self.cy = (y + h / 2) / img_height
        self.w = w / img_width
        self.h = h / img_height


class AnnotationManager:
    """标注管理器"""

    def __init__(self, labels_dir: str, classes_path: str = None):
        self.labels_dir = Path(labels_dir)
        self.classes_path = Path(classes_path) if classes_path else self.labels_dir / 'classes.txt'
        self.classes = self._load_classes()

    def _load_classes(self) -> List[str]:
        """加载类别列表（优先 CategoryManager，后备 classes.txt / config.risk_types）"""
        try:
            from .category_manager import CategoryManager
            cm = CategoryManager()
            categories = cm.get_all()
            if categories:
                return categories
        except Exception:
            logger.warning('[标注工具] CategoryManager 加载类别失败，尝试后备方案')
        if self.classes_path.exists():
            with open(self.classes_path, 'r', encoding='utf-8') as f:
                classes = [line.strip() for line in f if line.strip()]
                if classes:
                    return classes
        from .config import config
        return config.risk_types

    def _get_label_path(self, image_path: str) -> Path:
        """根据图片路径推导标注文件路径（images/ → labels/）"""
        img = Path(image_path)
        for parent in img.parents:
            if parent.name == 'images':
                labels_base = parent.parent / 'labels'
                rel = img.relative_to(parent)
                return (labels_base / rel).with_suffix('.txt')
        # 回退：直接使用 labels_dir + 文件名
        return self.labels_dir / f"{img.stem}.txt"

    def get_class_name(self, class_id: int) -> str:
        """根据类别 ID 获取类别名称"""
        if 0 <= class_id < len(self.classes):
            return self.classes[class_id]
        return f"Unknown ({class_id})"

    def get_class_id(self, class_name: str) -> int:
        """根据类别名称获取类别 ID"""
        try:
            return self.classes.index(class_name)
        except ValueError:
            return -1

    def load_annotations(self, image_path: str) -> List[Annotation]:
        """加载图片对应的标注"""
        label_path = self._get_label_path(image_path)

        annotations = []

        if label_path.exists():
            with open(label_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        parts = list(map(float, line.split()))
                        if len(parts) >= 5:
                            class_id = int(parts[0])
                            cx, cy, w, h = parts[1:5]
                            annotations.append(Annotation(class_id, cx, cy, w, h))
                    except (ValueError, IndexError):
                        continue

        return annotations

    def save_annotations(self, image_path: str, annotations: List[Annotation]):
        """保存标注到文件"""
        label_path = self._get_label_path(image_path)
        label_path.parent.mkdir(parents=True, exist_ok=True)

        with open(label_path, 'w', encoding='utf-8') as f:
            for ann in annotations:
                f.write(f"{ann.class_id} {ann.cx:.6f} {ann.cy:.6f} {ann.w:.6f} {ann.h:.6f}\n")
