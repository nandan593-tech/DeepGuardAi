# Audio Format Support

## Verified uploads

The following valid generated files returned HTTP 200 and reached the AI inference pipeline:

- WAV
- MP3
- M4A
- AAC
- FLAC
- OGG
- OPUS
- WEBM
- AIFF

## MIME handling

Browser MIME values are not authoritative. The endpoint now reads file content first with libsndfile/SoundFile and falls back to the bundled portable FFmpeg binary for container formats.

Valid MP3 content sent as `text/plain` also reached inference successfully.

## Conversion

Native or FFmpeg-decoded audio is passed to the existing preprocessing pipeline for:

- Mono conversion
- 16 kHz resampling
- Voice activity analysis
- 16-bit equivalent PCM

## Negative tests

- Empty file: HTTP 400 `EMPTY_FILE`
- Corrupt/truncated audio: HTTP 400 `UNSUPPORTED_OR_CORRUPT_AUDIO`
- Text payload: HTTP 400 structured audio validation error

## Limitations

- AMR generation could not be validated with the bundled FFmpeg build.
- AAC, OPUS and container support are verified through generated fixtures where listed above.
- Live platform/container support remains platform-dependent.
