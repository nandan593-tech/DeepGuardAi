# Phase 1–3 Master Closure Tracker

**Updated:** 2026-12-23  
**Overall acceptance:** **NOT CLOSED**. This tracker separates code presence from measured behavior. A working prototype is not a validated detector.

## Current iteration closure

| Requirement area | Status | Evidence / remaining work |
|---|---|---|
| Missing audio/video score handling | Fixed and tested | Silent/no-face evidence is inconclusive with a null score; missing fusion evidence is omitted |
| Valid measured zero preservation | Fixed and tested | Fusion regression test asserts an actual `0.0` stays `0.0` |
| Video face detection runtime | Runtime fixed | OpenCV 5 lacked the required Haar API; pinned to OpenCV 4.x and verified real face-crop inference |
| Video model performance | **Not acceptable** | 20-sample smoke: 0.45 balanced accuracy, 0.80 recall, 0.90 FPR, 0.45 AUC |
| Audio model performance | Smoke only | 20-sample smoke: 0.80 balanced accuracy, 0.60 recall, 0.00 FPR; not independently validated |
| Responsive result panel | Browser-tested | No document/card overflow at 320, 375, 768, 1024, 1280, 1440 px after resize settles; latest phone-size capture confirms legible score and gauge |
| Browser light theme | Not verified | Dark theme used for the captured analysis view |
| PDF analytical graph support | Implemented, partial verification | Generated two-page phase report visually/textually verified with measured-results chart; historical session PDF/media parity still requires tests |
| Lip-sync request routing | Isolated browser path verified; production rollout blocked | Current source served on isolated port 8081 returns readiness `READY`; isolated browser POST to `/analyze/lipsync` returned HTTP 200 with the result rendered. Production port 8080 health returns 200 but `/lipsync/readiness` returns 404. Production was not restarted because the previous inspection found queued work and active monitoring sessions; preserve that process and its records. |
| Lip-sync evidence and visuals | Experimental only | The previous browser response's `NO_FACE_DETECTIONS` was a worker diagnostic bug: upstream SyncNet discards detections when it cannot produce a usable track. Corrected worker/browser runs: 148 actual S3FD boxes on 130/130 frames; zero tracks accepted because the continuous candidate averages 63.9×88.5 px, below the unchanged 100 px minimum. Isolated browser returned HTTP 200 and rendered a real S3FD box at 1920×1080 preview frame 0; no console errors. Pipeline took 31,774.3 ms in browser; no offset/LSE result was produced. Hindi/Telugu switching retained the result and overlay. No validated synchronization score, suspicious interval, or authenticity verdict is provided. |
| Lip-sync reports | Generation implemented; native download unverified | PDF output code includes measured waveform/timeline and SyncNet diagnostics. Browser clicks on JSON and PDF download controls emitted no native download event; no saved file or file integrity/content is claimed. |
| Frontend build | Passed with warning | `npm run build` ran TypeScript `tsc -b` and Vite successfully; Vite reported the existing main chunk exceeds 500 kB. |
| Regression suite | Passed | 84 backend tests against isolated test databases |
| All Available system checks | Passed | 11 allowlisted checks, 0 failed; smoke-only inventory (below) |

## Phase 1 — backend and local audio MVP

**Status: PARTIAL — do not mark accepted.**

| Area | State | Notes |
|---|---|---|
| FastAPI health/readiness, uploads, validation, SQLite, local-only defaults | Implemented and smoke-tested | Runtime health and model-readiness checks passed |
| Real audio inference | Implemented; limited evaluation | Audio checkpoint is available; actual 20-sample subset metrics are in `evaluation/audio-metrics.json` |
| Silence/insufficient evidence | Corrected | No voice score is represented as neutral risk |
| Sliding windows | Corrected | Final overlapping window covers the clip tail; actual window scores returned |
| Streaming WebSocket | Implemented; smoke-tested | Does not establish low-latency, long-duration browser performance |
| Upload limits/privacy | Implemented | Original-media retention remains opt-in |
| Independent accuracy validation | Open | No separate final test corpus or cross-generator protocol |
| Quantized ONNX parity/performance | Blocked/partial | INT8 failure remains `Expected mul_2 to be an initializer`; quantized inference is not enabled |

## Phase 2 — video and multimodal capabilities

**Status: PARTIAL — not validated for consequential decisions.**

