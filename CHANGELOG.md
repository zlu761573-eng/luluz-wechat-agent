# Changelog

## 2.2.0 · luluz的微信agent

- 基于开源 vchat 2.1.0，整理为独立的 luluz 微信 Agent 技术仓库。
- 新增 macOS 27 / 微信 4.2.x 隔离副本密钥捕获方案：
  - `tools/capture_keys.py`：lldb 在 `CCKeyDerivationPBKDF` 下断点记录主密钥/盐/轮数；
  - `tools/derive_keys.py`：按各库 salt 派生并校验密钥，写入 `~/.vchat/data/keys.json`；
  - 文档 `docs/MACOS27_WECHAT42.md`。
- 新增视频号/媒体技术能力：
  - `tools/finder_extract.py`：解析本地 `message_0.db` 中的 `finderFeed` 卡片（文案、账号、时长、封面、视频地址），支持列表、统计、查看、尝试下载；
  - `tools/article_extract.py`：公众号文章链接正文提取；
  - `tools/media_transcribe.py`：`ffmpeg + mlx-whisper` 音视频本地转写；
  - `tools/image_ocr.swift`：macOS Vision 本地图片 OCR；
  - 文档 `docs/FINDER_MEDIA.md`。
- 安装脚本、README、命令行描述更新为 luluz 品牌，移除旧品牌标识。
