"""Whisper歌词转录模块

[DSH patch] 支持两种后端：
  - faster-whisper（默认，CTranslate2，CPU int8，体积小、速度快）
  - openai-whisper（原版实现，需要 torch）

配置示例：
    recognizer:
      backend: "faster-whisper"
      model: "large-v3-turbo"
      model_dir: "../.models/faster-whisper-large-v3-turbo"
      device: "cpu"
      compute_type: "int8"
      cpu_threads: 0
"""
import os
import json
import glob
import time
import logging


class LyricsRecognizer:
    """Whisper语音转文字"""

    def __init__(self, config: dict, logger=None):
        """
        Args:
            config: recognizer配置字典
            logger: logging.Logger实例
        """
        self.logger = logger or logging.getLogger(__name__)
        self.config = config

        self.model_name = config.get('model', 'large-v3-turbo')
        self.language = config.get('language', 'zh')
        self.no_speech_threshold = config.get('no_speech_threshold', 0.6)
        self.compression_ratio_threshold = config.get('compression_ratio_threshold', 2.4)
        self.initial_prompt = config.get('initial_prompt', '以下是普通话的句子。')

        # [DSH patch] 后端选择
        self.backend = config.get('backend', '') or self._detect_backend()
        self.model_dir = config.get('model_dir', '')
        self.device = config.get('device', 'cpu')
        self.compute_type = config.get('compute_type', 'int8')
        self.cpu_threads = int(config.get('cpu_threads', 0) or 0)
        self.beam_size = int(config.get('beam_size', 5) or 5)

        self._model = None

    @staticmethod
    def _detect_backend() -> str:
        """未显式配置时自动选择：优先 faster-whisper"""
        import importlib.util
        for name, backend in (("faster_whisper", "faster-whisper"),
                              ("whisper", "openai-whisper")):
            try:
                if importlib.util.find_spec(name) is not None:
                    return backend
            except (ImportError, ValueError):
                continue
        return "faster-whisper"

    def load_model(self):
        """加载Whisper模型（惰性加载）"""
        if self._model is not None:
            return self._model

        t0 = time.time()

        if self.backend == "faster-whisper":
            from faster_whisper import WhisperModel

            source = self.model_dir or self.model_name
            self.logger.info(
                f"加载模型(faster-whisper): {source} "
                f"device={self.device} compute_type={self.compute_type}"
            )
            kwargs = dict(device=self.device, compute_type=self.compute_type)
            if self.cpu_threads > 0:
                kwargs["cpu_threads"] = self.cpu_threads
            try:
                self._model = WhisperModel(source, **kwargs)
            except Exception as e:
                self.logger.error(f"模型加载失败: {e}")
                raise RuntimeError(f"faster-whisper 模型加载失败: {e}")
        else:
            import whisper

            self.logger.info(f"加载模型(openai-whisper): {self.model_name}")
            try:
                self._model = whisper.load_model(self.model_name)
            except Exception as e:
                self.logger.error(f"模型加载失败: {e}")
                raise RuntimeError(f"Whisper模型加载失败: {e}")

        self.logger.info(f"模型加载完成！耗时: {time.time() - t0:.1f}秒")
        return self._model

    def decode_audio(self, path: str):
        """[DSH patch] 用 ffmpeg 解码成 16kHz 单声道 float32 numpy 数组

        faster-whisper 默认用 PyAV 解码，但本机 av 19 与 faster-whisper 1.2 的
        `av.open(metadata_errors=...)` 接口不兼容。直接用 ffmpeg 解码成数组传给
        transcribe()，可以完全绕开 PyAV。
        """
        import subprocess

        import numpy as np

        from .extractor import find_executable

        ffmpeg = find_executable("ffmpeg", self.logger)
        if not ffmpeg:
            raise RuntimeError("找不到 ffmpeg，无法解码音频")

        cmd = [ffmpeg, "-v", "error", "-i", path,
               "-f", "f32le", "-acodec", "pcm_f32le",
               "-ac", "1", "-ar", "16000", "-"]
        r = subprocess.run(cmd, capture_output=True, timeout=1800)
        if r.returncode != 0:
            raise RuntimeError(
                f"ffmpeg 解码失败: {r.stderr.decode('utf-8', 'replace')[:200]}")
        return np.frombuffer(r.stdout, np.float32)

    def recognize_single(self, audio_path: str) -> str:
        """识别单个音频文件的歌词"""
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        model = self.load_model()

        self.logger.info(f"  识别中: {os.path.basename(audio_path)}")
        t0 = time.time()

        if self.backend == "faster-whisper":
            # 注意：vad_filter 需要 onnxruntime，本机 onnxruntime 导入会崩溃，必须关闭
            audio = self.decode_audio(audio_path)
            segments, info = model.transcribe(
                audio,
                language=self.language,
                task='transcribe',
                beam_size=self.beam_size,
                condition_on_previous_text=False,
                no_speech_threshold=self.no_speech_threshold,
                compression_ratio_threshold=self.compression_ratio_threshold,
                initial_prompt=self.initial_prompt,
                vad_filter=False,
            )
            text = "".join(seg.text for seg in segments)
            self.logger.info(
                f"  语言={info.language}({info.language_probability:.2f}) "
                f"时长={info.duration:.1f}s"
            )
            lyrics = text.strip()
        else:
            result = model.transcribe(
                audio_path,
                language=self.language,
                task='transcribe',
                verbose=False,
                condition_on_previous_text=False,
                no_speech_threshold=self.no_speech_threshold,
                compression_ratio_threshold=self.compression_ratio_threshold,
                initial_prompt=self.initial_prompt
            )
            lyrics = result.get("text", "").strip()

        elapsed = time.time() - t0
        self.logger.info(f"  耗时: {elapsed:.1f}秒")

        preview = lyrics[:120] + '...' if len(lyrics) > 120 else lyrics
        self.logger.info(f"  结果: {preview}")

        return lyrics

    def recognize_batch(self, audio_files: list, result_path: str = None) -> list:
        """
        批量识别音频文件（支持断点续传）

        Args:
            audio_files: 音频文件路径列表
            result_path: 结果JSON保存路径

        Returns:
            list of {file, lyrics}
        """
        # 加载已有结果（断点续传）
        results = []
        if result_path and os.path.exists(result_path):
            try:
                with open(result_path, 'r', encoding='utf-8') as f:
                    results = json.load(f)
                self.logger.info(f"已有 {len(results)} 个已识别结果，将跳过")
            except (json.JSONDecodeError, IOError) as e:
                self.logger.warning(f"读取已有结果失败，重新开始: {e}")
                results = []

        total = len(audio_files)
        for i, audio_file in enumerate(audio_files, 1):
            basename = os.path.basename(audio_file)

            # 检查是否已识别
            existing = next((r for r in results if r['file'] == basename), None)
            if existing and not existing.get('lyrics', '').startswith('ERROR'):
                self.logger.info(f"[{i}/{total}] {basename} - 已识别，跳过")
                continue

            self.logger.info(f"[{i}/{total}] {basename}")

            try:
                lyrics = self.recognize_single(audio_file)

                if existing:
                    existing['lyrics'] = lyrics
                else:
                    results.append({'file': basename, 'lyrics': lyrics})

            except Exception as e:
                self.logger.error(f"  识别失败: {e}")
                if existing:
                    existing['lyrics'] = f'ERROR: {str(e)}'
                else:
                    results.append({'file': basename, 'lyrics': f'ERROR: {str(e)}'})

            # 每识别一个就保存
            if result_path:
                try:
                    with open(result_path, 'w', encoding='utf-8') as f:
                        json.dump(results, f, ensure_ascii=False, indent=2)
                except IOError as e:
                    self.logger.error(f"  保存结果失败: {e}")

        return results

    @staticmethod
    def find_audio_files(directory: str) -> list:
        """查找目录中的所有音频/视频文件（排除临时文件）"""
        if not os.path.isdir(directory):
            return []

        files = []
        for pattern in ['*.mp3', '*.mp4', '*.wav', '*.m4a', '*.flac']:
            for f in glob.glob(os.path.join(directory, pattern)):
                basename = os.path.basename(f)
                if basename.startswith('_temp_'):
                    continue
                files.append(f)
        return sorted(files)
