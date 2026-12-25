# DeepGuardAI Phase 1–3 Engineering Completion Report

**Date:** 2026-12-23  
**Decision:** **Partial implementation; acceptance criteria not met.**

## What changed

The result path now treats absent evidence as absent instead of inventing a neutral score. Silent audio returns an inconclusive assessment with a null model score. Video with no detected/usable face frames likewise returns no score. Multimodal fusion ignores missing, invalid, non-finite, and out-of-range evidence, while preserving a real measured zero. The dashboard does not map null, `NaN`, or out-of-domain values to zero, does not round the model score before the gauge, and displays its provisional risk-band thresholds and uncalibrated-score caveat.

The video inference root cause included an incompatible OpenCV 5 install that lacked `CascadeClassifier`; the previous service silently used full-frame classification when face localization was unavailable. The virtual environment and `requirements.txt` now use OpenCV 4.x (`4.14.0.94` installed), enabling face localization and actual face-crop model inference. Explicit model-label handling now rejects unsupported labels instead of guessing the fake class. Audio sliding windows now include a final tail-covering window, and unknown audio class labels no longer default to class zero.

Result cards now use responsive grid tracks, wrap long content, collapse the gauge and summary based on the card's own width, show actual frame/window score plots, and keep model limitations expandable. PDF exports include actual analysis score timelines and saved session waveform/risk/confidence timelines when those arrays exist. EER calculation now interpolates the ROC crossing. Evaluation JSON and CSV summaries are synchronized.

## Measured output

Actual evaluation runs processed all 20 local samples for each modality. These small existing corpus subsets are smoke checks, not independent/held-out validation:

- **Audio** (`garystafford/deepfake-audio-detection`, CC-BY-4.0): accuracy 0.80, balanced accuracy 0.80, precision 1.00, recall 0.60, F1 0.75, FPR 0.00, EER 0.10, ROC-AUC 0.97; confusion matrix `[[10,0],[4,6]]`; median 208.4 ms, P95 673.2 ms.
- **Video** (`angads24/deepfake-video`, CC-BY-SA-4.0): accuracy 0.45, balanced accuracy 0.45, precision 0.471, recall 0.80, F1 0.593, FPR 0.90, EER 0.40, ROC-AUC 0.45; confusion matrix `[[1,9],[2,8]]`; median 4233.0 ms, P95 6220.2 ms.

Video recall improved versus the earlier full-frame run, but with a 90% false-positive rate and poor AUC. This is not a usable accuracy improvement. No threshold tuning was performed on the smoke set. Do not rely on the current video classification for consequential decisions.

## Verification performed

- `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q`: **49 passed**.
- `POST /testing/run {"type":"all"}`: **11/11 allowlisted system smoke checks passed**. Inventory and coverage limits are documented in the closure tracker.
- `cd frontend && npm run build`: **passed**; Vite reports a large JavaScript chunk warning.
- Backend `/health`: `ok`, local-only; audio model available. Video model readiness: `READY`.
- Actual browser video analysis: authorized local smoke clip displayed 11/12 usable frames, 92% face coverage, actual frame-score chart, and an uncalibrated score. This is one sample only.
- Actual result-card viewport checks at 320, 375, 768, 1024, 1280 and 1440 px: no document-width overflow; no overflowing result-card descendants after resize settled.
- Screenshot file: [`reports/result-ui-after.png`](../reports/result-ui-after.png), captured from the analyzed result view. No before screenshot was supplied in the attached text, so no before screenshot is represented.

## Remaining acceptance blockers

The phases are **not closed**. Independent final evaluation data and leakage/duplicate checks are missing; Hindi/Telugu transcription lacks human references and WER/CER; lip-sync and face attribution remain experimental; video FPR/AUC are unacceptable; INT8 remains blocked by `Expected mul_2 to be an initializer`; actual WhatsApp/Zoom/Meet/cellular testing is not done; Chrome tab/popup continuity and native notifications require authorized browser interaction; and retained media playback, seeking, transcript/risk synchronization and PDF/database parity require explicit end-to-end browser verification.

See [`phase-1-2-3-master-closure-tracker.md`](./phase-1-2-3-master-closure-tracker.md) for per-phase status, the 11-check system-test inventory, and each blocker’s required evidence. This report does not claim complete Phase 1–3 acceptance.
