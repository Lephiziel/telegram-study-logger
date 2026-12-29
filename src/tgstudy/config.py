from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from platformdirs import user_data_path
from tzlocal import get_localzone_name

LEGACY_WHISPER_MODELS = {
    "tiny",
    "base",
    "small",
    "medium",
    "large",
    "large-v1",
    "large-v2",
    "large-v3",
    "large-v3-turbo",
    "turbo",
    "tiny.en",
    "base.en",
    "small.en",
    "medium.en",
    "distil-small.en",
    "distil-medium.en",
    "distil-large-v2",
    "distil-large-v3",
}


def default_timezone() -> str:
    """Use the OS timezone when it has an IANA name; otherwise offer UTC."""
    try:
        name = get_localzone_name()
        ZoneInfo(name)
        return name
    except (OSError, ValueError, KeyError, TypeError):
        return "UTC"


def data_dir() -> Path:
    override = os.environ.get("TGSTUDY_DATA_DIR")
    path = (
        Path(override).expanduser()
        if override
        else user_data_path("TelegramStudyLogger", appauthor=False)
    )
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path.resolve()


def atomic_text(path: Path, text: str) -> None:
    """Replace a file in place without leaving a partially written export."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as out:
            if os.name != "nt":
                os.chmod(tmp, 0o600)
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@dataclass
class Chat:
    chat_id: int
    chat_title: str
    history_since: str | None = None
    own_posts: bool = False


@dataclass
class Config:
    api_id: int
    api_hash: str
    chat_id: int
    chat_title: str
    own_id: int
    output_dir: str
    timezone: str = field(default_factory=default_timezone)
    history_since: str | None = None
    export_mode: str = "history"
    history_days: int = 30
    model: str = "en-ru-uk"
    language: str | None = None
    multilingual: bool = True
    speech_languages: list[str] = field(default_factory=lambda: ["en", "ru"])
    speech_chunk_seconds: int = 18
    unclear_word_probability: float = 0.15
    cpu_threads: int = 2
    transcribe_videos: bool = False
    media_cache_days: int = 7
    media_cache_max_mb: int = 1024
    max_media_mb: int = 100
    poll_seconds: int = 60
    process_names: list[str] = field(
        default_factory=lambda: [
            "Telegram",
            "Telegram.exe",
            "telegram-desktop",
            "Telegram Desktop",
        ]
    )
    own_posts: bool = False
    extra_chats: list[Chat] = field(default_factory=list)

    def chat_configs(self) -> list[Config]:
        """Independent chat scopes sharing one account and speech settings."""
        return [replace(self, extra_chats=[])] + [
            replace(self, **asdict(chat), extra_chats=[]) for chat in self.extra_chats
        ]

    def select_chat(self, chat_id: int) -> Config:
        for cfg in self.chat_configs():
            if cfg.chat_id == chat_id:
                return cfg
        raise ValueError("Этот чат не подключён; выполни chats list")

    def validate(self) -> None:
        if not isinstance(self.own_posts, bool):
            raise ValueError("own_posts должен быть true или false")
        ids = {self.chat_id}
        for chat in self.extra_chats:
            if not isinstance(chat, Chat) or chat.chat_id in ids:
                raise ValueError("Список чатов содержит повтор или неверную запись")
            if (
                isinstance(chat.chat_id, bool)
                or not isinstance(chat.chat_id, int)
                or not chat.chat_id
            ):
                raise ValueError("Некорректный ID чата")
            if not isinstance(chat.chat_title, str) or not chat.chat_title:
                raise ValueError("Нужно название чата")
            if not isinstance(chat.own_posts, bool):
                raise ValueError("own_posts должен быть true или false")
            if (
                chat.history_since
                and datetime.fromisoformat(chat.history_since).tzinfo is None
            ):
                raise ValueError("history_since должен включать часовой пояс")
            ids.add(chat.chat_id)
        if not isinstance(self.multilingual, bool):
            raise ValueError("multilingual должен быть true или false")
        if self.model in LEGACY_WHISPER_MODELS:
            raise ValueError(
                "Whisper заменён на TinyASR: выбери en-ru-uk или локальную .tzf модель"
            )
        if (
            not isinstance(self.speech_languages, list)
            or not self.speech_languages
            or any(
                not isinstance(s, str) or not re.fullmatch(r"[a-z]{2,3}", s)
                for s in self.speech_languages
            )
            or len(set(self.speech_languages)) != len(self.speech_languages)
        ):
            raise ValueError(
                "speech_languages: непустой список уникальных кодов языков"
            )
        if (
            isinstance(self.speech_chunk_seconds, bool)
            or not isinstance(self.speech_chunk_seconds, int)
            or not 10 <= self.speech_chunk_seconds <= 20
        ):
            raise ValueError("speech_chunk_seconds должен быть от 10 до 20")
        if (
            isinstance(self.unclear_word_probability, bool)
            or not isinstance(self.unclear_word_probability, (int, float))
            or not 0 <= self.unclear_word_probability <= 1
        ):
            raise ValueError("unclear_word_probability должен быть от 0 до 1")
        if not isinstance(self.transcribe_videos, bool):
            raise ValueError("transcribe_videos должен быть true или false")
        for value in [self.media_cache_days, self.media_cache_max_mb]:
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(
                    "Ограничения media_cache должны быть положительными целыми"
                )
        if self.api_id <= 0 or len(self.api_hash) != 32:
            raise ValueError("Некорректные Telegram API credentials")
        if not self.chat_id or not self.own_id or not self.output_dir:
            raise ValueError("Нужно выбрать чат и папку экспорта")
        ZoneInfo(self.timezone)
        if self.export_mode not in {"history", "daily"}:
            raise ValueError("export_mode: history или daily")
        if (
            isinstance(self.history_days, bool)
            or not isinstance(self.history_days, int)
            or self.history_days < 0
        ):
            raise ValueError("history_days должен быть целым числом >= 0")
        if self.history_since:
            d = datetime.fromisoformat(self.history_since)
            if d.tzinfo is None:
                raise ValueError("history_since должен включать часовой пояс")
        if self.poll_seconds < 15 or self.max_media_mb <= 0 or self.cpu_threads <= 0:
            raise ValueError("Некорректные ограничения или интервал синхронизации")
        if not self.process_names:
            raise ValueError("Нужен хотя бы один process_names")

    @classmethod
    def load(cls, root: Path) -> Config:
        values = json.loads((root / "config.json").read_text(encoding="utf-8"))
        if values.get("model") in LEGACY_WHISPER_MODELS:
            values["model"] = "en-ru-uk"
        values["extra_chats"] = [Chat(**chat) for chat in values.get("extra_chats", [])]
        obj = cls(**values)
        obj.validate()
        return obj

    def save(self, root: Path) -> None:
        self.validate()
        atomic_text(
            root / "config.json",
            json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n",
        )


def status_write(root: Path, **values) -> None:
    values["updated_at"] = datetime.now(timezone.utc).isoformat()
    atomic_text(
        root / "status.json", json.dumps(values, ensure_ascii=False, indent=2) + "\n"
    )
