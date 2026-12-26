#!/usr/bin/env python3
"""从已解密的微信消息库提取「视频号」分享卡片（finderFeed）。

用法：
  finder_extract.py list [-n 20] [关键词]
  finder_extract.py stats
  finder_extract.py show <序号|objectId>
  finder_extract.py download <序号|objectId> -o <目录>

说明：
- 只读取 ~/.vchat/data/decrypted/message/message_0.db 副本，不改微信。
- 卡片里的视频 CDN URL 带临时 token，过期后会返回 token not exist；需要新鲜卡片/链接。
- 不同卡的 <desc> 是发布文案；更长的逐字稿可后续用本地 Whisper 对视频音频转写。
"""
import argparse, collections, datetime, hashlib, json, os, re, sqlite3, subprocess, sys, urllib.request, urllib.error
from pathlib import Path
import xml.etree.ElementTree as ET

VCHAT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VCHAT_DIR))
from vchat_core import _compat as m  # noqa: E402

DATA_DIR = Path(os.environ.get("VCHAT_DATA_DIR") or os.environ.get("WECHAT_DECRYPT_PATH") or (Path.home() / ".vchat/data")).expanduser()
DB = DATA_DIR / "decrypted/message/message_0.db"


def _chat_names():
    try:
        names = m.get_contact_names() or {}
    except Exception:
        names = {}
    by_hash = {}
    for u, n in names.items():
        if u:
            by_hash[hashlib.md5(u.encode()).hexdigest()] = n
    return names, by_hash


def load_cards():
    if not DB.exists():
        sys.exit(f"找不到解密消息库：{DB}（先运行 vchat decrypt）")
    names, by_hash = _chat_names()
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    tabs = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'")]
    cards = []
    for t in tabs:
        try:
            rows = con.execute(f'SELECT rowid, local_type, create_time, message_content, WCDB_CT_message_content, source FROM "{t}"').fetchall()
        except Exception:
            continue
        h = t[4:] if t.startswith("Msg_") else t
        chat = by_hash.get(h, t)
        for rowid, lt, ct, mc, wct, src in rows:
            if not mc:
                continue
            try:
                txt = m._decompress_content(mc, wct) or ""
            except Exception:
                continue
            if "<finderFeed" not in txt:
                continue
            s = txt.find("<?xml")
            if s < 0:
                s = txt.find("<msg")
            if s < 0:
                continue
            e = txt.rfind("</msg>")
            xml = txt[s:e + 6] if e > s else txt[s:]
            try:
                root = ET.fromstring(xml)
            except Exception:
                continue
            ff = root.find(".//finderFeed")
            if ff is None:
                continue
            def g(tag):
                el = ff.find(tag)
                return (el.text or "").strip() if el is not None and el.text else ""
            media = ff.find(".//mediaList/media")
            md = {}
            if media is not None:
                for tag in ("title", "url", "mediaType", "thumbUrl", "coverUrl", "width", "height", "videoPlayDuration"):
                    el = media.find(tag)
                    md[tag] = (el.text or "").strip() if el is not None and el.text else ""
            # 有些卡片 title 是占位文字，desc 才是发布文案
            caption = g("desc") or md.get("title") or g("title") or ""
            cards.append({
                "objectId": g("objectId"), "objectNonceId": g("objectNonceId"),
                "nickname": g("nickname"), "username": g("username"),
                "desc": caption, "title": g("title"), "avatar": g("avatar"),
                "duration": int(md.get("videoPlayDuration") or 0),
                "width": md.get("width"), "height": md.get("height"),
                "video_url": md.get("url"), "thumb_url": md.get("thumbUrl"),
                "cover_url": md.get("coverUrl"), "mediaType": md.get("mediaType"),
                "time": int(ct or 0), "chat": chat, "table": t, "rowid": rowid,
            })
    con.close()
    cards.sort(key=lambda x: -x["time"])
    return cards


def find_card(cards, key):
    if key.isdigit() and 1 <= int(key) <= len(cards):
        return cards[int(key) - 1]
    for c in cards:
        if c["objectId"] == key:
            return c
    sys.exit(f"找不到卡片：{key}")


