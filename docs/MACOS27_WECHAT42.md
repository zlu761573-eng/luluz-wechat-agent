# macOS 27 + 微信 4.2.x 隔离副本密钥方案

> 适用：macOS 27.x（arm64）、微信 4.2.1 App Store 官方签名、vchat 2.1.0。
> 目标：不修改 `/Applications/WeChat.app`，拿到本机数据库 SQLCipher 密钥并解密 20 个库，同时让图片 V2 解密可用。

## 为什么不能直接跑 `sudo vchat setup`

1. 旧流程会对 `/Applications/WeChat.app` 执行 `codesign --force --deep --sign -`。
   微信 4.1.15 / 4.2.x 内置 `Contents/Frameworks/ld/libwxld.dylib`，会校验主程序与 dylib 的 TeamIdentifier；ad-hoc 改签名后 TeamIdentifier 丢失，校验失败导致微信很快退出（打不开）。
2. 不改官方微信签名时，官方微信启用 Hardened Runtime，macOS 27 内核会拒绝 `task_for_pid`、Frida、lldb 以及管理员 `debugserver` 附加，无法读取进程内存。

所以：**在 macOS 27 + 微信 4.2.x 上不要运行 `sudo vchat setup`，也不要用 codesign 改官方微信。**

## 方案总览

- 复制一份微信副本 `~/.vchat/setup/wechat-copy/WeChat.app`；
- 副本去掉 Hardened Runtime、去掉受限的 `com.apple.developer.team-identifier` entitlement，ad-hoc 签名（`flags=0x2(adhoc)`）；
- 临时停用容器里的 Magicdy 热更新目录，让副本加载 app 内自带的 `Resources/wechat.dylib`；
- 用 `tools/capture_keys.py`（lldb 在 `CCKeyDerivationPBKDF` 下断点）抓取 `pwd/salt/rounds/prf`；
- 用 `tools/derive_keys.py` 派生并用 vchat 的 `quick_verify_key` 校验，写入 `~/.vchat/data/keys.json`；
- `vchat decrypt` 解密所有库，`vchat doctor` 验证；
- 图片密钥用 `uin + 清理后的 wxid` 派生，写入 `~/.vchat/data/config.json`。

## 详细步骤

### 1. 安装

```bash
git clone https://github.com/zlu761573-eng/luluz-wechat-agent.git
cd luluz-wechat-agent
bash install.sh
```

依赖：`cryptography`、`zstandard`；本机使用独立 venv（见 `install.sh`）。

### 2. 复制隔离副本

```bash
mkdir -p ~/.vchat/setup/wechat-copy
ditto /Applications/WeChat.app ~/.vchat/setup/wechat-copy/WeChat.app
```

### 3. 提取并修改副本的主 app entitlements

从副本提取主 app entitlements，删除 `com.apple.developer.team-identifier`，其余（沙盒、application-identifier、application-groups 等）保留，保存为 `~/.vchat/setup/wechat-copy/ent_main.plist`。

```bash
codesign -d --entitlements :- ~/.vchat/setup/wechat-copy/WeChat.app > /tmp/wechat_ent.txt
# 用 plist 工具/Python 把 ent_main.plist 里的 com.apple.developer.team-identifier 去掉
```

对副本主 app 做 **不带 Hardened Runtime** 的 ad-hoc 签名：

```bash
codesign --force --sign - \
  --entitlements ~/.vchat/setup/wechat-copy/ent_main.plist \
  ~/.vchat/setup/wechat-copy/WeChat.app
codesign -dv --verbose=4 ~/.vchat/setup/wechat-copy/WeChat.app 2>&1 | grep flags
# 期望：flags=0x2(adhoc)
```

### 4. 临时停用 Magicdy 热更新

```bash
BASE="$HOME/Library/Containers/com.tencent.xinWeChat/Data/Documents"
mv "$BASE/app_data/magicdy" "$BASE/app_data/magicdy.vchat-bak"
mv "$BASE/app_data/xplugin/plugins/Magicdy" "$BASE/app_data/xplugin/plugins/Magicdy.vchat-bak"
```

