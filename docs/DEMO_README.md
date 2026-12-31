# 汉化工坊 · 在线体验版

这是纯静态体验页，不需要后端或 API Key。

- 演示视频：https://www.youtube.com/watch?v=Gm7CT30D7Jw
- 实际处理范围：视频前 2 分钟（120 秒）
- 生成方式：本地汉化工坊实际运行；源语言为本地视频 Whisper 词级识别，任务号 `ac39ff3999`
- 演示是静态快照，不会自动同步本地后续任务；演示视频由该任务的同一源文件转码，时间基准与本地一致
- 页面功能：视频字幕叠加、双语脚本、术语表、质量检查、诊断记录、字幕导出 SRT / VTT / ASS
- 静态页不提供新任务、链接解析、OCR、Whisper 或视频烧录

## GitHub Pages

在 GitHub 仓库的 `Settings → Pages` 中设置：

- Source: `Deploy from a branch`
- Branch: `main`
- Folder: `/docs`

页面地址：https://wryb118.github.io/roast-studio/

## 更新演示内容

`demo-data.js` 来自任务 `ac39ff3999` 的实际结果；视频片段 `assets/demo-first2min.mp4` 是同一视频的前 2 分钟，仅用于功能演示，版权归原作者 NationSquid。
