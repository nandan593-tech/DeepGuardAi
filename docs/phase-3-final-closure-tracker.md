# Phase 3 Final Closure Tracker

## Executable evidence

| Area | Status | Evidence |
|---|---|---|
| Backend suite | PASSED | 59 tests passed on 2026-12-23 with an isolated temporary SQLite database |
| Run All Available Tests | PASSED | 11/11 allowlisted smoke checks passed on 2026-12-23 |
| Frontend build | PASSED | Vite/TypeScript build passed |
| Application-root monitoring provider | IMPLEMENTED | Provider mounted outside routes |
| Monitoring session persistence | PASSED | SQLite session and timeline API |
| Monitoring retained media | PASSED | Multipart stop upload and SHA-256 download |
| Workspace persistence | PASSED | Independent audio/video/transcription provider |
| Analysis jobs | PASSED | SQLite job CRUD and cancelled/running smoke |
| Analysis history | PARTIAL | Database records and media endpoints exist |
| Browser live continuity | MANUAL REQUIRED | Browser automation not available |
| Chrome tab/popup continuity | MANUAL REQUIRED | Chrome permission/browser execution unavailable |
| STT | PARTIAL | faster-whisper loaded; tone test inconclusive |
| Facial attribution | PARTIAL | Model-derived PNG endpoint verified |
| Frame analysis evidence/UI | IMPLEMENTED, NOT ACCEPTED | Per-frame scores, timestamps, quality, latency, face boxes, sampling-depth controls, charts and on-demand attribution; see the frame-analysis report |
| Frame analysis targeted tests | PASSED | 9 focused tests passed after full-resolution face detection and attribution-hook changes |
| Video API integration | PASSED | Real local-model `POST /analyze/video`: HTTP 200, inconclusive assessment, six sampled frames; isolated temporary SQLite |
| Video attribution API | PASSED | Real model-gradient API response: `ATTRIBUTION_DERIVED`; no history write |
| Frame analysis browser verification | PASSED | 6/6 usable frames, 6 actual thumbnails, 8 chart panels, playback seeking and on-demand attribution; test record removed and prior history preserved |
| Frame analysis reports | PASSED | JSON/Markdown/PDF generated from saved actual 20-video inference output; PDF chart page visually inspected |
| PDF/report controls | PARTIAL | Reports page and generated PDF verified; remaining non-video PDF/report controls unchanged |
| ONNX | PARTIAL | Export/parity one-sample evidence |
| INT8 | BLOCKED | `Expected mul_2 to be an initializer` |
| AI accuracy | NOT ACCEPTED | Audio smoke: 0.80 balanced accuracy; video smoke: 0.45 balanced accuracy, 0.90 FPR; neither is an independent held-out evaluation |

## Current score-rendering correction

Missing evidence is now returned as a null score and inconclusive classification for silent audio/no-face video. Fusion omits absent or invalid evidence instead of substituting neutral scores. OpenCV is pinned to 4.x because the previous OpenCV 5 installation lacked the Haar cascade API and triggered full-frame fallback inference. Video face-crop inference now runs but the measured 20-sample smoke remains unacceptable (90% false-positive rate); no phase acceptance is claimed. See [`result-ui-and-ai-output-correction-report.md`](./result-ui-and-ai-output-correction-report.md).
