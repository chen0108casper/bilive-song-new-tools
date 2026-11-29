"""环境自检：检查 Python / 依赖 / ffmpeg / 配置是否就绪"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
REPO = os.path.join(WS, "bilive-song-tools")
PYLIBS = os.path.join(WS, ".pylibs")


def main():
    ok = True
    print("=" * 60)
    print("bilive-song-tools 环境自检")
    print("=" * 60)
    print(f"Python   : {sys.version.split()[0]}  ({sys.executable})")
    print(f"工作区   : {WS}")
    print(f"仓库     : {REPO}  {'OK' if os.path.isdir(REPO) else '缺失'}")
    print(f"依赖目录 : {PYLIBS}  {'OK' if os.path.isdir(PYLIBS) else '缺失'}")

    print("\n--- 依赖 ---")
    for mod in ["numpy", "scipy", "librosa", "sklearn", "yaml", "soundfile",
                "requests", "faster_whisper", "ctranslate2", "jieba"]:
        try:
            m = __import__(mod)
            v = getattr(m, "__version__", "?")
            print(f"  {mod:16} OK   {v}")
        except Exception as e:
            if mod in ("faster_whisper", "ctranslate2"):
                print(f"  {mod:16} 缺失（无法识曲，只能切片）")
                ok = False
            elif mod == "jieba":
                print(f"  {mod:16} 未安装（不需要，已改用字符 bigram）")
            else:
                print(f"  {mod:16} 缺失  ({type(e).__name__})")
                ok = False

    print("\n--- ffmpeg ---")
    for exe in ("ffmpeg", "ffprobe"):
        p = shutil.which(exe)
        print(f"  {exe:8} {p or 'NOT FOUND'}")
        if not p:
            ok = False

    print("\n--- 识曲资源 ---")
    model_dir = os.path.join(WS, ".models", "faster-whisper-large-v3-turbo")
    need = ["model.bin", "config.json", "tokenizer.json", "vocabulary.json"]
    if os.path.isdir(model_dir):
        for f in need:
            p = os.path.join(model_dir, f)
            size = f"{os.path.getsize(p)/1e6:.0f}MB" if os.path.exists(p) else "缺失"
            print(f"  {f:24} {size}")
            if not os.path.exists(p):
                ok = False
    else:
        print(f"  模型目录缺失: {model_dir}（无法识曲）")
        ok = False

    db = os.path.join(WS, "lyrics_db", "db.json")
    if os.path.exists(db):
        import json
        with open(db, encoding="utf-8") as f:
            songs = json.load(f)
        usable = [s for s in songs if s.get("has_lyrics") and s.get("plain_lyrics")]
        print(f"  歌词库                {len(usable)} 首可用 / 共 {len(songs)} 首")
        if not usable:
            ok = False
    else:
        print("  歌词库缺失（只能切片，不能识别歌名）: 先跑 launcher\\lyrics.cmd")
        ok = False

    print("\n--- 配置 ---")
    cfg = os.path.join(WS, "config.yaml")
    print(f"  {cfg}  {'OK' if os.path.exists(cfg) else '缺失'}")
    if os.path.exists(cfg):
        import yaml
        with open(cfg, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        ex = d.get("extractor", {})
        print(f"  source_dir            {d.get('source_dir')}")
        print(f"  output_dir            {d.get('output_dir')}")
        print(f"  min_singing_duration  {ex.get('min_singing_duration')} s")
        print(f"  threshold             {ex.get('threshold')}")

    print("\n--- 快速功能测试 ---")
    try:
        sys.path.insert(0, REPO)
        from v12.config import Config
        from v12.extractor import SingingExtractor, find_executable
        print(f"  import v12.extractor  OK")
        print(f"  find_executable       {find_executable('ffmpeg')}")
        ex_cfg = Config.load(cfg).extractor_config if os.path.exists(cfg) else {}
        ex = SingingExtractor(ex_cfg)
        print(f"  按配置实例化          OK (min={ex.min_singing_duration}s, "
              f"threshold={ex.threshold})")
    except Exception as e:
        print(f"  失败: {type(e).__name__}: {e}")
        ok = False

    try:
        import librosa
        import numpy as np
        y = np.random.RandomState(0).randn(22050).astype("float32") * 0.01
        y[5000:9000] += 0.3 * np.sin(2 * np.pi * 440 * np.arange(4000) / 22050)
        S = np.abs(librosa.stft(y, hop_length=512))
        p, m = librosa.piptrack(S=S, sr=22050, hop_length=512, fmin=80, fmax=800)
        print(f"  librosa.piptrack      OK  shape={p.shape}")
    except Exception as e:
        print(f"  librosa 测试失败: {type(e).__name__}: {e}")
        ok = False

    print("\n" + "=" * 60)
    print("结论:", "全部就绪" if ok else "有项目未就绪，见上")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
