# Validation

## Version 0.6.0 — 2026-12-29

- Replaced production Whisper with the official Telegram TinyASR Rust runtime,
  pinned to upstream c2e03f26442ab2e4b9e14c3919a85eede2f86d84 (API 10,
  Apache-2.0). Vendored source builds offline with no Cargo registry dependencies.
- The default en-ru-uk pack, TinyLID and Silero VAD total 37.4 MiB compressed.
  Downloads verify pinned compressed and decompressed SHA-256 values before use.
- Linux: 134 fast tests passed, with five opt-in inference cases skipped. Tests
  cover legacy configuration and database migration, mixed historical/new export
  provenance, invalid audio, corrupt downloads and offline cached operation.
- All five real TinyASR inference regressions passed locally in 32.39 seconds:
  English-to-Russian and Russian-to-English OGG/Opus and MP4/AAC, plus a long
  English-to-Russian-to-English recording retaining all five repeated utterances.
  Piper synthesis disables both noise scales and must be byte-identical across
  two passes. Inference ran with socket/connect syscalls denied and warmed caches.
- The native runtime built successfully; its JSON escaping unit test passed.
  The Linux wheel includes the native library and upstream license/attribution.
- TinyASR API 10 accepts one language per decode. Host-side TinyLID/VAD language
  regions retain the logger's multilingual routing and tail-coverage recovery.
  TinyASR does not return word confidence: exports explicitly mark this unavailable.
- Existing Whisper transcripts retain their source label. Updating does not
  reprocess messages or delete the user's accounts, chats, exports or old caches.
- These are synthetic regression checks, not a general accuracy comparison with
  Whisper or measurements on the user's own recordings. Short language switches
  remain difficult. Three-platform builds and real inference also run in CI;
  consult the linked pull request for their current result.


## Version 0.5.0 — 2026-10-19

- Linux: 125 fast tests passed; the five opt-in real-model inference tests were
  skipped locally and are exercised by the dedicated GitHub Actions job.
- Added coverage for legacy configuration, independent per-chat import floors and
  persisted cursors, reconnect/deduplication after reloading the configuration,
  and separate Markdown/JSONL exports with overlapping message IDs.
- Exercised live message routing, an ignored unselected chat, voice/video-note
  processing with the same message ID in two chats, media cache isolation, caption
  edits retaining transcripts, and explicit authorship for personal channel posts.
- Tested adding a channel using an existing authenticated session, rejecting a
  duplicate, safe chat removal/promotion while retaining archives, and requiring
  a chat ID before reprocessing a particular message in a multi-chat setup.
- Ran the background multi-chat lifecycle with both chats available and with one
  channel unavailable; the remaining chat synchronized, status included both
  chats, and stop/disconnect completed cleanly.
- Built the 0.5.0 wheel. Tests use fake Telegram connections and an ASR stub; an
  actual private channel and the user's local installation were not accessed.
- Windows, macOS and Linux passed the original 121-test multi-chat suite in CI.
  The real-ASR PR job exposed a lost greeting despite a passing push run of the
  same commit. Piper's default noise produced different test waveforms per run.
- Speech fixtures now disable both Piper noise scales and require two synthesis
  passes to be byte-identical. Both spellings of the homophone Aiden/Aidan are
  accepted; retaining the greeting and spoken name remains mandatory. Added a
  stronger check for the start of the Russian phrase too.
- Added two failing-before/passing-after regression cases for a delayed language
  vote selecting a pause after the new-language introduction. Boundary refinement
  now considers the full four-second language-detection context instead of only
  1.5 seconds. The Whisper model and decoder settings are unchanged.
- Offline replay of the retained synthetic long recording exposed another loss:
  a 17-second English clip containing two utterances returned only the first
  eight seconds. Long clips now compare their decoded tail against VAD speech;
  if at least one second of voiced audio is uncovered, they are re-decoded in
  smaller partitions with bounded retry depth. The original hypothesis is
  discarded to avoid duplicates; trailing silence does not trigger recovery.
  Recovered segments include `coverage_retried` in JSONL metadata.
