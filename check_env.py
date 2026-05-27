# -*- coding: utf-8 -*-
"""环境检查脚本"""
import sys
import os
import importlib

print(f"Python: {sys.version}")
print(f"Executable: {sys.executable}")
print(f"Platform: {sys.platform}")
print()

# 项目需要的第三方库
required = {
    'PySide6': 'PySide6',
    'PySide6.QtWebEngineWidgets': 'PySide6-WebEngine',
    'PySide6.QtWebChannel': 'PySide6-WebChannel',
    'PySide6.QtWebEngineCore': 'PySide6-WebEngineCore',
    'ultralytics': 'ultralytics',
    'cv2': 'opencv-python',
    'numpy': 'numpy',
    'torch': 'torch',
    'torchvision': 'torchvision',
    'onnxruntime': 'onnxruntime',
    'onnx': 'onnx',
    'psutil': 'psutil',
    'pynvml': 'nvidia-ml-py',
    'lxml': 'lxml',
}

print("=== 依赖检查 ===")
all_ok = True
for mod_name, pkg_name in required.items():
    try:
        mod = importlib.import_module(mod_name)
        ver = getattr(mod, '__version__', 'unknown')
        print(f"  [OK] {mod_name} ({pkg_name}) v{ver}")
    except ImportError as e:
        print(f"  [FAIL] {mod_name} ({pkg_name}) - {e}")
        all_ok = False

print()

# 检查 PySide6 版本
try:
    import PySide6
    print(f"PySide6 version: {PySide6.__version__}")
except Exception as e:
    print(f"PySide6 version check failed: {e}")

# 检查 torch CUDA
try:
    import torch
    print(f"torch CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"torch CUDA device: {torch.cuda.get_device_name(0)}")
except Exception as e:
    print(f"torch CUDA check failed: {e}")

# 检查 site-packages 路径
print()
print("=== site-packages 路径 ===")
for p in sys.path:
    if 'site-packages' in p or 'Site-packages' in p:
        print(f"  {p}")
        if os.path.exists(p):
            count = len(os.listdir(p))
            print(f"    ({count} items)")

print()
if all_ok:
    print("所有依赖检查通过！")
else:
    print("有依赖缺失，请检查！")
