# 第三方组件声明

“汉化工坊”的 Windows 便携版包含或依赖以下开源组件。各组件保留其原始许可证；
本文件只做汇总，具体条款以各项目仓库和发行包中的许可证文件为准。

| 组件 | 用途 | 许可证 |
|---|---|---|
| Python | 运行时 | PSF License |
| FastAPI | 本地 API | MIT |
| Uvicorn | ASGI 服务器 | BSD-3-Clause |
| Requests | HTTP 客户端 | Apache-2.0 |
| Pydantic | 数据模型 | MIT |
| yt-dlp / yt-dlp-ejs | 视频信息与字幕解析 | Unlicense / 各组件声明 |
| imageio-ffmpeg | 打包 FFmpeg | BSD-2-Clause |
| FFmpeg（imageio-ffmpeg 内置 Windows 构建） | 音视频处理、字幕烧录 | GPL-3.0-or-later（该构建启用了 GPL 组件） |
| jieba / wordninja | 中文分词、英文断词 | MIT / 各组件声明 |
| faster-whisper | 本地语音识别 | MIT |
| CTranslate2 | Whisper 推理 | MIT |
| av | 音频解码 | BSD-3-Clause |
| ONNX Runtime | OCR 推理 | MIT |
| RapidOCR | 画面字幕 OCR | Apache-2.0 |
| OpenCV | 图像处理 | Apache-2.0 |
| NumPy | 数值计算 | BSD-3-Clause 等 |
| python-multipart | 文件上传 | Apache-2.0 |
| Node.js | yt-dlp JavaScript 运行时 | MIT |
| Hugging Face Hub | Whisper 模型下载 | Apache-2.0 |
| PyInstaller | Windows 打包 | GPL-2.0-or-later（含 bootloader 例外） |

## FFmpeg

便携版内的 FFmpeg 来自 `imageio-ffmpeg` 附带的 Windows 构建；当前构建配置启用了
GPL。对应的 FFmpeg 源代码可从上游获取：

- https://ffmpeg.org/download.html
- https://www.gyan.dev/ffmpeg/builds/

FFmpeg 的许可证全文随构建来源提供；分发本工具时应保留相应许可证与源码获取说明。

## 模型

- RapidOCR 的 OCR 模型随 RapidOCR 包提供。
- 本地 Whisper 模型默认在首次使用语音识别时由 faster-whisper 下载，模型由
  Systran/faster-whisper 分发；使用前请确认对应模型许可证。
- Node.js 的许可证文件位于程序目录的 `_internal/node/LICENSE`。
