"""[DSH patch] 网易云音乐歌词抓取

原项目的 QQ 音乐接口（fcg_query_lyric_new / musicu）现在都需要登录态，
本机实测返回 retcode 1101 / 24001。网易云的公开接口可用，因此新增这个抓取器，
产出的 db.json 结构与原版完全一致，matcher 无需修改。
"""
import json
import logging
import os
import re
import time

from .lyrics_fetcher import LyricsFetcher


class NeteaseLyricsFetcher:
    """从网易云音乐抓歌词并构建 lyrics_db"""

    SEARCH_API = "https://music.163.com/api/search/get/"
    LYRIC_API = "https://music.163.com/api/song/lyric"

    def __init__(self, config: dict, logger=None):
        import requests
        self._requests = requests
        self.logger = logger or logging.getLogger(__name__)
        self.config = config
        self.request_interval = float(config.get('request_interval', 0.5))
        self.timeout = float(config.get('timeout', 20))
        self.max_retries = int(config.get('max_retries', 3))
        self.headers = {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"),
            "Referer": "https://music.163.com/",
        }

    # ---------- 基础请求 ----------
    def _get(self, url, **kw):
        last = None
        for attempt in range(1, self.max_retries + 1):
            try:
                r = self._requests.get(url, headers=self.headers,
                                       timeout=self.timeout, **kw)
                r.raise_for_status()
                return r
            except Exception as e:
                last = e
                self.logger.warning(f"请求失败({attempt}/{self.max_retries}): {str(e)[:100]}")
                time.sleep(self.request_interval * attempt)
        self.logger.error(f"请求放弃: {url} ({last})")
        return None

    # ---------- 搜索 ----------
    def search(self, title: str, artist: str = "", limit: int = 5) -> list:
        query = f"{title} {artist}".strip()
        r = self._get(self.SEARCH_API, params={
            "s": query, "type": 1, "offset": 0, "limit": limit})
        if r is None:
            return []
        try:
            d = r.json()
        except Exception:
            return []
        songs = (d.get("result") or {}).get("songs") or []
        out = []
        for s in songs:
            artists = ", ".join(a.get("name", "") for a in (s.get("artists") or []))
            out.append({
                "id": s.get("id"),
                "name": s.get("name", ""),
                "artists": artists,
                "album": (s.get("album") or {}).get("name", ""),
            })
        return out

    def _rank(self, title: str, artist: str, candidates: list) -> list:
        """按匹配度给搜索结果排序（不丢候选，供逐个尝试）"""
        if not candidates:
            return []
        norm = lambda x: re.sub(r"[\s\-_/（）()\[\]【】]", "", (x or "")).lower()
        t = norm(title)
        a = norm(artist)
        scored = []
        for c in candidates:
            score = 0
            n = norm(c["name"])
            if n == t:
                score += 3
            elif t and t in n:
                score += 2
            elif n and n in t:
                score += 1
            if a:
                ca = norm(c["artists"])
                if a and a in ca:
                    score += 3
                elif ca and ca in a:
                    score += 2
            scored.append((score, c))
        scored.sort(key=lambda x: -x[0])
        return [c for _, c in scored]

    def _pick(self, title: str, artist: str, candidates: list):
        ranked = self._rank(title, artist, candidates)
        return ranked[0] if ranked else None

    # ---------- 歌词 ----------
    def fetch_lyric(self, song_id) -> str:
        r = self._get(self.LYRIC_API, params={
            "id": song_id, "lv": 1, "kv": 1, "tv": -1})
        if r is None:
            return ""
        try:
            d = r.json()
        except Exception:
            return ""
        return ((d.get("lrc") or {}).get("lyric") or "").strip()

    # ---------- 入库 ----------
    def add_song(self, title: str, artist: str, lyrics_dir: str,
                 db_path: str = None, limit: int = 5) -> bool:
        if db_path is None:
            db_path = os.path.join(lyrics_dir, "db.json")
        os.makedirs(lyrics_dir, exist_ok=True)

        db = []
        if os.path.exists(db_path):
            try:
                with open(db_path, 'r', encoding='utf-8') as f:
                    db = json.load(f)
            except (json.JSONDecodeError, IOError):
                db = []

        if any(s.get("title") == title and s.get("artist") == artist for s in db):
            self.logger.info(f"  已存在，跳过: {title} - {artist}")
            return False

        cands = self.search(title, artist, limit=limit)
        ranked = self._rank(title, artist, cands)
        if not ranked:
            self.logger.warning(f"  搜索无结果: {title} - {artist}")
            return False

        # 依次尝试候选：搜索结果里常有翻唱/纯音乐版本，没歌词就换下一个
        best, lrc = None, ""
        for cand in ranked[:4]:
            self.logger.info(
                f"  尝试: {cand['name']} - {cand['artists']} (id={cand['id']})")
            lrc = self.fetch_lyric(cand["id"])
            if lrc:
                best = cand
                break
            time.sleep(self.request_interval)

        if best is None:
            self.logger.warning(f"  候选均无歌词: {title} - {artist}")
            return False

        filename = LyricsFetcher.safe_filename(f"{title} - {artist}.lrc")
        with open(os.path.join(lyrics_dir, filename), 'w', encoding='utf-8') as f:
            f.write(lrc)

        db.append({
            "title": title,
            "artist": artist,
            "netease_id": best["id"],
            "netease_name": best["name"],
            "album": best.get("album", ""),
            "has_lyrics": True,
            "lyrics_file": filename,
            "plain_lyrics": LyricsFetcher.remove_lrc_tags(lrc),
        })
        with open(db_path, 'w', encoding='utf-8') as f:
            json.dump(db, f, ensure_ascii=False, indent=2)

        self.logger.info(f"  已保存: {filename}")
        time.sleep(self.request_interval)
        return True

    def build(self, songs: list, lyrics_dir: str) -> dict:
        """songs: [(title, artist), ...]"""
        os.makedirs(lyrics_dir, exist_ok=True)
        ok = 0
        for i, (title, artist) in enumerate(songs, 1):
            self.logger.info(f"[{i}/{len(songs)}] {title} - {artist}")
            try:
                if self.add_song(title, artist, lyrics_dir):
                    ok += 1
            except Exception as e:
                self.logger.error(f"  失败: {e}")

        db_path = os.path.join(lyrics_dir, "db.json")
        total = 0
        if os.path.exists(db_path):
            with open(db_path, 'r', encoding='utf-8') as f:
                total = len(json.load(f))
        self.logger.info(f"完成：本次新增 {ok} 首，歌词库共 {total} 首")
        return {"added": ok, "total": total}

    @staticmethod
    def parse_song_file(path: str) -> list:
        """解析歌单文本：每行 `歌名 - 歌手` / `歌名|歌手` / `歌名<TAB>歌手`"""
        songs = []
        with open(path, 'r', encoding='utf-8-sig') as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                line = re.sub(r"^[-*]\s*", "", line)          # 去掉 markdown 列表符
                for sep in ("|", "\t", " - ", "—", " – "):
                    if sep in line:
                        t, a = line.split(sep, 1)
                        songs.append((t.strip(), a.strip()))
                        break
                else:
                    songs.append((line, ""))
        return songs
