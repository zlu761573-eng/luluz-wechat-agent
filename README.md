# luluz的微信agent

本地微信数据 CLI / Agent 技术工具：在本人 Mac 上查询、解密、导出微信本地数据，并从微信卡片提取视频号、公众号、图片、语音、视频等媒体内容。

基于开源 `vchat 2.1.0`（MIT）整理维护，已加入本机在 macOS 27 + 微信 4.2.x 上跑通的密钥捕获方案、视频号卡片解析、公众号正文提取、音视频转写与图片 OCR 工具。所有处理都在本机完成，不上传任何数据。

> ⚠️ **用途与安全须知（务必先读）**
>
> - **仅供个人学习研究，只能处理你自己拥有合法访问权的微信数据。** 严禁用于他人微信、商业批量采集、监控他人。
> - 本项目包含两种取密钥思路：
>   1. 传统 `vchat setup` / `key`：可能给微信改签名、注入 Frida、重启微信，**在微信 4.2.x / macOS 27 上可能导致微信打不开**，不要直接在有重要数据的官方微信上试。
>   2. 本仓库新增的 **隔离副本方案**（`docs/MACOS27_WECHAT42.md`）：复制一份微信副本，不修改 `/Applications/WeChat.app`，适合 macOS 27 + 微信 4.2.x。
> - 导出文件、解密数据库、密钥文件可能包含聊天正文、微信 ID、密钥/token 等敏感信息；**不要提交到 Git，也不要发给别人**。
> - 微信、WeChat、SQLCipher、WCDB 等名称归各自持有人所有，本项目与腾讯无关联、未获授权。

---

## 包含什么

| 模块 | 入口 | 说明 |
| --- | --- | --- |
| vchat CLI | `vchat` | 60+ 子命令：聊天、联系人、群、朋友圈、公众号文章、视频号关注、语音、图片、文件等 |
| macOS 27 / 微信 4.2 密钥捕获 | `tools/capture_keys.py`、`tools/derive_keys.py` | 用 lldb 在隔离副本上抓 `CCKeyDerivationPBKDF` 参数并派生各库密钥；不改官方微信 |
| 视频号卡片提取 | `tools/finder_extract.py` | 从解密消息库读取 `finderFeed` 卡片：账号、文案、时长、封面、视频地址；支持统计与尝试下载 |
| 公众号正文提取 | `tools/article_extract.py` | 抓取公开公众号文章链接的标题、作者、正文 |
| 音视频本地转写 | `tools/media_transcribe.py` | `ffmpeg + mlx-whisper` 本地转写语音/视频（不依赖画面，遮挡不影响） |
| 图片文字识别 | `tools/image_ocr.swift` | macOS Vision 本地 OCR，识别图片/截图文字，不上传 |
| 公众号/朋友圈/视频号查询 | `vchat biz-*` / `sns-*` / `finder` | 读取本地已订阅公众号文章、朋友圈、视频号关注/直播数据 |

详细文档：

- [macOS 27 / 微信 4.2 隔离副本密钥方案](docs/MACOS27_WECHAT42.md)
- [视频号 / 公众号 / 图片 / 视频技术能力](docs/FINDER_MEDIA.md)

---

## 让 AI 帮你安装（推荐）

把下面这句话贴给你的 AI Agent（Codex / Claude Code / ZCode 等）：

> 帮我安装 https://github.com/zlu761573-eng/luluz-wechat-agent 这个微信 CLI（vchat）：clone 仓库 → `bash install.sh` → 运行 `~/.local/bin/vchat --version` 确认安装。如果我的环境是 macOS 27 + 微信 4.2.x，请先读 `docs/MACOS27_WECHAT42.md` 再操作，不要直接运行 `sudo vchat setup`；否则按 README 运行 `sudo vchat setup`。完成后跑 `vchat doctor` 和 `vchat ls 20` 告诉我结果。

或者手动一行安装：

```bash
git clone https://github.com/zlu761573-eng/luluz-wechat-agent.git && cd luluz-wechat-agent && bash install.sh && ~/.local/bin/vchat --version
```

