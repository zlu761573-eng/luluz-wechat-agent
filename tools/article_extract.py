#!/usr/bin/env python3
"""提取微信公众号文章链接的标题、作者和正文文本（公开文章页面）。

用法：
  python3 tools/article_extract.py "https://mp.weixin.qq.com/s/..." [--json] [-o out.md]

说明：
- 读取公开文章页面，不依赖微信数据库，也不需要登录；
- 某些文章可能触发微信验证/防盗链，若失败可在浏览器打开后复制正文或使用浏览器自动化；
- 若文章链接来自微信聊天，可先用 vchat 找到消息里的 URL，再交给本脚本。
"""
import argparse, html, json, re, sys, urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.title = ""
        self._in_title = False
        self._in_content = 0
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key and a.get("content") is not None:
                self.meta[key.lower()] = a.get("content")
        elif tag == "title":
            self._in_title = True
        elif tag == "div" and a.get("id") == "js_content":
            self._in_content += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3", "section") and self._in_content:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "div" and self._in_content:
            self._in_content -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_content:
            self._buf.append(data)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://mp.weixin.qq.com/"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, "replace")


def main():
    ap = argparse.ArgumentParser(description="提取微信公众号文章正文")
    ap.add_argument("url")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args()

    try:
        page = fetch(args.url)
    except Exception as e:
        sys.exit(f"抓取失败：{e}")

    p = _Meta()
    p.feed(page)
    title = (p.meta.get("og:title") or p.title or "").strip()
    author = (p.meta.get("author") or p.meta.get("og:article:author") or "").strip()
    desc = (p.meta.get("og:description") or p.meta.get("description") or "").strip()
    body = html.unescape("".join(p._buf))
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    data = {"url": args.url, "title": title, "author": author, "description": desc, "content": body}

    if args.output:
        out = Path(args.output).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".json":
            out.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            out.write_text(f"# {title}\n\n> URL: {args.url}\n\n{body}\n")
        print(f"已保存：{out}")
    elif args.as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"标题：{title}\n作者：{author}\n\n{body}")


if __name__ == "__main__":
    main()
