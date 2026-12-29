"""ctypes adapter for the pinned upstream TinyASR engine (no inference network I/O)."""

from __future__ import annotations

import ctypes
import gzip
import hashlib
import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import portalocker

from .audio import decode_audio

UPSTREAM_REVISION = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
DEFAULT_MODEL = "en-ru-uk"
SOURCE = "local_tinyasr"
# Compressed hash, raw hash, compressed bytes, uncompressed bytes.
ASSETS = {
    "en-ru-uk.tzf": (
        "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
        "78ab8bfdf294829dcc804ec9403283bb9ce4e69483ea59812c49ea5934b7ee69",
        33400935,
        38257705,
    ),
    "tinylid.bin": (
        "3c5a84e8ef21c8245f07a9fe1f3ea2c0bf1366b2a2db7ecc26668d491ecf8e79",
        "fd4535843d26625a3267b5ca269e145007c62188da718672930bb409653e64bc",
        3878012,
        4443098,
    ),
    "silero_vad.onnx": (
        "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
        "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
        1936861,
        2204103,
    ),
}


class TinyASRError(RuntimeError):
    pass


def _verified(path: Path, size: int, digest: str) -> bool:
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def ensure_assets(root: Path, *, offline: bool = False, default_model: bool = True) -> dict[str, Path]:
    cache = root / "models/tinyasr" / UPSTREAM_REVISION
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    paths = {}
    with portalocker.Lock(str(cache / "download.lock"), timeout=180):
        for name, (
            compressed_hash,
            raw_hash,
            compressed_size,
            raw_size,
        ) in ASSETS.items():
            if name == "en-ru-uk.tzf" and not default_model:
                continue
            path = cache / name
            if not _verified(path, raw_size, raw_hash):
                if offline:
                    raise FileNotFoundError(
                        f"TinyASR asset missing or corrupt: {name}; run tgstudy asr prepare"
                    )
                packed = path.with_suffix(path.suffix + ".download")
                raw = path.with_suffix(path.suffix + ".tmp")
                try:
                    with (
                        httpx.stream(
                            "GET",
                            f"https://raw.githubusercontent.com/dkaraush/tinyasr/{UPSTREAM_REVISION}/models/{name}.gz",
                            headers={"User-Agent": "TelegramStudyLogger/0.6"},
                            follow_redirects=True,
                            timeout=60,
                        ) as source,
                        packed.open("wb") as out,
                    ):
                        source.raise_for_status()
                        total = 0
                        for block in source.iter_bytes(256 * 1024):
                            total += len(block)
                            if total > compressed_size:
                                raise TinyASRError("TinyASRDownloadExceedsPinnedSize")
                            out.write(block)
                    if not _verified(packed, compressed_size, compressed_hash):
                        raise TinyASRError("TinyASRDownloadChecksumMismatch")
                    with gzip.open(packed, "rb") as source, raw.open("wb") as out:
                        total = 0
                        while block := source.read(256 * 1024):
                            total += len(block)
                            if total > raw_size:
                                raise TinyASRError(
                                    "TinyASRDecompressionExceedsPinnedSize"
                                )
                            out.write(block)
                    if not _verified(raw, raw_size, raw_hash):
                        raise TinyASRError("TinyASRModelChecksumMismatch")
                    if os.name != "nt":
                        raw.chmod(0o600)
                    os.replace(raw, path)
                finally:
                    packed.unlink(missing_ok=True)
                    raw.unlink(missing_ok=True)
            paths[name] = path
    return paths


def native_library() -> ctypes.CDLL:
    name = (
        "tgstudy_asr.dll"
        if sys.platform == "win32"
        else "libtgstudy_asr.dylib"
        if sys.platform == "darwin"
        else "libtgstudy_asr.so"
    )
    installed = Path(__file__).parent / "_native" / name
    development = Path(__file__).resolve().parents[2] / "native/target/release" / name
    path = installed if installed.exists() else development
    if not path.exists():
        raise TinyASRError(
            "TinyASR runtime missing; reinstall the package with Rust available"
        )
    lib = ctypes.CDLL(str(path))
    lib.tgstudy_asr_api.restype = ctypes.c_uint32
    if lib.tgstudy_asr_api() != 1:
        raise TinyASRError("TinyASRRuntimeAPIMismatch")
    lib.tgstudy_asr_new.argtypes = [ctypes.c_char_p] * 3 + [
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_size_t,
    ]
    lib.tgstudy_asr_new.restype = ctypes.c_void_p
    lib.tgstudy_asr_call.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_uint32,
    ]
    lib.tgstudy_asr_call.restype = ctypes.c_char_p
    lib.tgstudy_asr_free.argtypes = [ctypes.c_void_p]
    lib.tgstudy_asr_free.restype = None
    return lib


