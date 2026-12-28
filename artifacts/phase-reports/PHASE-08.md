# PHASE-08 — Audio and video engine (FFmpeg)

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Tool: FFmpeg/ffprobe 7.0.2-static found at `/opt/freebuff/ffmpeg/b6.1.1`. Probe reads `ffmpeg -version`, `-encoders`, `-decoders`; capabilities come from encoders actually present.
- Done: audio matrix WAV, MP3, FLAC, AAC, M4A, OGG, OPUS (WAV -> each, each -> WAV) with real ffprobe checks; bitrate, sample_rate and channels options; lossless/lossy lossiness and `--allow-lossy` gate.
- Done: video matrix MP4, MKV, MOV, AVI, WEBM (MP4 -> each, each -> MP4, each -> MP3 extraction) on a 0.6 s 64x48 clip with ffprobe stream/width/height checks; re-encode with CRF, scale and fps; `stream_copy` remux.
- Done: FFmpeg capabilities marked `verified=true` after the real tests passed; OPUS output accepted as Ogg container alias in validation.
- Files: `adapters/media.py`; tests `tests/test_media_adapter.py`.
- Bugs fixed: `stream_copy` command was missing the output path; audio lossiness for lossless-to-lossy was wrong (now LOSSY, needs opt-in).
- Benchmark: wav->mp3 0.097 s; mp4->mkv 0.189 s (1 s test clip).
- Limits: Windows cancel/process-tree not tested; subtitle stream options, multi-audio-track preservation, frame/thumbnail extraction and normalize option are not implemented; Docling video pipeline not tested.

## 2. Files created or changed
See the list in the section above and `git status` in the repository root.

## 3. Dependencies added or changed
Same as PHASE-02: `docling-slim[...]==2.159.2`, `pysubs2>=1.9,<2`, dev tools from D-001. External tools are optional and not Python dependencies.

## 4. Technical decisions
- Docling core is untouched; the product uses public API only (D-001).
- A route is `supported` only with an available probe and a passing automated test.
- Lossy and unknown-loss routes require `--allow-lossy`.
- External tools absent on the machine stay `unavailable`; fake-tool tests prove wiring only.

## 5. Commands run
```text
cd omnifile
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered
uv run --no-sync ruff check src tests
uv run --no-sync ty check src
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus
uv run --no-sync python ../artifacts/bench/run_benchmark.py
uv run --no-sync pip-audit --progress-spinner off
```

Root `UV_NO_SYNC=1 make validate` failed with `Failed to spawn: prek` (root dev tools are not installed in this container).

## 6. Tests and build
- Full suite: 128 passed, 0 failed, 0 skipped (FFmpeg present); line coverage 86%.
- Lint (`ruff check src tests`): pass. Types (`ty check src`): pass.
- Build/package: not run (no `uv build`); no commit or tag made.

## 7. Benchmark
See `docs/reports/BENCHMARK.md` and `artifacts/bench/baseline.json` (baseline on small synthetic files; no optimisation was claimed).

## 8. Problems, root cause, fix
- Stale `__pycache__` served old bytecode during tests; fixed by deleting `src`/`tests` `__pycache__` before final runs.
- OOXML required-member constant had wrong letter case (`[Content_TYPES].xml`); fixed to `[Content_Types].xml`.
- FFmpeg `stream_copy` command was missing the output path; fixed and retested.
- Batch manifest builder used a non-existent result attribute; fixed to read the stored item result JSON.
- Input hash was missing for rejected inputs in the manifest; fixed by recording the fingerprint on inspect failure.
- Audio lossiness for lossless-to-lossy conversion returned `potentially_lossy`; fixed to `lossy` (needs opt-in).
- Opus output uses the Ogg container; accepted as alias in validation.

## 9. Remaining limits and risk
See the phase section above, `docs/reports/WINDOWS_COMPATIBILITY.md`, `docs/security/THREAT_MODEL.md` and `docs/reports/RELEASE_CHECKLIST.md`.

## 10. Commit / resume point
BASE: branch `freebuff/41ee5608e33fffa80a00ae96`, base commit `cc6981bf`. No commit was made for this work; all changes are in the uncommitted worktree.
Next resume point: close the open release gates in `docs/reports/RELEASE_CHECKLIST.md` (Windows run, real optional tools, OCR validation, Pillow advisory, CI run, wheel build) and commit the worktree when approved.

## Second pass (2026-12-26)
- P08-T01-S02: probe records encoder/decoder counts, muxers, demuxers and filters (comma-separated container names split; e.g. `mov,mp4,...`); capabilities check target muxer and filter availability.
- P08-T02-S02: audio options `codec`, `quality`, `normalize` (`loudnorm`), with existing bitrate/sample_rate/channels; tests check ffprobe values and that an invalid codec is rejected.
- P08-T03-S02/S04: video options `codec`, `preset`, `audio_codec`, `audio_stream`, `subtitle_stream`, `subtitle_codec`, `map_all`; metadata copy with `-map_metadata 0`; multi-audio (2 tracks) and subtitle track preservation measured with ffprobe, plus `mov_text` subtitle in MP4 and `none` to drop subtitles.
- P08-T04-S02: frame/thumbnail extraction to PNG and JPG (`frame_time`, `frame_index`, `scale`, safe workspace naming) as `FRAME_EXTRACTION` capabilities, tested with Pillow reopen.
- P08-T04-S03 remains blocked: Docling video pipeline needs media models not installed.

## Later pass (2026-12-28)
- P08-T04-S03 done: Docling video pipeline tested for transcription and frame sampling only. Input `/tmp/asr/sample.mp4` (11.0 s, H.264 + AAC, JFK public-domain audio). Command `docling --from video --to md --asr-model whisper_tiny_s2t --video-frame-interval 3 ...` exited 0 in 5.78 s. Transcript text matches the speech; output has 4 PNG frames at 3 s interval. `whisper-s2t-reborn` 1.8.0 was installed in the test env only, not in package dependencies. The root `format-video` extra could not install here (`resemblyzer` -> `webrtcvad` needs `Python.h`); diarization was not tested. See `docs/reports/REAL_TOOLS.md`.
