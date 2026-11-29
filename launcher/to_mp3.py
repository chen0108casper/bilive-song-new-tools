"""把切片转成 MP3（自动加翻唱署名 + ID3 标签 + 封面）

用法:
    # 默认：把 output\\<目录> 里的 mp4 转到目标文件夹
    python to_mp3.py --src "output\\谭思慧_20261129_唱歌" --dst "D:\\谭思慧唱歌切片\\谭思慧_20261129_唱歌"

    # 只给已有 MP3 重写标签（不重新编码）
    python to_mp3.py --retag "D:\\谭思慧唱歌切片\\谭思慧_20261129_唱歌"

命名与标签统一读 config.yaml 的 naming 配置：
    naming:
      cover_suffix: "（翻唱：谭思慧）"
      album: "谭思慧翻唱"
      album_artist: "谭思慧"
"""
import argparse
import os
import re
import subprocess
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "bilive-song-tools"))

FFMPEG = "ffmpeg"
DEFAULT_SRC = os.path.join(WS, "output", "谭思慧_20261129_唱歌")


def load_naming():
    """读 config.yaml 的 naming 段，失败则用内置默认"""
    naming = {"cover_suffix": "（翻唱：谭思慧）", "album": "谭思慧翻唱",
              "album_artist": "谭思慧"}
    try:
        from v12.config import Config
        cfg = Config.load(os.path.join(WS, "config.yaml"))
        for k in naming:
            v = cfg.get("naming", k, default=None)
            if v:
                naming[k] = v
    except Exception as e:
        print(f"（读取配置失败，用默认命名: {e}）")
    return naming


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stderr or "")[-400:]


def parse_name(filename: str, suffix: str):
    """从 "01 大裂缝 - 陈粒 (原片06_21)（翻唱：谭思慧）.mp4" 解析出序号/歌名/歌手"""
    stem = os.path.splitext(filename)[0]
    stem = stem.replace(suffix, "")
    stem = re.sub(r"\(\s*原片[^)]*\)", "", stem).strip()
    m = re.match(r"^(\d+)\s+(.+)$", stem)
    track = int(m.group(1)) if m else 0
    rest = m.group(2) if m else stem
    if " - " in rest:
        title, artist = rest.split(" - ", 1)
    else:
        title, artist = rest, ""
    return track, title.strip(), artist.strip()


def with_suffix(name: str, suffix: str) -> str:
    if not suffix or suffix in name:
        return name
    stem, ext = os.path.splitext(name)
    return f"{stem}{suffix}{ext}"


def convert(src_dir: str, dst_dir: str, naming: dict, force=False):
    suffix = naming["cover_suffix"]
    os.makedirs(dst_dir, exist_ok=True)
    tmp_cover = os.path.join(WS, ".tmp", "cover.jpg")
    mp4s = sorted(f for f in os.listdir(src_dir) if f.lower().endswith(".mp4"))
    if not mp4s:
        print(f"{src_dir} 里没有 mp4")
        return 1

    for f in mp4s:
        src = os.path.join(src_dir, f)
        track, title, artist = parse_name(f, suffix)
        out_name = with_suffix(os.path.splitext(f)[0] + ".mp3", suffix)
        out = os.path.join(dst_dir, out_name)
        if os.path.exists(out) and not force:
            print(f"跳过（已存在）: {out_name}")
            continue

        rc, _ = run([FFMPEG, "-y", "-v", "error", "-ss", "5", "-i", src,
                     "-frames:v", "1", "-q:v", "3", tmp_cover])
        has_cover = rc == 0 and os.path.exists(tmp_cover)

        cmd = [FFMPEG, "-y", "-v", "error", "-i", src]
        if has_cover:
            cmd += ["-i", tmp_cover]
        cmd += ["-map", "0:a"]
        if has_cover:
            cmd += ["-map", "1:v", "-c:v", "mjpeg", "-id3v2_version", "3",
                    "-metadata:s:v", "title=Album cover",
                    "-metadata:s:v", "comment=Cover (front)"]
        cmd += ["-c:a", "libmp3lame", "-b:a", "192k",
                "-metadata", f"title={title}",
                "-metadata", f"artist={artist}",
                "-metadata", f"album={naming['album']}",
                "-metadata", f"album_artist={naming['album_artist']}",
                "-metadata", f"track={track}",
                "-metadata", f"comment=翻唱：{naming['album_artist']}",
                out]
        rc, err = run(cmd)
        if rc != 0:
            print(f"失败 {out_name}: {err}")
            continue
        print(f"OK  {out_name}  {os.path.getsize(out)/1e6:.2f}MB  "
              f"封面={'有' if has_cover else '无'}")

    if os.path.exists(tmp_cover):
        os.remove(tmp_cover)
    return 0


def retag(dst_dir: str, naming: dict):
    """只重写 ID3 标签，音轨原样 copy"""
    files = sorted(f for f in os.listdir(dst_dir) if f.lower().endswith(".mp3"))
    if not files:
        print(f"{dst_dir} 里没有 mp3")
        return 1
    ok = 0
    for f in files:
        p = os.path.join(dst_dir, f)
        track, title, artist = parse_name(f, naming["cover_suffix"])
        tmp = p + ".tmp.mp3"
        rc, err = run([FFMPEG, "-y", "-v", "error", "-i", p, "-map", "0", "-c", "copy",
                       "-id3v2_version", "3",
                       "-metadata", f"title={title}",
                       "-metadata", f"artist={artist}",
                       "-metadata", f"album={naming['album']}",
                       "-metadata", f"album_artist={naming['album_artist']}",
                       "-metadata", f"track={track}",
                       "-metadata", f"comment=翻唱：{naming['album_artist']}",
                       tmp])
        if rc != 0:
            print(f"失败 {f}: {err}")
            continue
        try:
            os.replace(tmp, p)
            ok += 1
            print(f"OK  {f}  -> title={title} artist={artist} album={naming['album']}")
        except OSError as e:
            print(f"替换失败 {f}: {e}（可能正被播放器占用）")
    print(f"\n完成 {ok}/{len(files)}")
    return 0 if ok == len(files) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--dst", default=None, help="默认与 --src 同名目录")
    ap.add_argument("--retag", default=None, help="只重写该目录里 mp3 的标签")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的 mp3")
    args = ap.parse_args()

    naming = load_naming()
    if args.retag:
        return retag(args.retag, naming)
    dst = args.dst or args.src
    return convert(args.src, dst, naming, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
