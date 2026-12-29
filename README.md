<div align="center">

<img src="docs/assets/readme-banner.svg" alt="Telegram Study Logger — local language journal" width="100%" />

# Telegram Study Logger

**A local-first journal for language learners on Telegram.**

Turn Telegram chats and personal channels into a searchable language-learning journal — automatically, with local speech recognition.

![TinyASR](https://img.shields.io/badge/ASR-Telegram%20TinyASR-229ED9?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%20to%203.13-3776AB?style=flat-square)
![Platforms](https://img.shields.io/badge/Platforms-Linux%20%7C%20Windows%20%7C%20macOS-555?style=flat-square)
![Local ASR](https://img.shields.io/badge/Inference-Local-27845B?style=flat-square)

[Get started](#install) · [Upgrade](#upgrade-an-installed-logger) · [Commands](#maintenance-commands) · [Русская инструкция](README_RU.md)

</div>

---

## From conversation to study journal

| Capture | Transcribe | Review |
| :--- | :--- | :--- |
| Selected chats and personal channels | Voice notes, video notes and optional vlogs | Daily Markdown and structured JSONL |
| Automatic catch-up after offline periods | English and Russian, including mixed speech | Separate original text, transcripts and durations |

### What your archive looks like

<sub>Example of the daily Markdown structure, with fictional messages and labels translated into English.</sub>

```markdown
# English Practice — 2026-12-29

Time zone: `UTC`.

Transcripts are generated automatically; recognition errors are possible.

## 09:15:00+00:00 · Alex · me → · #101

> Today I'm going to record a short vlog.

## 09:18:00+00:00 · Alex · me → · #102

Type: `voice` · 24 sec.

**Automatic transcription:**

> I wanted to talk about my morning routine.

## 09:32:00+00:00 · Alex · me → · #103

Type: `video` · 130 sec.

**Automatic transcription:**

> Today was a pretty busy day...
```

Original messages, media durations and machine transcripts remain separate,
so speech recognition never becomes a count of manually written words.

### How it works

```mermaid
flowchart LR
    A["Telegram chats"] --> B["Local logger"]
    B --> C["Message journal"]
    B --> D["Media cache"]
    D --> E["TinyASR · local CPU"]
    E --> C
    C --> F["Markdown"]
    C --> G["JSONL"]
```

Set up once, then use Telegram normally. The background watcher handles synchronization while Telegram Desktop is running.

> [!NOTE]
> Speech recognition runs locally. Telegram connectivity is still required for synchronization. No paid transcription API or GPU is required.

## TinyASR · v0.6

| Model downloads | Recognition pack | Export formats |
| :--- | :--- | :--- |
| **37.4 MiB** | **EN / RU / UK** | **Markdown / JSONL** |

[Validation and test coverage](VALIDATION.md) · [CI and platform builds](https://github.com/Lephiziel/telegram-study-logger/actions)

The default recognizer is the quantized `en-ru-uk` pack. The pinned recognizer,
TinyLID and Silero VAD download about **37.4 MiB** in total. The native runtime is
built from the Apache-2.0 upstream source at
[`c2e03f2`](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84).
There is no faster-whisper, CTranslate2, PyTorch or ONNX Runtime production
dependency. Model files are size- and SHA-256-verified and cached privately.

TinyASR API 10 accepts **one language per decode**. For mixed speech the logger
uses TinyLID on short windows, refines boundaries using VAD and decodes each
region on its own language. Auto mode still defaults to `en,ru`; the selected
pack also supports `uk`. A bounded coverage retry recovers an omitted spoken
tail without appending the original hypothesis twice. Short foreign words and
switches without a pause can still be misrecognized.

The pipeline does not run a grammar correction or translation step. TinyASR
itself chooses words, punctuation and capitalization; literal preservation of
errors, fillers and repetitions is not guaranteed. TinyASR does not expose
Whisper-style word confidence: segments use `confidence_available: false`,
not fabricated probabilities. The legacy `unclear_word_probability` setting
is retained but does not assign confidence to TinyASR words.

Existing settings, chats, session and journal are retained. Known Whisper model
names in old settings migrate to `en-ru-uk`. Existing transcripts remain
`local_whisper`; new ones are `local_tinyasr`. Retranscription is explicit.
Old Whisper model cache and unused packages are not automatically deleted.

---

## Install

Requires Python 3.11–3.13 (3.12 recommended), Telegram Desktop and internet for
initial installation, account authorization and model downloads.

A platform wheel from [Actions](https://github.com/Lephiziel/telegram-study-logger/actions)
already includes the native runtime and needs no Rust:
download the matching `tinyasr-wheel-*` artifact, extract the wheel and install
it using the Python of the logger environment. Wheels are platform-specific.

A source install (including `pip install git+...`) compiles the vendored runtime
once and requires **current stable Rust and a C linker**:

- Arch Linux: `sudo pacman -S --needed rust base-devel git`.
- macOS: Rust from [rustup.rs](https://rustup.rs/) and Xcode Command Line Tools.
- Windows x64: Rust MSVC from rustup and Visual Studio C++ Build Tools.

No external Rust crates or model weights are fetched by the Cargo build.
The source archive includes the pinned engine and its license. PyAV decodes
media; a separate FFmpeg executable and a GPU are not required.

For a new installation, clone/download this repository and run:

- Linux: `bash install-linux.sh`
- macOS: `bash install-macos.command`
- Windows: open `install-windows.cmd`

If Arch's system Python is newer than 3.13, use an installed Python 3.12, or
`uv python install 3.12` and
`TGSTUDY_PYTHON="$(uv python find 3.12)" bash install-linux.sh`.

Setup asks for your own Telegram `api_id` / `api_hash` from
[my.telegram.org](https://my.telegram.org), phone number, login code and 2FA
password if enabled. Enter secrets only on your computer. It creates a separate
Telegram session named **Telegram Study Logger**. Choose a chat, output folder,
timezone and capture mode. The recognizer model is `en-ru-uk`; `auto` keeps
English/Russian speech in its original language.

## Upgrade an installed logger

On Linux/macOS, first stop the old processes:

```bash
TGSTUDY_PY="$HOME/.local/share/telegram-study-logger/runtime/bin/python"
"$TGSTUDY_PY" -m tgstudy uninstall
```

Wait until the processes stop (up to one minute), then install the new source
version with Rust available, or install its matching wheel:

```bash
"$TGSTUDY_PY" -m pip install --upgrade 'git+https://github.com/Lephiziel/telegram-study-logger.git'
"$TGSTUDY_PY" -m tgstudy speech auto --model en-ru-uk --languages en,ru
"$TGSTUDY_PY" -m tgstudy asr prepare
"$TGSTUDY_PY" -m tgstudy sync
"$TGSTUDY_PY" -m tgstudy install
```

`asr prepare` downloads and validates the three pinned models and initializes the
runtime. `asr prepare --offline` checks the same installation without downloads.
Normal recognition reuses verified files locally.

Existing transcripts are retained. To reprocess today's recordings explicitly:

```bash
"$TGSTUDY_PY" -m tgstudy retranscribe --today
```

For several chats, a particular message needs both IDs:
`retranscribe --chat-id -1001234567890 --message-id 123`.
`retranscribe --days 7` selects seven calendar dates; `--days 0` selects the
stored history. The `--unexpected-languages` filter only finds unexpected
languages recorded in metadata, not every foreign phrase in Latin letters.

## Add a personal practice channel

```bash
"$TGSTUDY_PY" -m tgstudy chats add --days 7 --own-posts
"$TGSTUDY_PY" -m tgstudy sync
"$TGSTUDY_PY" -m tgstudy chats list
```

Search by channel name and select its number. The current conversation stays
connected. `--own-posts` is only for a personal channel containing your own
material: Telegram often identifies the channel as sender, so non-forwarded
posts are explicitly marked as your output. Omit the flag for shared channels;
the menu asks about authorship. Copied/AI-generated text cannot be detected.

Each chat has its own output folder and history checkpoint. `chats remove ID`
disconnects a chat while keeping its archive; the last chat cannot be removed.
A single account session and ASR model serve all chats. ASR queues alternate
between chats, and one inaccessible channel does not stop another's background
history synchronization.

## Capture modes and files

| Mode | Command | Maintained view |
| --- | --- | --- |
| Daily | `mode daily` | `today.md`, `today.jsonl`, dated files |
| Rolling history | `mode history --days 7` | `history_7_days.md` / `.jsonl`, dated files |
| All available history | `mode history --days 0` | `history_all.md` / `.jsonl` |

N days means today plus N−1 previous local calendar dates. The initial import
floor is saved so offline days are backfilled after restarting the PC. The
watcher starts at login, checks Telegram every three seconds, and runs the
worker while Telegram is open. History also refreshes every 60 seconds.

The default output location is `Documents/TelegramStudy/<chat ID>/`.
`chats list` shows actual paths. `chat.json` describes the chat and current
settings; each JSONL line contains message ID, author, timestamps, media type,
original duration and separate text/transcript fields. ASR text is not
user-written text. The logger does not calculate Input/Output minutes.

Transcripts carry per-message `transcript_source`. Segment metadata includes
original timestamps, language, raw text, retries and confidence availability.
Changing models does not relabel an earlier Whisper transcript.

## Ordinary videos and vlogs

```bash
"$TGSTUDY_PY" -m tgstudy videos on
"$TGSTUDY_PY" -m tgstudy sync
```

Voice messages and video notes are always eligible for ASR. Ordinary video
attachments are opt-in, for all connected chats including incoming messages.
YouTube/Reels link previews remain links. `videos off` removes ordinary-video
ASR from regenerated exports but keeps captions/links.

The default file limit is 100 MB. Change `max_media_mb` in the local config with
the logger stopped if larger vlogs are required. Downloads have their own queue;
the private media cache retains files for seven days since last use, up to 1 GB
by default. A file deleted before its first download cannot be recovered.

## Maintenance commands

Use the installed runtime Python as above. On Windows PowerShell, use
`& "$env:LOCALAPPDATA\TelegramStudyLogger\runtime\Scripts\python.exe"`.

| Command | Purpose |
| --- | --- |
| `status`, `paths` | Process state, per-chat sync status and directories |
| `install`, `uninstall` | Enable/disable startup and stop processes |
| `sync [--chat-id ID]` | Catch up immediately |
| `asr prepare [--offline]` | Prepare/check TinyASR |
| `speech auto --languages en,ru` | Mixed English/Russian capture |
| `speech ru` | Fixed Russian; `en` and `uk` also supported by the pack |
| `videos on`, `videos off` | Ordinary-video policy |
| `retry` | Retry failed jobs |
| `export` | Rebuild stored exports |
| `export --days 7 [--chat-id ID]` | Import and transcribe a one-off period |
| `settings` | Capture-mode menu, retaining the account |
| `setup` | Initial configuration or replacing the primary chat |

Mode, speech and video settings apply to all connected chats. Maintenance
commands pause/resume the worker and keep the prior startup choice; `settings`
and `setup` enable startup. Stop with `uninstall` before `setup` or manual config
edits, then use `install`. On Linux, startup prefers a user systemd service,
falling back to XDG Autostart. Custom window managers need working startup
integration; `systemctl --user status telegram-study-logger.service` checks it.

---

## Limits and privacy

ASR is local; the native runtime has no network code. The selected model files
are downloaded from the pinned upstream repository. Telegram API connections
are still needed to receive messages and media. Login code and 2FA password
are not stored; `account.session` grants account access and must stay private.

No messages are sent, forwarded to bots or marked read. Deletions are not
mirrored to the archive. The latest 200 messages are rechecked for offline edits;
older edits need a deeper explicit import. Secret chats and Telegram Web process
detection are not supported. Separate computers do not merge their databases.

Telegram Desktop proxy settings are not inherited by the separate API session.
Model downloads support HTTP/SOCKS proxy environment variables through HTTPX.
The session/journal and export folder are not additionally encrypted.

## Development

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m pytest -q
cargo test --offline --locked --manifest-path native/Cargo.toml
```

Rust is required for a source build; `TGSTUDY_CARGO` can name a non-default cargo.
The three-OS CI builds platform wheels. The separate real-speech job uses
synthetic Piper recordings; the production runtime does not depend on Piper or
ONNX Runtime. See [VALIDATION.md](VALIDATION.md) for what was actually tested.
