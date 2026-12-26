# 视频号 / 公众号 / 图片 / 视频技术能力

本仓库在 vchat 基础上提供以下纯技术能力；不包含任何学习复盘/知识库业务流程。

## 1. 视频号卡片提取（tools/finder_extract.py）

解密后的 `message_0.db` 里，微信视频号分享卡片以 XML type 51 的 `<finderFeed>` 保存，通常包含：

- `nickname`（账号名）、`username`（视频号 ID）、`objectId`
- `desc`（发布文案/标题/话题标签）
- `videoPlayDuration`（时长）、`width`/`height`
- `coverUrl` / `thumbUrl`、`url`（视频 CDN 地址，带短期 token）

```bash
python3 tools/finder_extract.py list -n 20       # 最近 20 条视频号卡片 + 文案
python3 tools/finder_extract.py stats           # 账号/会话/时长/话题统计
python3 tools/finder_extract.py show 1          # 查看某条完整信息
python3 tools/finder_extract.py download 1 -o ~/Desktop/finder
python3 tools/finder_extract.py list -n 50 "AI" # 关键词搜索
```

说明：

- `list` 只读取本地解密库，不联网；
- 视频 CDN URL 带短期 token，过期会返回 `HTTP 400 token not exist!`；要下载原视频，请在刚收到/刚转发时尽快提取；
- `download` 失败时会保存元数据 JSON，不会修改微信数据。

## 2. 公众号文章正文提取（tools/article_extract.py）

读取公开的微信公众号文章页面（`mp.weixin.qq.com`），提取标题、作者、摘要和正文文本：

```bash
python3 tools/article_extract.py "https://mp.weixin.qq.com/s/..."          # 打印正文
python3 tools/article_extract.py "https://mp.weixin.qq.com/s/..." --json   # JSON
python3 tools/article_extract.py "https://mp.weixin.qq.com/s/..." -o a.md  # 存 Markdown
```

说明：

- 公众号文章是公开网页，不依赖微信数据库；若文章触发验证/防盗链，可在浏览器打开后复制正文或使用浏览器自动化；
- 本地已订阅公众号文章可直接用 vchat：`vchat biz-ls`、`vchat biz-accounts`、`vchat biz-search`、`vchat biz-articles`、`vchat biz-info`；
- 若链接来自微信分享卡片，可从消息 XML 中取 `<url>` 后再交给本脚本。

## 3. 音视频本地转写（tools/media_transcribe.py）

用 `ffmpeg` 提取音频，再用本地 `mlx-whisper` 转写；适合语音消息、聊天视频、视频号原视频等内容理解：

```bash
python3 tools/media_transcribe.py audio.mp4
python3 tools/media_transcribe.py audio.mp4 -o transcript.txt
python3 tools/media_transcribe.py audio.mp4 -o transcript.json
```

依赖：

```bash
python -m pip install mlx-whisper imageio-ffmpeg
# 如系统没有 ffmpeg：
ln -sf "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" ~/.local/bin/ffmpeg
```

说明：

- 音频转写不依赖画面，遮挡/花字/字幕看不清都不影响；
- 可用 `--model` 或环境变量 `WHISPER_MODEL` 指定模型，`--language zh` 指定中文；
- 本地 Whisper 模型首次使用时会下载到本机缓存。

## 4. 图片文字识别（tools/image_ocr.swift）

调用 macOS 自带 Vision 框架做本地 OCR（中文/英文），无需上传图片：

```bash
swift tools/image_ocr.swift image.png
```

适用场景：聊天截图、图片中的文字、视频关键帧文字等；纯技术兜底能力，不依赖第三方服务。

## 5. vchat 已有媒体能力

- 图片/文件/视频附件：`vchat files <聊天> -k image|video|file`、`--export` 解密导出；
- 语音消息：`vchat voice-ls`、`vchat voice-transcribe`（需 whisper 等依赖）；
- 朋友圈：`vchat sns-ls`、`vchat sns-search`、`vchat sns-images`；
- 公众号：`vchat biz-ls`、`vchat biz-accounts`、`vchat biz-search`、`vchat biz-articles`、`vchat biz-info`；
- 视频号关注/直播：`vchat finder`、`vchat finder-lives`，以及本仓库的 `tools/finder_extract.py` 卡片提取。
