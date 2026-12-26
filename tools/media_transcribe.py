#!/usr/bin/env python3
"""本地音视频转写：ffmpeg 提取音频 + mlx-whisper（完全离线，用于视频/语音内容理解）。

用法：
  python3 tools/media_transcribe.py <音频或视频文件> [-o out.txt|out.json] [--model MODEL] [--language zh]

依赖（可选）：
  python -m pip install mlx-whisper imageio-ffmpeg
  # 系统没有 ffmpeg 时可把 imageio-ffmpeg 自带 ffmpeg 软链到 ~/.local/bin/ffmpeg
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description="本地音视频转写（ffmpeg + mlx-whisper）")
    ap.add_argument("input", help="音频/视频文件路径")
    ap.add_argument("-o", "--output", default=None, help="输出 .txt 或 .json（不指定则打印）")
    ap.add_argument("--model", default=os.environ.get("WHISPER_MODEL", "mlx-community/whisper-small-mlx"))
    ap.add_argument("--language", default=os.environ.get("WHISPER_LANGUAGE", "zh"))
    args = ap.parse_args()

    src = Path(args.input).expanduser().resolve()
    if not src.is_file():
        sys.exit(f"找不到文件：{src}")
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        sys.exit("找不到 ffmpeg；请安装 imageio-ffmpeg 或 ffmpeg")
    try:
        import mlx_whisper
    except Exception as e:
        sys.exit(f"需要 mlx-whisper：python -m pip install mlx-whisper imageio-ffmpeg（{e}）")

    with tempfile.TemporaryDirectory(prefix="media-transcribe-") as td:
        wav = Path(td) / "audio.wav"
        r = subprocess.run([ffmpeg, "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("ffmpeg 提取音频失败：" + (r.stderr or "")[-500:])
        result = mlx_whisper.transcribe(str(wav), path_or_hf_repo=args.model,
                                        language=args.language or None)
    text = (result.get("text") or "").strip()
    segments = [{"start": s.get("start"), "end": s.get("end"), "text": s.get("text", "").strip()}
                for s in result.get("segments", [])]
    payload = {"input": str(src), "model": args.model, "language": args.language,
               "text": text, "segments": segments}
    if args.output:
        out = Path(args.output).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".json":
            out.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            out.write_text(text + "\n")
        print(f"已保存：{out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