class TinyModel:
    def __init__(self, cfg, root: Path, *, offline: bool = False):
        self._lib = native_library()
        self._lock = threading.RLock()
        self._handle = None
        default_model = cfg.model == DEFAULT_MODEL
        custom_model = None if default_model else Path(cfg.model).expanduser().resolve()
        if custom_model is not None and not custom_model.is_file():
            raise FileNotFoundError("Choose en-ru-uk or a trusted local TinyASR .tzf file")
        paths = ensure_assets(root, offline=offline, default_model=default_model)
        model = (
            paths["en-ru-uk.tzf"]
            if default_model
            else custom_model
        )
        if not model.is_file():
            raise FileNotFoundError(
                "Choose en-ru-uk or a trusted local TinyASR .tzf file"
            )
        error = ctypes.create_string_buffer(1024)
        self._handle = self._lib.tgstudy_asr_new(
            str(model).encode(),
            str(paths["silero_vad.onnx"]).encode(),
            str(paths["tinylid.bin"]).encode(),
            cfg.cpu_threads,
            error,
            len(error),
        )
        if not self._handle:
            raise TinyASRError(error.value.decode("utf-8", errors="replace"))
        try:
            self.languages = self._call(3, np.empty(0, np.float32))
            requested = (
                cfg.speech_languages
                if cfg.multilingual or cfg.language is None
                else [cfg.language]
            )
            if any(code not in self.languages for code in requested):
                raise ValueError(
                    "Expected languages are not supported by this TinyASR model"
                )
        except BaseException:
            self.close()
            raise

    def close(self):
        with self._lock:
            if self._handle:
                self._lib.tgstudy_asr_free(self._handle)
                self._handle = None

    def __del__(self):
        if getattr(self, "_handle", None):
            self.close()

    def _call(
        self,
        operation: int,
        audio: np.ndarray,
        language: str | None = None,
        beam: int = 4,
    ):
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        if audio.ndim != 1 or not np.isfinite(audio).all():
            raise ValueError("TinyASR expects finite mono float audio")
        with self._lock:
            if not self._handle:
                raise TinyASRError("TinyASRModelClosed")
            output = self._lib.tgstudy_asr_call(
                self._handle,
                operation,
                audio.ctypes.data,
                len(audio),
                language.encode() if language else None,
                beam,
            )
            if output is None:
                raise TinyASRError("TinyASRNativeCallFailed")
            result = json.loads(output)
        if isinstance(result, dict) and "error" in result:
            raise TinyASRError(result["error"])
        return result

    def speech(self, audio):
        return self._call(0, audio)

    def detect_language(self, *, audio):
        scores = self._call(1, audio)
        best = max(scores, key=lambda score: score[1])
        return best[0], best[1], scores

    def transcribe(
        self, audio, *, language: str, beam_size: int = 4, task: str = "transcribe"
    ):
        if task != "transcribe":
            raise ValueError("TinyASR does not translate audio")
        if language not in self.languages:
            raise ValueError("TinyASR requires one supported language per segment")
        if isinstance(audio, (str, Path)):
            audio = decode_audio(audio)
        words = self._call(2, audio, language, beam_size)
        mapped = [
            SimpleNamespace(
                word=("" if i == 0 or w.get("join", False) else " ") + w["text"],
                start=w["start"],
                end=w["end"],
                probability=None,
            )
            for i, w in enumerate(words)
        ]
        segments = (
            [
                SimpleNamespace(
                    words=mapped,
                    text="".join(w.word for w in mapped),
                    start=mapped[0].start,
                    end=mapped[-1].end,
                    avg_logprob=None,
                    no_speech_prob=None,
                )
            ]
            if mapped
            else []
        )
        return iter(segments), SimpleNamespace(language=language)
