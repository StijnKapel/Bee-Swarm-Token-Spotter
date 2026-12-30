@echo off
cd /d "%~dp0"
py -m pip install opencv-python numpy mss pillow
py -m pip install onnxruntime-directml || py -m pip install onnxruntime
py -m pip install dxcam
py app\token_link.py
pause