| Area | State | Notes |
|---|---|---|
| Video face localization and frame model | Runtime repaired; poor measured performance | OpenCV 4.14 face crops execute; 20-sample smoke has 90% FPR and 0.45 AUC |
| Video genuine/synthetic accuracy | Failed acceptance target | Do not deploy as a reliable detector; find a suitable licensed detector and independently validate |
| Speaker similarity | Implemented experimentally | Similarity is not identity verification; consent and independent speaker benchmark remain required |
| Lip-sync | Experimental measurements only | SyncNet V2 produces raw alignment diagnostics only. Corrected worker evidence confirms S3FD detections are present in the sample's first five seconds, but the candidate does not pass SyncNet's existing face-size gate; no track measurements are produced. Audio-coverage guards remain in place. Browser verification of the new box overlay, controlled offset evaluation, a validated offset benchmark, and a manipulation detector remain open; the user-facing assessment stays inconclusive. |
| Multimodal risk fusion | Corrected for absent evidence | Heuristic, quality-weighted score is not calibrated; formal joint evaluation remains open |
| Scam intelligence | Rule/indicator service | Indicator detection is not a determination that a communication is a scam |
| English/Hindi/Telugu transcription | Local model path exists | Actual language-wise reference transcripts, language identification, timestamps, WER/CER and live incremental validation remain open |
| Attribution/heatmaps | Partial | No validated explanation heatmap or robust facial identity attribution claim |

## Phase 3 — dashboard, persistence, browser, and reporting

**Status: PARTIAL — browser and extension acceptance remains open.**

| Area | State | Notes |
|---|---|---|
| Premium analysis result component | Implemented | Actual score, evidence coverage, model/version, durations, real per-window/per-frame score graph, expandable limitations |
| Responsive layout | Tested at six target widths | No card/document overflow in the tested result view; not an audit of every route/control |
| Live monitoring persistence | Implemented in existing code | This run did not validate real microphone navigation/refresh continuity end-to-end |
| Analysis history and retained media | Existing implementation | Playback seeking/speed/volume, audio/video sync and media checksums not fully revalidated here |
| Historical waveform/risk/confidence PDF | Implemented in UI helper | Renders only persisted arrays; verify complete session PDF visually and compare against DB/JSON |
| Chrome extension | Manifest check passed | Real tab switching, popup close/reopen, website synchronization, permission withdrawal and notification delivery need Chrome verification |
| Test center | 11 predefined smoke checks passed | Not a substitute for backend pytest or browser/extension tests |
| Evaluation report synchronization | Fixed | Evaluation JSON and `results.csv` now receive the latest measured results |

## All Available system check inventory

Executed by `POST /testing/run` with `{"type":"all"}`. Actual run: **11 passed, 0 failed, 0 skipped**.

1. Backend health
2. Audio model readiness
3. Video model readiness
4. Database persistence
5. Evaluation metrics API
6. Extension manifest exists
7. STT readiness
8. Privacy status
9. History persistence
10. Analysis job lifecycle (creates a queued smoke job)
11. Monitoring session lifecycle (creates a session)

These are readiness/smoke checks. They do not execute all pytest cases, run an audio/video quality benchmark, verify permissions, or exercise physical/browser playback. Test-created temporary job/session rows from this run were removed; the persisted test-run result is retained.

## Nine previously reported blockers

| Item | Status now | Closure evidence required |
|---|---|---|
| Browser route navigation continuity | Not verified end-to-end | Use actual monitoring session; confirm stream, waveform, timer, and saved history across route changes |
| Chrome tab switching | Not verified | Authorized Chrome session with tab capture permissions |
| Chrome popup continuity | Not verified | Close/reopen popup while capture is active and verify session state |
| Browser notification delivery | Not verified | Grant permission and verify an actual controlled notification in Chrome |
| Authorized retained audio playback/seek | Not verified in this run | Retain a consented test recording and verify audibility, seek and graph sync |
| Video playback/transcript synchronization | Not verified | Retained authorized audiovisual sample with timestamped transcript |
| Independent held-out evaluation | Not prepared | License-reviewed, deduplicated and group-split data, with final set kept untouched |
| Hindi/Telugu reference STT | Not validated | Authorized recordings and human references; report WER/CER by language |
| INT8 activation | Blocked | Resolve ONNX quantizer initializer error, establish parity and measure model size/latency/quality |

## Acceptance decision

Do not declare Phase 1, 2, or 3 complete and do not proceed to Phase 4 acceptance. The video model currently fails acceptable false-positive/AUC performance, the smoke datasets are not held out, and several required browser, extension, playback, language, compression, and quantization checks need actual evidence.
