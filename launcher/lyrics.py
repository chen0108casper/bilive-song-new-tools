#!/usr/bin/env python3
"""构建 / 扩充歌词库（网易云音乐来源）

用法:
    # 从歌单文本构建（每行一首：`歌名 - 歌手`）
    python lyrics.py --list songs.txt

    # 直接加几首
    python lyrics.py --song "晴天 - 周杰伦" --song "稻香 - 周杰伦"

    # 查看当前歌词库
    python lyrics.py --stats
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
REPO = os.path.join(WS, "bilive-song-tools")
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from v12.config import Config                        # noqa: E402
from v12.lyrics_fetcher_netease import NeteaseLyricsFetcher  # noqa: E402


def pick_config(explicit=None):
    if explicit:
        return explicit
    for cand in (os.path.join(WS, "config.yaml"), os.path.join(REPO, "config.yaml")):
        if os.path.exists(cand):
            return cand
    raise SystemExit("找不到 config.yaml")


def main() -> int:
    ap = argparse.ArgumentParser(description="构建歌词库（网易云音乐）")
    ap.add_argument("--list", "-l", default=None, help="歌单文本文件")
    ap.add_argument("--song", "-s", action="append", default=[],
                    help='单首，格式 "歌名 - 歌手"，可重复')
    ap.add_argument("--db", default=None, help="歌词库目录（默认 ./lyrics_db）")
    ap.add_argument("--config", default=None)
    ap.add_argument("--stats", action="store_true", help="只看歌词库现状")
    args = ap.parse_args()

    cfg = Config.load(pick_config(args.config))
    db_dir = args.db or os.path.join(WS, "lyrics_db")
    db_path = os.path.join(db_dir, "db.json")

    if args.stats:
        if not os.path.exists(db_path):
            print(f"歌词库不存在: {db_path}")
            return 1
        with open(db_path, "r", encoding="utf-8") as f:
            db = json.load(f)
        ok = [s for s in db if s.get("has_lyrics") and s.get("plain_lyrics")]
        print(f"歌词库: {db_path}")
        print(f"  收录 {len(db)} 首，其中 {len(ok)} 首有可用歌词")
        for s in ok[:30]:
            print(f"    {s['title']} - {s['artist']}  ({len(s['plain_lyrics'])} 字)")
        if len(ok) > 30:
            print(f"    ... 还有 {len(ok)-30} 首")
        return 0

    import logging
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        datefmt="%H:%M:%S")

    lf_cfg = dict(cfg.lyrics_fetcher_config)
    fetcher = NeteaseLyricsFetcher(lf_cfg)

    songs = []
    if args.list:
        songs.extend(NeteaseLyricsFetcher.parse_song_file(args.list))
    for s in args.song:
        if " - " in s:
            t, a = s.split(" - ", 1)
            songs.append((t.strip(), a.strip()))
        else:
            songs.append((s.strip(), ""))

    if not songs:
        ap.error("需要 --list 或 --song")

    # 去重保序
    seen, uniq = set(), []
    for t, a in songs:
        if (t, a) not in seen:
            seen.add((t, a))
            uniq.append((t, a))

    print(f"待处理 {len(uniq)} 首 -> {db_dir}\n")
    res = fetcher.build(uniq, db_dir)
    print(f"\n完成：新增 {res['added']} 首，库内共 {res['total']} 首")
    print(f"下一步: launcher\\run.cmd（或 cut.cmd 只切片）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