这样副本会加载 `WeChat.app/Contents/Resources/wechat.dylib`，绕过热更新 dylib 的 TeamIdentifier 校验。

### 5. 用 lldb 启动副本并抓 PBKDF2

先退出官方微信，再以 lldb 从副本主程序入口启动（不是 attach 到已启动进程）：

```bash
lldb -b \
  -o "target create $HOME/.vchat/setup/wechat-copy/WeChat.app/Contents/MacOS/WeChat" \
  -o "command script import $PWD/tools/capture_keys.py" \
  -o "script capture_keys.run()" \
  -o quit
```

- 副本停在登录入口「进入微信」时，把副本窗口激活后按回车/点「进入微信」触发开库；
- 成功时 `~/.vchat/setup/capture.jsonl` 会记录 PBKDF2 调用（`prf=5 rounds=256000 pwd=32B salt=16B`）；
- 调试器安静后自动脱离。

```bash
~/.local/bin/python3 tools/derive_keys.py
~/.local/bin/vchat decrypt
~/.local/bin/vchat doctor
~/.local/bin/vchat ls 20
```

`derive_keys.py` 会按各库文件头 salt 配对，PBKDF2 派生并验证；通过后写入 `~/.vchat/data/keys.json`。

### 6. 图片密钥（V2 图片 .dat）

图片 V2 key 可以通过 `uin + 清理后的 wxid` 派生，不需要扫内存：

```text
aes_key_ascii = MD5(str(uin) + cleaned_wxid).hexdigest()[:16]   # 16 个 ASCII 字符
xor_key       = uin & 0xFF
image_aes_key = aes_key_ascii.encode('ascii').hex()             # 32 个 hex 字符
```

- `uin`：容器 `Documents/app_data/net/kvcomm/` 文件名里的 `uin_` 前缀数字；
- `cleaned_wxid`：账号目录名的前半段（去掉 `_xxxx` 后缀）；可用 `md5(cleaned_wxid)` 对照 `xwechat_files/all_users/login/<uin>/key_info.db` 的 `user_name_md5` 验证；
- 用真实 V2 `.dat` 的 `[0xF:0x1F]` 做 AES-128-ECB 校验（解出 JPEG/PNG/GIF/WebP/wxgf magic 即对）；
- 写入 `~/.vchat/data/config.json`：`image_aes_key`（32 hex）、`image_xor_key`、`db_dir`、`_image_key_sample`。

```bash
vchat files "某个有图片的群" -k image -n 5
vchat files "某个有图片的群" --export -k image -n 3 -o ~/Desktop/wx-img
```

### 7. 收尾恢复官方微信

```bash
pkill -f "wechat-copy/" 2>/dev/null
BASE="$HOME/Library/Containers/com.tencent.xinWeChat/Data/Documents"
mv "$BASE/app_data/magicdy.vchat-bak" "$BASE/app_data/magicdy"
mv "$BASE/app_data/xplugin/plugins/Magicdy.vchat-bak" "$BASE/app_data/xplugin/plugins/Magicdy"
open -a /Applications/WeChat.app
```

确认官方签名：

```bash
codesign -dv --verbose=4 /Applications/WeChat.app 2>&1 | grep -E "TeamIdentifier|Authority"
```

## 注意事项

- 不要修改 `/Applications/WeChat.app`，不要关闭 SIP；
- 不要对微信容器目录使用通配删除；清理只处理自己创建的临时文件；
- 隔离副本 `~/.vchat/setup/wechat-copy/WeChat.app` 保留可用于以后重新抓密钥；不需要时可删除；
- 密钥文件 `~/.vchat/data/keys.json`、`config.json` 和 `decrypted/` 包含本地敏感数据，不要提交到 Git 或外发；
- 微信升级/重新登录后密钥可能变化，重复第 2–6 步即可。