- Failed real-ASR jobs retain synthetic WAV/OGG/MP4 files, per-chat databases,
  language boundaries and JUnit results as a seven-day diagnostics artifact.
  Check [PR #1](https://github.com/Lephiziel/telegram-study-logger/pull/1) for the
  latest three-platform and real-ASR results; historical failures remain below.

## Version 0.4.1 — 2026-10-06

Tested locally on Linux x86_64 with Python 3.12.14. Updated for version 0.4.1.
The same test suite also runs natively in the repository's three-OS GitHub Actions matrix.

## Passed

- 109 fast pytest checks (five model inference tests skipped in the fast suite),
  including real Telethon message objects (voice/video note/video),
  durable SQLite jobs, deduplication, media replacement, caption edits, per-chat
  isolation, timestamps, JSONL/Markdown exports, history/event checkpoint ordering,
  retries, file-size limits, and platform-specific startup file generation.
- Added tests for calendar-day periods (including 23/25-hour DST dates), full-day
  midnight boundaries, daily rollover with no messages, late transcription into
  yesterday's archive, rolling history windows, old configuration migration,
  maintenance lock release, and watcher pause/configuration reload/restart.
- System timezone detection, UTC fallback when unavailable, and preserving the
  timezone of an existing installation.
- A reboot scenario closes/reopens the SQLite database and catches up 391 offline
  messages, beyond the 200-message recent-edit window, without duplicates or a
  live event skipping the history checkpoint. Interrupted imports resume safely.
- Linux systemd startup generation, migration from XDG, uninstall, and XDG fallback
  on service enable failure. Tests mock all startup side effects.
- Upgrade mode selection retains the initial capture floor. Manual sync uses the
  existing session and exports messages without requiring a desktop watcher.
- Multilingual options bypass an old forced-English setting, preserve returned
  Russian/mixed text, upgrade named English-only models, and reject custom
  English-only models in multilingual mode. These are configuration/contract
  tests with a test recognizer, not Russian speech quality measurements.
- Reprocessing clears only speech results in the requested range and queues them
  again, retaining original text and other dates.
- Export tests explicitly read UTF-8 on every OS. The initial Windows CI run
  found that three tests incorrectly used Windows' default encoding; production
  export writing/reading already used explicit UTF-8.
- A one-off historical import with a test client verifies that older voice messages
  are fetched/transcribed/exported while the configured daily mode and continuous
  history checkpoint remain unchanged.
- Real PyAV encoding and faster-whisper decoding of OGG/Opus and MP4 with a video
  stream and an AAC audio stream.
- Bundled ONNX voice activity detector on silence.
- Ruff checks for syntax/import defects and import ordering.
- `bash -n` for Linux and macOS installation scripts.
- Python package wheel build, dependency import checks, CLI help, and `pip check`.
- Real CPU/int8 inference with Whisper `tiny.en` on the public JFK speech fixture
  from OpenAI's Whisper repository. The same sample was re-encoded to OGG/Opus and
  MP4, passed through the actual `Worker.process_job` and `Transcriber.run`, stored
  in SQLite, and exported to daily Markdown and JSONL. Both media types produced
  English transcripts containing the expected words “ask” and “country”.

Speech fixture:
https://github.com/openai/whisper/blob/main/tests/jfk.flac

## Watcher shutdown recovery in 0.4.1

The 0.4.1 GitHub Actions matrix passed all 109 fast checks on Windows,
macOS and Linux. A separate Linux subprocess exercise started the watcher twice
and delivered a real SIGTERM each time, verifying graceful worker shutdown and
successful next startup with a stale stop file from the previous version.

**The full 0.4.1 workflow is not green.** Its independently regenerated synthetic
speech produced inconsistent recognition of the greeting/name on two inference
attempts (2/5 and then 5/5 failed). The first run missed “Hello” in one case and
returned “Aidan” instead of the test's exact “Aiden”; the second returned other
variants and failed the long clip's initial greeting assertion. Speech code and
dependency versions match the previously successful 0.4.0 run. This is an
unresolved ASR/fixture stability limitation, not a watcher startup failure; the
shutdown patch does not claim to fix it. Earlier speech measurements below are
historical results, not a claim that the current inference checks passed.

Workflow: https://github.com/Lephiziel/telegram-study-logger/actions/runs/37499984165

Three new regression cases fail on 0.4.0 and pass after the fix. They simulate
SIGTERM and SIGINT followed by a second watcher start, plus a stop file left by
a previous process. They verify that Telegram's worker starts again, is stopped
gracefully, and a fresh uninstall request still stops the live watcher.
Signals, processes and sleep are mocked; these are lifecycle regression tests,
not a physical power-cycle test on the user's PC. The fix retains
`Restart=on-failure` and does not change the speech pipeline.

## Study profile and durable media in 0.4.0

- Language votes are ranked only within the configured expected languages. Tests
  reproduce Portuguese/Romanian votes that outrank English/Russian, and verify
  they cannot select a third decoder language. Unexpected votes and forbidden
  scripts trigger one stricter retry; unresolved/low-confidence words are marked
  `[unclear]` with their raw hypotheses and probabilities retained in JSONL.
- A contract test preserves the recognizer's exact grammar errors, profanity,
  fillers, and repetitions. This verifies absence of a rewriting stage; it does
  **not** prove Whisper itself never normalizes natural speech.
- Bounded recognition chunks cover a 72-second timeline with and without pauses.
  Adjacent chunks preserve offsets and have no missing core intervals.
- All four real OGG/MP4 inference tests passed on the new speech profile locally.
  A fifth real test passed on a recording longer than 60 seconds, with long
  English → Russian → English regions: all five occurrences of "test voice
  message" survived, the Russian middle remained Cyrillic, and the final English
  sentence followed it. Instrumentation verified every ASR clip was at most
  19 seconds including context. These fixtures use synthetic speech and disable
  confidence masking to measure ASR coverage; masking has separate contract tests.
- A real Telethon webpage preview exposes `message.video` but is exported as a
  link, without a media job, even when attached-video ASR is enabled. Disabling
  videos removes their previous ASR results without changing captions or voices.
- Tests prefetch a voice, remove its Telegram metadata, restart the worker, and
  recognize the cached bytes. Failed ASR also resumes from cache without Telegram.
  Concurrent prefetch/ASR downloads once, partial downloads are discarded, edited
  media and different chats cannot share a cache identity, and expiry/size pruning
  protects active files. Telegram downloads still use a test client, not a live account.
- Selective reprocessing tests keep good transcripts and queue only unexpected
  language metadata or a requested message ID.
- The supplied Markdown export confirmed the reported symptoms. Its original
  voice/video files were not available, so exact results for those recordings
  have not been measured. No private export or original audio is in the repository.

## Historical bilingual regression in 0.3.1

The old 30-second-window decoder reproduced a lost language portion on synthesized
English/Russian speech: an English-first sample retained only English; a
Russian-first sample also retained only English. Six-second decoder windows
returned both languages but still lost English boundary words. Local language
regions and explicit per-region decoding resolved these tested failures.

- Four actual CPU/int8 Whisper `small` tests passed in 123 seconds locally:
  English → Russian and Russian → English in both OGG/Opus and MP4/AAC with a
  video stream. Piper `en_US-lessac-medium` and `ru_RU-irina-medium` generate the
  speech in a developer-only fixture; they are not runtime dependencies.
- The actual `Worker.process_job` downloads fixture media through a test Telegram
  client, decodes and recognizes it, stores it in SQLite, and exports daily
  Markdown and JSONL. Assertions require the English greeting, "test voice
  message", "beginning is saved", Russian "говорить по-русски", "обе части
  сообщения", and "расшифровке", in the original order and without duplicated
  sentences. Temporary media cleanup is also checked.
- Fast tests cover language changes at multiple offsets in a 24-second timeline,
  both language orders, repeated switches, silence, word ownership in overlapping
  clips, original timestamps, and preserving a greeting after a real pause.
- A separate Linux GitHub Actions job runs the four real inference tests. The
  Windows/macOS/Linux matrix runs the fast suite. Only synthesized test media and
  public models are downloaded; no Telegram credentials are needed.
- The original user's 24-second voice message was not supplied as audio, so its
  exact recognition result has not been verified.

To reproduce, install `.[test,speech-test]` and run:

```bash
TGSTUDY_REAL_SPEECH=1 TGSTUDY_SPEECH_CACHE="$PWD/.speech-test-cache" \
  python -m pytest tests/test_speech_inference.py -q
```

Test voice models:
https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium
https://huggingface.co/rhasspy/piper-voices/tree/main/ru/ru_RU/irina/medium

## Dependency compatibility fix

PyAV 19.0.1 removed the `metadata_errors` argument used by faster-whisper 1.2.1.
Real decoding tests detected this failure. This release pins faster-whisper 1.2.1
and PyAV 16.1.0; the real OGG/MP4 tests and inference then passed.

## Not verified here

- A live Telegram account login, authorization, network download, and update stream:
  these require the owner's API credentials and one-time login on their computer.
  Telegram interactions in automated worker tests use a test client, while message
  metadata uses actual Telethon types.
- A user's interactive install and startup after an actual OS login on any OS.
  Startup-file generation is tested, including on native GitHub Actions runners;
  this is distinct from launching Telegram in a real desktop session.
- General Whisper accuracy across natural multilingual accents, very rapid
  switches, isolated foreign words, long recordings, and every supported hardware
  configuration. The bilingual tests use synthesized speech and `small`, which
  is also the setup default; they are regression checks, not an accuracy benchmark.
- Native installers, signed application bundles, Windows ARM64/32-bit, and Telegram Web.

This is an initial runnable source release. `README_RU.md` includes the local
installation and live account acceptance steps. The archive contains no API
credentials, session, private chat export, or downloaded model.
