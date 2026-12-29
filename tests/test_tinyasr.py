import ctypes
import gzip
import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np
import pytest
from conftest import message

import tgstudy.tinyasr as native
import tgstudy.transcribe as speech
from tgstudy.capture import to_record
from tgstudy.config import Config
from tgstudy.exporter import exported_record
from tgstudy.store import Store


def small_asset(monkeypatch, payload=b"verified model"):
    packed = gzip.compress(payload)
    monkeypatch.setattr(
        native,
        "ASSETS",
        {
            "test.tzf": (
                hashlib.sha256(packed).hexdigest(),
                hashlib.sha256(payload).hexdigest(),
                len(packed),
                len(payload),
            )
        },
    )
    return payload, packed


class Response:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    def iter_bytes(self, size):
        yield self.data[:3]
        yield self.data[3:]


def test_model_download_verifies_bytes_and_reuses_offline_cache(monkeypatch, tmp_path):
    payload, packed = small_asset(monkeypatch)
    calls = []

    def download(*args, **kwargs):
        calls.append(args)
        return Response(packed)

    monkeypatch.setattr(native.httpx, "stream", download)
    path = native.ensure_assets(tmp_path)["test.tzf"]
    assert path.read_bytes() == payload and len(calls) == 1
    assert native.ensure_assets(tmp_path, offline=True)["test.tzf"] == path
    assert len(calls) == 1
    path.write_bytes(b"corrupt model!")
    with pytest.raises(FileNotFoundError):
        native.ensure_assets(tmp_path, offline=True)
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["checksum", "oversized"])
def test_bad_download_never_becomes_a_cached_model(monkeypatch, tmp_path, mode):
    _, packed = small_asset(monkeypatch)
    bad = b"x" * (len(packed) + (1 if mode == "oversized" else 0))
    monkeypatch.setattr(native.httpx, "stream", lambda *a, **k: Response(bad))
    with pytest.raises(native.TinyASRError):
        native.ensure_assets(tmp_path)
    cache = tmp_path / "models/tinyasr" / native.UPSTREAM_REVISION
    assert not (cache / "test.tzf").exists()
    assert not list(cache.glob("*.tmp")) and not list(cache.glob("*.download"))


def test_uncached_offline_mode_never_uses_network(monkeypatch, tmp_path):
    small_asset(monkeypatch)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network must not be used")

    monkeypatch.setattr(native.httpx, "stream", forbidden)
    with pytest.raises(FileNotFoundError):
        native.ensure_assets(tmp_path, offline=True)


def test_legacy_config_keeps_archive_session_and_chats(cfg, tmp_path):
    values = asdict(cfg)
    values.update(model="small.en", history_since="2026-10-19T00:00:00+05:00")
    values["extra_chats"] = [
        {"chat_id": -100123, "chat_title": "Practice", "own_posts": True}
    ]
    (tmp_path / "config.json").write_text(json.dumps(values), encoding="utf-8")
    (tmp_path / "account.session").write_bytes(b"existing session bytes")
    loaded = Config.load(tmp_path)
    assert loaded.model == "en-ru-uk"
    assert loaded.output_dir == cfg.output_dir and loaded.chat_id == cfg.chat_id
    assert loaded.history_since == values["history_since"]
    assert loaded.extra_chats[0].own_posts
    loaded.save(tmp_path)
    assert (tmp_path / "account.session").read_bytes() == b"existing session bytes"


async def test_old_transcripts_are_not_relabelled_tinyasr(cfg, tmp_path):
    path = tmp_path / "journal.sqlite3"
    db = Store(path)
    db.upsert(await to_record(message(1, kind="voice"), cfg))
    db.result(cfg.chat_id, 1, state="done", transcript="Old speech", language="en")
    db.db.execute("ALTER TABLE messages DROP COLUMN transcript_source")
    db.close()
    db = Store(path)
    try:
        old = db.get(cfg.chat_id, 1)
        assert old["transcript"] == "Old speech"
        assert exported_record(old)["transcript_source"] == "local_whisper"
        db.upsert(await to_record(message(2, kind="voice"), cfg))
        db.result(
            cfg.chat_id,
            2,
            state="done",
            transcript="New speech",
            language="en",
            source="local_tinyasr",
        )
        assert (
            exported_record(db.get(cfg.chat_id, 2))["transcript_source"]
            == "local_tinyasr"
        )
        db.retranscribe(
            cfg.chat_id, None, datetime(2099, 1, 1, tzinfo=timezone.utc), message_id=2
        )
        assert db.get(cfg.chat_id, 2)["transcript_source"] is None
        assert db.get(cfg.chat_id, 1)["transcript"] == "Old speech"
    finally:
        db.close()


def test_tinyasr_raw_words_have_no_fabricated_confidence(cfg, tmp_path, monkeypatch):
    model = object.__new__(native.TinyModel)
    model._handle = None
    model.languages = ["en", "ru", "uk"]
    words = [
        {"text": "I", "start": 0.1, "end": 0.4},
        {"text": "did", "start": 0.4, "end": 0.7},
        {"text": "script.", "start": 0.7, "end": 1.0},
    ]
    model._call = lambda operation, *a: (
        words
        if operation == 2
        else [["en", 0.9], ["ru", 0.1]]
        if operation == 1
        else [{"start": 0, "end": 16000}]
    )
    monkeypatch.setattr(
        speech, "decode_audio", lambda *a, **k: np.ones(16000, np.float32) * 0.1
    )
    transcriber = speech.Transcriber(cfg, tmp_path)
    transcriber.model = model
    result = transcriber.run(tmp_path / "voice.ogg")
    assert result["text"] == "I did script."
    assert result["source"] == "local_tinyasr"
    assert result["segments"][0]["confidence_available"] is False
    assert result["segments"][0]["uncertain_words"] == []
    assert result["segments"][0]["avg_logprob"] is None


def test_native_boundary_rejects_bad_model_without_crashing(tmp_path):
    lib = native.native_library()
    assert lib.tgstudy_asr_api() == 1
    paths = []
    for name in ["model.tzf", "vad.onnx", "lid.bin"]:
        path = tmp_path / name
        path.write_bytes(b"invalid")
        paths.append(str(path).encode())
    error = ctypes.create_string_buffer(1024)
    handle = lib.tgstudy_asr_new(*paths, 1, error, len(error))
    assert not handle and error.value
    lib.tgstudy_asr_free(None)


def test_invalid_audio_is_rejected_before_native_call():
    model = object.__new__(native.TinyModel)
    model._handle = None
    for audio in [np.array([np.nan], np.float32), np.zeros((2, 2), np.float32)]:
        with pytest.raises(ValueError):
            native.TinyModel._call(model, 0, audio)