只安装 CLI 本身不需要 sudo、也不需要微信；要解密/查询本地聊天数据时再按下面的版本说明操作。

## 安装

需要 macOS（Apple Silicon / Intel 均可）、git、Python 3.9+。安装本身无需 sudo。

```bash
git clone https://github.com/zlu761573-eng/luluz-wechat-agent.git
cd luluz-wechat-agent
bash install.sh
~/.local/bin/vchat --version
```

`install.sh` 会：

1. 在 `~/.local/share/vchat/venv` 创建独立虚拟环境，安装 `cryptography`、`zstandard`，并尽量安装 `frida`；
2. 写入 `~/.local/bin/vchat` 启动器；
3. 在 macOS 上尝试编译 `vchat_native` 原生扫描器；
4. 检测已有解密数据目录。

### 可选：音视频转写依赖

```bash
~/.local/share/vchat/venv/bin/python -m pip install mlx-whisper imageio-ffmpeg
# 系统没有 ffmpeg 时把 imageio-ffmpeg 自带二进制软链到 PATH
ln -sf "$(~/.local/share/vchat/venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" ~/.local/bin/ffmpeg
```

---

## 首次解密（先看你的微信版本）

### 如果你是 macOS 27 + 微信 4.2.x

**不要运行 `sudo vchat setup`**（它会改官方微信签名，微信 4.2 的自检会拒绝启动）。

请按 [docs/MACOS27_WECHAT42.md](docs/MACOS27_WECHAT42.md) 操作：复制隔离副本 → 去掉 Hardened Runtime 签名 → 临时停用 Magicdy 热更新 → 用 `tools/capture_keys.py` + `tools/derive_keys.py` 抓取密钥 → `vchat decrypt`。

### 如果你使用较旧的微信版本

可以按传统方式：

```bash
sudo vchat setup
vchat doctor
vchat ls 20
```

---

## 日常查询命令

```bash
vchat doctor                          # 检查本地解密数据是否齐全
vchat ls 20                           # 最近 20 个会话
vchat history "某群" -n 200            # 某会话最近 200 条
vchat search "关键词" --fast           # 全库搜索
vchat export "某人" --md               # 导出 markdown
vchat contacts "名字"                  # 查找联系人/群
vchat sns-ls 20                       # 朋友圈最近 20 条
vchat biz-ls 20                       # 公众号文章最新 20 条
vchat finder                          # 关注的视频号
vchat files "某群" -k image -n 20      # 列出聊天图片
vchat files "某群" --export -k image -o ~/Desktop/wx-img  # 解密导出图片
vchat --json ls 20                    # JSON 输出，供 AI / 脚本使用
vchat --help                          # 全部子命令
```

---

## 视频号 / 公众号 / 图片 / 视频工具

```bash
# 视频号卡片：列表、统计、查看、下载尝试
python3 tools/finder_extract.py list -n 20
python3 tools/finder_extract.py stats
python3 tools/finder_extract.py show 1
python3 tools/finder_extract.py download 1 -o ~/Desktop/finder

# 公众号文章链接正文
python3 tools/article_extract.py "https://mp.weixin.qq.com/s/..." --json

# 音视频本地 Whisper 转写
python3 tools/media_transcribe.py video.mp4 -o transcript.txt

# 图片 OCR（macOS Vision）
swift tools/image_ocr.swift image.png
```

说明：视频号 CDN URL 带短期 token，过期会返回 `token not exist!`；请转发后尽快提取。更多细节见 [docs/FINDER_MEDIA.md](docs/FINDER_MEDIA.md)。

---

## 测试

```bash
python3 -m unittest discover -s tests -v
```

---

## 数据与隐私

- 默认数据目录：`~/.vchat/data/`（`keys.json`、`config.json`、`decrypted/` 等），已在 `.gitignore` 排除；
- 仓库内不包含任何聊天记录、数据库、密钥或 token；请勿把这些本地数据提交到 GitHub；
- 仅用于合法授权数据的个人学习研究；与腾讯无关联或授权，不承诺无账号风控。
