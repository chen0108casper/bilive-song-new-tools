#!/usr/bin/env python3
"""bilive-song-tools 只切片模式（跳过 Whisper 识曲）

用法示例:
    python cut.py "D:\\录播\\2026-11-28.flv"
    python cut.py video1.flv video2.mp4 -o "D:\\切片"
    python cut.py video.flv --dry-run                  # 只看检测结果，不切
    python cut.py video.flv --min-duration 20 --threshold 0.45
    python cut.py video.flv --precise                  # 全部重编码，帧精确
    python cut.py video.flv --no-auto                  # 只流复制，不纠偏（最快）
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
REPO = os.path.join(WS, "bilive-song-tools")

if REPO not in sys.path:
    sys.path.insert(0, REPO)

from v12.config import Config                       # noqa: E402
from v12.extractor import SingingExtractor, find_executable  # noqa: E402


def fmt(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def pick_config(explicit: str = None) -> str:
    if explicit:
        return explicit
    for cand in (os.path.join(WS, "config.yaml"), os.path.join(REPO, "config.yaml")):
        if os.path.exists(cand):
            return cand
    raise SystemExit("找不到 config.yaml，请用 --config 指定")


def extract_wav(ffmpeg: str, video: str, wav: str, sr: int) -> bool:
    if os.path.exists(wav):
        return True
    cmd = [ffmpeg, "-y", "-v", "error", "-i", video,
           "-vn", "-acodec", "pcm_s16le", "-ar", str(sr), "-ac", "1", wav]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(f"  音频提取失败: {r.stderr.strip()[:300]}")
        return False
    return True


def probe_duration(ffprobe: str, path: str) -> float:
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        return float(r.stdout.strip())
    except Exception:
        return -1.0


def cut_copy(ffmpeg: str, video: str, start: float, dur: float, out: str) -> bool:
    """流复制切片：极快，但切点会被拉齐到关键帧"""
    cmd = [ffmpeg, "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", video,
           "-t", f"{dur:.3f}", "-c", "copy", "-movflags", "+faststart",
           "-avoid_negative_ts", "make_zero", out]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=3600)
    if r.returncode != 0:
        print(f"    流复制失败: {r.stderr.strip()[:200]}")
        return False
    return True


def cut_encode(ffmpeg: str, video: str, start: float, dur: float, out: str) -> bool:
    """重编码切片：帧精确，慢（1080p 大概每首歌几十秒到几分钟）"""
    cmd = [ffmpeg, "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", video,
           "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=7200)
    if r.returncode != 0:
        print(f"    重编码失败: {r.stderr.strip()[:200]}")
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="自动切割直播录播里的唱歌片段")
    ap.add_argument("videos", nargs="+", help="录播文件（flv/mp4/mkv/ts...）")
    ap.add_argument("-o", "--out", default=os.path.join(WS, "output"),
                    help="输出根目录（默认 工作区/output）")
    ap.add_argument("--config", default=None, help="config.yaml 路径")
    ap.add_argument("--dry-run", action="store_true", help="只打印检测结果，不切割")
    ap.add_argument("--precise", action="store_true", help="全部重编码，帧精确（慢）")
    ap.add_argument("--no-auto", action="store_true",
                    help="关闭自动纠偏：只流复制，切点可能偏前")
    ap.add_argument("--tolerance", type=float, default=2.5,
                    help="流复制后时长偏差超过该秒数则对该段重编码（默认 2.5）")
    ap.add_argument("--keep-wav", action="store_true", help="保留中间 wav")
    ap.add_argument("--min-duration", type=float, default=None, help="最短片段秒数")
    ap.add_argument("--max-gap", type=float, default=None, help="合并间隔秒数")
    ap.add_argument("--threshold", type=float, default=None, help="判定阈值 0-1")
    ap.add_argument("--look-back", type=float, default=None)
    ap.add_argument("--look-forward", type=float, default=None)
    args = ap.parse_args()

    cfg = Config.load(pick_config(args.config))
    ex_cfg = dict(cfg.extractor_config)

    for k, v in {"min_singing_duration": args.min_duration,
                 "max_gap": args.max_gap,
                 "threshold": args.threshold,
                 "look_back": args.look_back,
                 "look_forward": args.look_forward}.items():
        if v is not None:
            ex_cfg[k] = v

    ffmpeg = find_executable("ffmpeg")
    ffprobe = find_executable("ffprobe")
    if not ffmpeg or not ffprobe:
        print("找不到 ffmpeg/ffprobe，请安装或设置 FFMPEG_PATH/FFPROBE_PATH")
        return 1

    import logging
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        datefmt="%H:%M:%S")
    log = logging.getLogger("cut")
    extractor = SingingExtractor(ex_cfg, log)

    mode = "precise(重编码)" if args.precise else ("copy(流复制)" if args.no_auto else "auto")
    print(f"ffmpeg : {ffmpeg}")
    print(f"参数   : 最短片段={ex_cfg.get('min_singing_duration')}s "
          f"阈值={ex_cfg.get('threshold')} 合并间隔={ex_cfg.get('max_gap')}s "
          f"模式={mode} dry_run={args.dry_run}")

    rc = 0
    for video in args.videos:
        if not os.path.exists(video):
            print(f"\n[跳过] 文件不存在: {video}")
            rc = 1
            continue

        stem = os.path.splitext(os.path.basename(video))[0]
        out_dir = os.path.join(args.out, stem)
        os.makedirs(out_dir, exist_ok=True)
        wav = os.path.join(out_dir, "_temp_audio.wav")

        print(f"\n{'='*70}\n处理: {os.path.basename(video)}\n输出: {out_dir}\n{'='*70}")

        t0 = time.time()
        if not extract_wav(ffmpeg, video, wav, ex_cfg.get("sample_rate", 11025)):
            rc = 1
            continue

        segs = extractor.detect_singing(wav)

        with open(os.path.join(out_dir, "segments.json"), "w", encoding="utf-8") as f:
            json.dump(segs, f, ensure_ascii=False, indent=2)

        if not segs:
            print("未检测到唱歌片段（可尝试调低 --threshold 或 --min-duration）")
        else:
            print(f"\n检测到 {len(segs)} 个片段:")
            for s in segs:
                print(f"  #{s['index']:02d}  {fmt(s['start'])} - {fmt(s['end'])}   "
                      f"时长 {s['duration']:.0f}s")

            if not args.dry_run:
                print()
                for s in segs:
                    name = (f"cut{s['index']:02d}_"
                            f"{fmt(s['start']).replace(':', '-')}_"
                            f"{int(s['duration'])}s.mp4")
                    path = os.path.join(out_dir, name)
                    note = ""

                    if args.precise:
                        ok = cut_encode(ffmpeg, video, s["start"], s["duration"], path)
                    else:
                        ok = cut_copy(ffmpeg, video, s["start"], s["duration"], path)
                        if ok and not args.no_auto:
                            actual = probe_duration(ffprobe, path)
                            drift = actual - s["duration"]
                            if actual > 0 and abs(drift) > args.tolerance:
                                note = f"  (流复制偏差 {drift:+.1f}s -> 重编码纠偏)"
                                ok = cut_encode(ffmpeg, video, s["start"],
                                                s["duration"], path)

                    print(f"  {'OK ' if ok else 'ERR'} {name}{note}")

        if not args.keep_wav and os.path.exists(wav):
            try:
                os.remove(wav)
            except OSError:
                pass

        print(f"耗时 {time.time()-t0:.1f}s")

    return rc


if __name__ == "__main__":
    sys.exit(main())
