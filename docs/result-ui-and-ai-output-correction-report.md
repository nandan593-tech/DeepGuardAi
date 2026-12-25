# Result UI and AI Output Correction

**Verification date:** 2026-12-23  
**Scope:** Result-card sizing, missing-score semantics, video preprocessing, evaluation reporting

## Confirmed defects and corrections

1. **Missing evidence appeared as a measured score.** Silent audio returned `0.5`; video with no usable face returned `0.5`; fusion filled absent modality scores with `0.5` and returned a neutral score of `50`. These values were passed through as ordinary results. Silent audio and video without face evidence now return a null model score and `INCONCLUSIVE`. Fusion now excludes missing, malformed, non-finite, and out-of-range values and returns a null overall score when there is no usable evidence. A measured zero remains zero.
2. **The video detector was not running in this Python environment.** The installed `opencv-python-headless 5.1.0.95` removed `CascadeClassifier`, while the service expected it and silently fell back to full-frame classification. The unbounded dependency allowed this incompatible major version. Requirements now constrain OpenCV to `>=4.11,<5`; OpenCV 4.14 was installed in the existing virtual environment. Face crops now use explicit `Real`/`Fake` model labels, with an unsupported label treated as an error rather than assuming an index.
3. **Audio windows could omit the tail of a clip.** Sliding-window generation now adds a final overlapping window at the end when needed, and audio class selection no longer defaults silently to class zero when labels are unsupported.
4. **Evaluation EER used nearest ROC-point distance.** EER now uses the ROC crossing with linear interpolation (or the closest point if there is no crossing). The evaluation API also synchronizes its actual measured modality results to `evaluation/results.csv`.
5. **Result-card layout depended on fixed minimum columns.** The gauge and result summary now use zero-minimum grid tracks, a card-width container breakpoint, wrapping text, and responsive chart sizing. The gauge uses proportional 0–30, 30–60, 60–80, and 80–100 arcs. Display thresholds are explicitly provisional; uncalibrated model scores are not described as probabilities. Missing results show a dash, and zero is not rounded away.

## Browser and API evidence

- The local video UI analyzed `datasets/video/synthetic/fake_001.mp4` with the current backend. It displayed `Suspicious Synthetic Indicators`, an uncalibrated model score of `99.69/100`, 11 usable sampled frames out of 12, 92% face-detection coverage, and a frame-score line graph. This is one sample and not an accuracy claim.
- A follow-up local browser run analyzed `datasets/video/genuine/real_001.mp4` and returned `99.56/100` suspicious, with 11/12 usable frames and 92% face coverage. This is a genuine-labeled sample scored suspiciously, consistent with the measured 90% smoke-set false-positive rate; it further demonstrates that the video score is unsuitable for decisions.
- The result chart now labels its x-axis context as video time or audio window start in seconds. Mobile rendering keeps the gauge label clear of the needle and the complete uncalibrated score visible.
- At viewport widths **320, 375, 768, 1024, 1280, and 1440 px**, the analyzed result card stayed inside the viewport; after resize settling, each check reported zero overflowing descendants and no document-width overflow.
- The latest actual video-result card capture is available at [`reports/result-ui-after.png`](../reports/result-ui-after.png). No before screenshot was present in the supplied text attachment, so a before image is not claimed.
- Backend readiness returned `status=ok`, audio model available, and video model `READY`.
- The generated two-page phase completion PDF was visually inspected in the browser; it includes the measured audio/video results, a comparison chart, verification evidence, and the open blockers. PDF text streams were decoded with the Python standard library and key report terms were confirmed. Full parity testing for historical session PDFs remains outstanding.

## Current smoke evaluation (not held out)

Evaluation used the existing local 10 genuine / 10 synthetic samples per modality, with threshold `0.65`. The subsets are small and are not an independent, cross-generator final test.

| Metric | Audio | Video |
|---|---:|---:|
| Accuracy | 0.80 | 0.45 |
| Balanced accuracy | 0.80 | 0.45 |
| Precision | 1.00 | 0.471 |
| Synthetic recall | 0.60 | 0.80 |
| F1 | 0.75 | 0.593 |
| False-positive rate | 0.00 | 0.90 |
| False-negative rate | 0.40 | 0.20 |
| EER | 0.10 | 0.40 |
| ROC-AUC | 0.97 | 0.45 |
| Median end-to-end inference latency | 208.4 ms | 4233.0 ms |
| P95 end-to-end inference latency | 673.2 ms | 6220.2 ms |
| Confusion matrix (genuine row, synthetic row) | `[[10, 0], [4, 6]]` | `[[1, 9], [2, 8]]` |

The repaired face-crop path changes video behavior: synthetic recall is higher on this subset, but the **90% false-positive rate and 0.45 ROC-AUC are unacceptable**. No threshold was tuned on this subset and no improvement in video accuracy is claimed. Replace or retrain the detector and validate against separate development, validation, and held-out data before operational use.

## Verification

- Backend regression suite: **49 passed**.
- Allowlisted Run All system checks: **11 passed, 0 failed, 0 skipped**. These checks cover service/model readiness, DB/API availability, extension manifest presence, STT readiness, privacy, history, and job/session smoke lifecycle; they do not prove browser media continuity or detection quality.
- Frontend TypeScript and production build: **passed after the final result-card refinements** (Vite reports the existing large-chunk warning).
- Backend and frontend localhost health checks returned HTTP 200; `git diff --check` passed.
- PDF code now plots only returned audio-window/video-frame scores and saved session waveform/risk/confidence arrays. A complete visual audit of all historical PDF and JSON output paths remains outstanding.

## Not resolved in this iteration

The supplied acceptance list exceeds the verified implementation scope. Browser navigation is not a substitute for Chrome tab/popup/permission tests. Physical media playback, seeking/synchronization, live microphone continuity, native notification delivery, Hindi/Telugu reference WER/CER, held-out dataset preparation, platform codec tests, quantized inference, and full report/PDF parity remain open. See [`phase-1-2-3-master-closure-tracker.md`](./phase-1-2-3-master-closure-tracker.md).