def cmd_list(args):
    cards = load_cards()
    if args.keyword:
        kw = args.keyword.casefold()
        cards = [c for c in cards if kw in (c["desc"] + " " + c["nickname"] + " " + c["chat"]).casefold()]
    for i, c in enumerate(cards[:args.n], 1):
        ts = datetime.datetime.fromtimestamp(c["time"]).strftime("%m-%d %H:%M")
        cap = c["desc"].replace("\n", " ")[:100]
        print(f"[{i}] {ts} {c['nickname']} | {c['duration']}s | {c['chat']}\n    {cap}")
    print(f"\n共 {len(cards)} 条（当前显示 {min(args.n, len(cards))} 条）")


def cmd_stats(args):
    cards = load_cards()
    print(f"视频号卡片总数：{len(cards)}")
    if not cards:
        return
    print("时间范围：{} -> {}".format(
        datetime.datetime.fromtimestamp(min(c['time'] for c in cards)).strftime('%Y-%m-%d %H:%M'),
        datetime.datetime.fromtimestamp(max(c['time'] for c in cards)).strftime('%Y-%m-%d %H:%M')))
    print("账号数：", len({c['nickname'] for c in cards}))
    print("分享最多的账号：")
    for n, cnt in collections.Counter(c['nickname'] for c in cards).most_common(10):
        print(f"  {cnt:3d}  {n}")
    print("分享最多的会话：")
    for n, cnt in collections.Counter(c['chat'] for c in cards).most_common(5):
        print(f"  {cnt:3d}  {n}")
    durs = [c['duration'] for c in cards if c['duration']]
    if durs:
        print(f"时长：共 {sum(durs)/3600:.1f} 小时，中位数 {sorted(durs)[len(durs)//2]} 秒，最长 {max(durs)} 秒")
    tags = collections.Counter(tag for c in cards for tag in re.findall(r'#[^\s#@]+', c['desc']))
    print("高频话题标签：")
    for n, cnt in tags.most_common(15):
        print(f"  {cnt:3d}  {n}")


def cmd_show(args):
    cards = load_cards()
    c = find_card(cards, args.key)
    out = dict(c)
    out["time_iso"] = datetime.datetime.fromtimestamp(c["time"]).strftime("%Y-%m-%d %H:%M:%S")
    out["video_url"] = c["video_url"]  # 可能含临时 token，本地查看
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_download(args):
    cards = load_cards()
    c = find_card(cards, args.key)
    outdir = Path(args.output or ".").expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[^\w\u4e00-\u9fff.-]+', '_', c["nickname"] or "finder")[:40]
    stamp = datetime.datetime.fromtimestamp(c["time"]).strftime("%Y%m%d_%H%M%S")
    base = outdir / f"{stamp}_{safe}_{(c['objectId'] or 'card')[-12:]}"
    meta = base.with_suffix(".json")
    meta.write_text(json.dumps(c, ensure_ascii=False, indent=2))
    print("元数据：", meta)
    if not c["video_url"]:
        print("该卡片没有视频 URL")
        return 1
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) MicroMessenger/7.0.20"
    req = urllib.request.Request(c["video_url"], headers={"User-Agent": ua, "Referer": "https://channels.weixin.qq.com/"})
    video_path = base.with_suffix(".mp4")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
            ct = resp.headers.get("Content-Type", "")
        if len(data) < 1024 or "text" in ct.lower():
            print("下载返回异常（可能 token 已过期）：", ct, len(data), data[:120])
            return 2
        video_path.write_bytes(data)
        print("视频已保存：", video_path, len(data), "bytes")
    except urllib.error.HTTPError as e:
        body = e.read(300).decode("utf-8", "replace")
        print("下载失败：HTTP", e.code, "X-retmsg:", e.headers.get("X-retmsg"), body[:120])
        return 2
    except Exception as e:
        print("下载失败：", e)
        return 2
    return 0


def main():
    ap = argparse.ArgumentParser(description="提取本地微信视频号分享卡片")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("-n", type=int, default=20); p.add_argument("keyword", nargs="?"); p.set_defaults(func=cmd_list)
    p = sub.add_parser("stats"); p.set_defaults(func=cmd_stats)
    p = sub.add_parser("show"); p.add_argument("key"); p.set_defaults(func=cmd_show)
    p = sub.add_parser("download"); p.add_argument("key"); p.add_argument("-o", "--output", default="."); p.set_defaults(func=cmd_download)
    args = ap.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
