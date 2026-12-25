# DeepGuardAI Frame Analysis Accuracy Improvement

Generated: 2026-12-23T14:30:59.098965+00:00

**Status: EXPERIMENTAL — the overall video assessment remains inconclusive pending independent validation.**

## Root cause and reproduced evidence

- The active model is a 224-pixel ViT image classifier applied to Haar-localized face crops, not a temporal video detector.
- The active model's explicit class labels are Real=0 and Fake=1; the inference path selects the Fake class by its label and the image processor receives RGB crops.
- The model card warns that its training data is old and subject to concept drift.
- Direct pre-change inference on the existing local 20-video smoke sample produced a 90% false-positive rate and 0.45 ROC-AUC.
- The historical report's 0% recall result conflicts with the current saved metrics and direct reproduction; the earlier model/weight revision is not available for a same-revision reproduction.

## Model and preprocessing

- Model: `dima806/deepfake_vs_real_image_detection` (`ViT-base-224-local`), license Apache-2.0 (local model card).
- Image classifier used on sampled face crops; not a validated temporal video detector.
- Current preprocessing uses RGB face crops, explicit label-name mapping, and aspect-preserving letterboxing.
- Attribution example: `GENERATED`; file `reports/frame-attribution-synthetic-example.png`.
- Quality measurements are descriptive; they are not deepfake evidence.

## Historical and reproduced baseline

| Evidence | Accuracy | Synthetic recall | F1 | FPR | ROC-AUC | Confusion matrix | Median / P95 latency (ms) |
|---|---:|---:|---:|---:|---:|---|---:|
| Previously reported, not re-executable | 0.50 | 0.00 | 0.00 | 0.00 | 0.49 | `[[10, 0], [10, 0]]` | 1576.8 / 1814.4 |
| Direct pre-change reproduction on current weights | 0.45 | 0.80 | 0.593 | 0.90 | 0.45 | `[[1, 9], [2, 8]]` | 3732.2 / 4707.2 |
| Current evaluation after changes | 0.45 | 0.8 | 0.5925925925925926 | 0.9 | 0.44999999999999996 | `[[1, 9], [2, 8]]` | 3488.776374993904 / 4192.186368745026 |

The prior report and current evaluation artifacts disagree. The older model/weight revision is unavailable, so no same-revision historical improvement is claimed.

## Evaluation protocol

- Dataset source: `angads24/deepfake-video (CC-BY-SA-4.0)`.
- Video samples: 20; scored: 20; inconclusive: 20; inference failures: `{}`.
- Provisional threshold: 0.65; user-facing classification: `INCONCLUSIVE_UNTIL_INDEPENDENTLY_VALIDATED`.
- This is a local smoke evaluation, not an independent held-out test. Generator provenance and duplicate/source relationships were not established.
- Frame-level metrics are not computed because frame-level ground-truth labels are unavailable.

## Actual evaluation metrics

- accuracy: `0.45`
- balanced_accuracy: `0.45`
- precision: `0.47058823529411764`
- recall: `0.8`
- f1: `0.5925925925925926`
- specificity: `0.1`
- false_positive_rate: `0.9`
- false_negative_rate: `0.2`
- equal_error_rate: `0.4`
- roc_auc: `0.44999999999999996`
- median_latency_ms: `3488.776374993904`
- p95_latency_ms: `4192.186368745026`

## Implemented changes

- Added bounded quick/standard/detailed uniform sampling budgets.
- Added per-sampled-frame logits, class outputs, original timestamps, face boxes, measured inference latency, luminance, Laplacian blur, and duplicate-frame references.
- Added visible analysis depth, actual score/quality/face/latency charts, local-video thumbnails, seek controls, and on-demand model attribution.
- The overall video assessment is now inconclusive until independent video-level validation supports a decision.

## Verification

- Focused video evidence tests: `9 passed, 0 failed`.
- Full backend regression suite: `59 passed, 0 failed` using `Isolated temporary SQLite database`.
- Actual `/analyze/video` integration: HTTP `200`, `INCONCLUSIVE`, `6` frames at `quick` depth; `Isolated temporary SQLite database`.
- Browser verification: `PASSED`; 6 sampled frames, 6 thumbnails, 8 chart panels, seek 22.416666s -> 7.458333s, attribution overlay visible.
- Reports page visible; report JSON/PDF GET status `200`/`200`. Test history removed and pre-existing history preserved.
- Frontend production build: `PASSED`.
- Actual local video inference: `PASSED; see current_evaluation metrics and per-sample evidence.`.

## Open limitations and verification gaps

- Scene-change-aware or face-aware frame selection and face tracking.
- Occlusion analysis and validated compression-quality assessment.
- Independent development, validation, and final-test splits with verified generator provenance.
- Frame-level metrics because the local dataset does not provide frame-level ground truth.
- Cross-generator performance, compressed-video degradation, ONNX parity, and quantized video inference.
- Automatic retention of attribution maps; maps are generated on demand and remain page-local.
- Long-duration playback and retained-history video replay synchronization; sampled-frame seeking was exercised in the browser.

No target accuracy is claimed. The model remains unsuitable for authenticity decisions.
