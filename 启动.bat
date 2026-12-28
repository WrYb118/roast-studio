@echo off
chcp 65001 >nul
cd /d "%~dp0"

python -c "import fastapi, uvicorn, requests, jieba, imageio_ffmpeg, yt_dlp, yt_dlp_ejs, faster_whisper, python_multipart" >nul 2>nul
if errorlevel 1 (
  echo 正在安装依赖...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo 依赖安装失败，请检查 Python 和网络环境。
    pause
    exit /b 1
  )
)

echo 烤肉工坊启动中：http://127.0.0.1:8765
python app.py
if errorlevel 1 pause
