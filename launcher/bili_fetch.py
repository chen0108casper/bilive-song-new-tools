#!/usr/bin/env python3
"""B 站视频：只下载指定时间段（不下载整片）

工作方式：先用 yt-dlp 下 8MB 左右的纯音频，本地定位时间点，再按时间段
只抓取对应的视频帧 —— 一场几小时的直播只需要下真正要的那几段。

用法:
    # 1) 只取音频（用于本地检测/转写，最快）
    python bili_fetch.py "https://www.bilibili.com/video/BVxxxx" --audio-only -o D:\\a.m4a

    # 2) 按时间段下载（可重复 --range，格式 时:分:秒-时:分:秒）
    python bili_fetch.py "URL" --range 00:06:20-00:08:10 --range 00:13:00-00:15:30

    # 3) 从文件读时间段（每行一个，支持 # 注释）
    python bili_fetch.py "URL" --ranges-file ranges.txt -o output\\分P名

    # 附：下载完顺便转写 + 匹配歌名
    python bili_fetch.py "URL" --ranges-file ranges.txt --recognize
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
REPO = os.path.join(WS, "bilive-song-tools")
if REPO not in sys.path:
    sys.path.insert(0, REPO)

FFMPEG_BIN = r"D:\FFMPEG\ffmpeg-8.1.2-full_build\bin"


def fmt(sec: float) -> str:
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = int(sec % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def parse_time(t: str) -> float:
    parts = [p for p in t.strip().split(":") if p != ""]
    parts = [float(p) for p in parts]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    h, m, s = parts[-3], parts[-2], parts[-1]
    return h * 3600 + m * 60 + s


def run(cmd, log_path=None):
    """跑子进程；沙箱下用文件重定向而不是管道"""
    if log_path:
        with open(log_path, "w", encoding="utf-8", errors="replace") as f:
            p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
        return p.returncode
    p = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p.returncode


def ytdlp(*args, log=None):
    return run([sys.executable, "-m", "yt_dlp", "--no-warnings", *args], log_path=log)


def get_info(url: str) -> dict:
    p = subprocess.run(
        [sys.executable, "-m", "yt_dlp", "--no-warnings", "--skip-download",
         "--dump-single-json", url],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return json.loads(p.stdout.decode("utf-8", "replace"))


def download_audio(url: str, out_path: str) -> str:
    base = out_path
    if base.lower().endswith(".m4a"):
        base = base[:-4]
    ytdlp("-f", "ba/b", "-o", base + ".%(ext)s", url, log=os.path.join(WS, ".tmp", "dl_audio.log"))
    for ext in (".m4a", ".mp4", ".webm", ".mp3", ".aac"):
        if os.path.exists(base + ext):
            return base + ext
    raise RuntimeError("音频下载失败")


def download_section(url: str, start: float, end: float, out_path: str,
                     precise: bool = True) -> bool:
    sec = f"*{fmt(start)}-{fmt(end)}"
    args = ["-f", "bv*+ba/b", "--merge-output-format", "mp4",
            "--download-sections", sec,
            "--ffmpeg-location", FFMPEG_BIN,
            "-o", out_path, url]
    if precise:
        args.insert(0, "--force-keyframes-at-cuts")
    log = os.path.join(WS, ".tmp", f"dl_{int(start)}.log")
    return ytdlp(*args, log=log) == 0 and os.path.exists(out_path)


def recognize_clip(path: str, cfg) -> str:
    from v12.recognizer import LyricsRecognizer
    rc = dict(cfg.recognizer_config)
    rc["model_dir"] = os.path.join(WS, ".models", "faster-whisper-large-v3-turbo")
    return LyricsRecognizer(rc).recognize_single(path)


def main() -> int:
    ap = argparse.ArgumentParser(description="B站视频按时间段下载")
    ap.add_argument("url")
    ap.add_argument("-o", "--out", default=None, help="输出目录或音频文件路径")
    ap.add_argument("--audio-only", action="store_true", help="只下载音频")
    ap.add_argument("--range", dest="ranges", action="append", default=[],
                    help="时间段 时:分:秒-时:分:秒，可重复")
    ap.add_argument("--ranges-file", default=None, help="时间段文件")
    ap.add_argument("--no-precise", action="store_true",
                    help="不做关键帧精确切割（更快，切点可能提前几秒）")
    ap.add_argument("--recognize", action="store_true", help="下载后转写并匹配歌名")
    ap.add_argument("--name-suffix", default=None,
                    help='文件名后缀（默认读 config.yaml 的 naming.cover_suffix；传 "" 可关闭）')
    args = ap.parse_args()

    os.makedirs(os.path.join(WS, ".tmp"), exist_ok=True)

    info = get_info(args.url)
    title = info.get("title", "video")
    dur = info.get("duration") or 0
    print(f"标题: {title}")
    print(f"时长: {fmt(dur)}   清晰度: {info.get('format_note') or info.get('resolution') or '?'}")

    if args.audio_only:
        out = args.out or os.path.join(WS, ".tmp", "audio.m4a")
        p = download_audio(args.url, out)
        print(f"音频: {p}  ({os.path.getsize(p)/1e6:.1f}MB)")
        return 0

    ranges = []
    for r in args.ranges:
        a, b = r.split("-", 1)
        ranges.append((parse_time(a), parse_time(b)))
    if args.ranges_file:
        with open(args.ranges_file, encoding="utf-8-sig") as f:
            for line in f:
                line = line.split("#")[0].strip()
                if not line:
                    continue
                a, b = re.split(r"\s*[-~]\s*", line, maxsplit=1)
                ranges.append((parse_time(a), parse_time(b)))
    if not ranges:
        ap.error("需要 --range 或 --ranges-file（或用 --audio-only）")

    out_dir = args.out or os.path.join(WS, "output", re.sub(r"[\\/:*?\"<>|]", "_", title))
    os.makedirs(out_dir, exist_ok=True)

    # 命名后缀：默认取配置文件里的翻唱署名
    suffix = args.name_suffix
    if suffix is None:
        try:
            from v12.config import Config as _Cfg
            _c = _Cfg.load(os.path.join(WS, "config.yaml"))
            suffix = _c.get("naming", "cover_suffix", default="") or ""
        except Exception:
            suffix = ""

    cfg = None
    if args.recognize:
        from v12.config import Config
        cfg = Config.load(os.path.join(WS, "config.yaml"))

    total = 0.0
    made = []
    for i, (s, e) in enumerate(ranges, 1):
        base = f"part{i:02d}_{fmt(s).replace(':', '-')}_{int(e-s)}s"
        name = f"{base}{suffix}.mp4" if suffix else f"{base}.mp4"
        path = os.path.join(out_dir, name)
        print(f"[{i}/{len(ranges)}] {fmt(s)} - {fmt(e)} ({e-s:.0f}s) -> {name}", flush=True)
        ok = download_section(args.url, s, e, path,
                             precise=not args.no_precise)
        if ok:
            total += e - s
            made.append(path)
        else:
            print(f"    失败，日志: {os.path.join(WS, '.tmp', f'dl_{int(s)}.log')}")

    print(f"\n完成 {len(made)}/{len(ranges)} 段，合计 {total/60:.1f} 分钟，"
          f"输出目录: {out_dir}")

    if cfg is not None and made:
        from v12.matcher import LyricsMatcher
        matcher = LyricsMatcher(cfg.matcher_config)
        print("\n=== 转写 + 识曲 ===")
        results = []
        for p in made:
            try:
                text = recognize_clip(p, cfg)
            except Exception as ex:
                print(f"  {os.path.basename(p)} 转写失败: {type(ex).__name__}: {ex}")
                continue
            print(f"  {os.path.basename(p)}: {text[:60]}")
            results.append({"file": os.path.basename(p), "lyrics": text})
        if results:
            matched = matcher.match(results)
            for m in matched:
                if m["matched"]:
                    new = f"{m['title']} - {m['artist']}_{m['original_file']}"
                    os.replace(os.path.join(out_dir, m["original_file"]),
                               os.path.join(out_dir, new))
                    print(f"  -> {new}  ({m['score']:.3f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
