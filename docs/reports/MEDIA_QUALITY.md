# Media Quality and Tolerance Matrix (H11-T03)

- Date: 2026-12-31 (UTC)
- Host: Linux x86_64 (gVisor), Python 3.12.3, CPU only
- Tool: FFmpeg / ffprobe 7.0.2-static (`/opt/freebuff/ffmpeg/bin`)
- Script: `omnifile/scripts/media_quality.py`
- Raw evidence: `artifacts/test-reports/local-tools/20261231-media/media-matrix.json`
  (local only, not committed)
- Result: **PASSED** — 22 rows, 0 problems
- Automated checks: `omnifile/tests/test_media_adapter.py` (including the new
  `test_audio_video_codec_decode_and_duration_tolerances`) and
  `omnifile/tests/test_e2e.py::test_e2e_real_media_pipeline`

## Method

Each row runs a real conversion through `JobManager` with isolated storage.
The output is checked with `ffprobe -show_format -show_streams` and, for video
and frames, `-count_frames`. Every output is decoded from start to end with
`ffmpeg -v error -i OUT -f null -` (exit code 0, stderr empty). Audio duration
tolerance is 0.25 s against the 0.5 s WAV source (0.8 s video source). Frames
extracted from video must keep the source size 64x48.

## Audio results (source: 0.5 s sine WAV, 44.1 kHz, mono)

| Route | Codec | Rate (Hz) | Channels | Duration (s) | Delta (s) | Decode | Lossiness |
| --- | --- | --- | --- | --- | --- | --- | --- |
| wav -> mp3 | mp3 | 44100 | 1 | 0.5486 | 0.0486 | pass | lossy |
| wav -> flac | flac | 44100 | 1 | 0.5 | 0.0 | pass | lossless |
| wav -> aac | aac | 44100 | 1 | 0.5341 | 0.0341 | pass | lossy |
| wav -> m4a | aac | 44100 | 1 | 0.5 | 0.0 | pass | lossy |
| wav -> ogg | vorbis | 44100 | 1 | 0.5 | 0.0 | pass | lossy |
| wav -> opus | opus | 48000 | 1 | 0.5065 | 0.0065 | pass | lossy |

- `flac -> wav`: decoded PCM SHA-256 equals the source WAV PCM. FLAC is
  byte-exact at this sampling format.
- `libopus` always encodes at 48 kHz; the tool normalizes the rate and the
  stream reports 48000 Hz. This is a codec property, not a defect.
- All lossy audio targets are marked `lossy` in the capability matrix; the
  job reports the lossiness and requires `--allow-lossy`.

## Audio extraction from MP4 (source: 0.8 s 64x48 10 fps H.264/AAC clip)

| Route | Codec | Streams | Duration (s) | Delta (s) | Decode |
| --- | --- | --- | --- | --- | --- |
| mp4 -> mp3 | mp3 | audio | 0.862 | 0.062 | pass |
| mp4 -> flac | flac | audio | 0.8127 | 0.0127 | pass |
| mp4 -> aac | aac | audio | 0.8359 | 0.0359 | pass |
| mp4 -> m4a | aac | audio | 0.812 | 0.012 | pass |
| mp4 -> ogg | vorbis | audio | 0.8127 | 0.0127 | pass |
| mp4 -> opus | opus | audio | 0.8192 | 0.0192 | pass |

The extracted file contains only an audio stream (no video stream).

## Video results (source: 0.8 s 64x48 10 fps, 8 frames, H.264/AAC MP4)

| Route | Container | Video codec | Audio codec | Size | Frames | Duration (s) | Delta (s) | Decode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mp4 -> mkv | matroska,webm | h264 | aac | 64x48 | 8/8 | 0.835 | 0.035 | pass |
| mkv -> mp4 | mp4/mov family | h264 | - | 64x48 | 8 | - | - | pass |
| mp4 -> mov | mov/mp4 family | h264 | aac | 64x48 | 8/8 | 0.812 | 0.012 | pass |
| mov -> mp4 | mp4/mov family | h264 | - | 64x48 | 8 | - | - | pass |
| mp4 -> avi | avi | mpeg4 | mp3 | 64x48 | 8/8 | 0.9 | 0.1 | pass |
| mp4 -> webm | matroska,webm | vp9 | opus | 64x48 | 8/8 | 0.82 | 0.02 | pass |
| mp4 -> mkv (stream_copy) | matroska,webm | copy | copy | - | - | - | - | pass |

Frame count matches the source (8) for every video target. AVI duration grows
0.1 s because of MPEG-4/MP3 frame granularity; it stays inside the 0.25 s
tolerance.

## Frame extraction and options

| Route | Option | Operation | Codec | Size | Frames | Decode |
| --- | --- | --- | --- | --- | --- | --- |
| mp4 -> png | `frame_time=0.2` | frame_extraction | png | 64x48 | 1 | pass |
| mp4 -> jpg | `frame_index=2` | frame_extraction | mjpeg | 64x48 | 1 | pass |

Other option checks are in `tests/test_media_adapter.py`: `bitrate`,
`sample_rate`, `channels`, `quality`, `normalize` (loudnorm), `codec`,
`audio_codec`, `preset`, `crf`, `scale`, `fps`, `include_audio`,
`stream_copy`, `map_all`, `audio_stream`, `subtitle_stream`, and invalid
option values. Multi-audio and subtitle stream mapping and container metadata
are tested with a synthesized MOV file (`mov_text` subtitle, title tag).

## Limits

- Samples are synthetic (sine tone, FFmpeg testsrc pattern); no real music,
  camera footage, variable-frame-rate, HDR, 10-bit, or multi-hour files were
  measured.
- Quality loss for lossy targets is checked by codec, duration, stream layout
  and decode success. No PSNR/SSIM or listening test was done for audio/video.
- FFmpeg 9 behavior (different filter table and loudnorm sample format) is
  covered by unit tests and Windows Server CI only; the local matrix used
  FFmpeg 7.0.2-static.
- Windows 10/11 with FFmpeg was not tested (no Windows host).
- Subtitle remuxing into Matroska/WebM and audio stream selection by index
  beyond the unit cases were not part of this matrix.
