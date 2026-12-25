# DeepGuardAI Actual Evaluation Report

## Audio benchmark

- Dataset: project-local `datasets/audio/{genuine,synthetic}`; 10 genuine and 10 synthetic FLAC files.
- The same 20 files were evaluated before and after the live-scoring repair. The model weights were not changed.
- Decision threshold: synthetic-voice score `>= 0.65`; this is provisional, not validated or calibrated.
- Root cause: class mapping was correct (`AIVoice` index 0, `HumanVoice` index 1). The frontend independently converted a raw score above `0.60` to HIGH RISK. For `real_007.flac`, the actual score was `0.6248` while the backend assessment was `INCONCLUSIVE`; the frontend overrode that evidence decision.

| Metric | Before repair | After repair, scored samples |
|---|---:|---:|
| Scored samples / total | 20 / 20 | 19 / 20 |
| Score coverage | 100% | 95% |
| Accuracy | 0.800 | 0.789 |
| Balanced accuracy | 0.800 | 0.778 |
| Precision | 1.000 | 1.000 |
| Recall | 0.600 | 0.556 |
| F1 | 0.750 | 0.714 |
| Equal error rate | 0.100 | 0.100 |
| ROC-AUC | 0.967 | 0.967 |
| False-positive rate | 0.000 | 0.000 |
| False-negative rate | 0.400 | 0.444 |
| Confusion matrix (genuine, synthetic) | `[[10, 0], [4, 6]]` | `[[10, 0], [4, 5]]` |
| Median end-to-end analysis latency | ~254 ms | 220.2 ms |
| P95 end-to-end analysis latency | ~1217 ms | 1015.2 ms |

After-repair score metrics above are conditional on the 19 samples with a model score; the excluded sample is synthetic `fake_005.flac`, rejected by the voiced-duration/SNR quality gate. Counting that unscored sample as a missed synthetic detection gives an all-20 operational confusion matrix of `[[10, 0], [5, 5]]`, accuracy 0.750, recall 0.500, F1 0.667, and false-negative rate 0.500. This does not treat an abstention as a successful genuine classification.

The assessment policy returned `GENUINE` for 8/10 genuine files, `SUSPICIOUS_SYNTHETIC` for 3/10 synthetic files, and `INCONCLUSIVE` for the other 9 files. The raw-score threshold metrics and the stricter evidence assessment are different outputs. EER and ROC-AUC use scored samples only. Latencies are single-run smoke measurements, not controlled performance benchmarks.

This is a 20-sample smoke benchmark, not a representative or independent validation set. The repair fixes the UI/backend decision mismatch and adds quality gates and evidence requirements; it does not demonstrate improved model accuracy. The available corpus does not support separate English, Hindi, or Telugu claims, speaker/volume robustness, or a broad noise/compression benchmark.

The live graph now plots raw AIVoice-class scores separately from the three-window median used for live assessments. Model confidence, heuristic audio quality, synthetic-voice score, and scam risk remain distinct; scam risk is not assessed by this voice classifier.

Chrome smoke verification used the current frontend at `http://127.0.0.1:5173` and the restarted current backend at `http://127.0.0.1:8080`. The live UI received backend assessment, raw score, and three-window median fields. An unlabeled microphone window produced a raw score of 0.9757, a three-window median of 0.9752, and `SUSPICIOUS_SYNTHETIC`; a later unusable-quality window was `INCONCLUSIVE`. The microphone input had no ground-truth label and is not evidence of accuracy or a false-positive rate; it was excluded from all metrics. Capture was stopped and raw-media retention was off. The chart's rendered plot could not be visually inspected after the browser focus/scroll safeguard blocked scrolling, so full visual chart verification remains outstanding.

## Speaker pipeline smoke and limitations

- Verified the installed ONNX contract: input is `[batch, frames, 80]`; output is 192-dimensional. The previous “512” label referred to the architecture width, not the actual embedding dimension.
- The new pipeline uses the shared upload decoder/resampler and audio-quality/VAD checks, then WeSpeaker-compatible 80-bin Kaldi fbank features (16 kHz, 25 ms frame, 10 ms shift, Hamming window, 0.0 inference dither, waveform scale 32768) with utterance mean normalization.
- Four local smoke files (two genuine and two synthetic labels) passed the two-second voiced-audio gate. All embeddings were 192-dimensional and L2-normalized. Those ONNX inference times were 19.9–38.1 ms; a repeat after model/session reinitialization measured 54.9 ms. Repeating the same recording produced cosine similarity 1.0 after normalization. These are small, uncontrolled smoke timings, not a latency benchmark.
- Example cross-file cosine values were 0.6126 for `real_001` vs `real_002`, and 0.0929 for `real_001` vs `fake_001`. These files have no speaker-identity labels, so these values do not measure same-speaker verification accuracy.
- No speaker-identity validation trials are available. The service therefore reports measured cosine similarity but returns `INCONCLUSIVE` rather than claiming `CONSISTENT`/`INCONSISTENT`; speaker FAR, FRR, EER, and speaker-change accuracy are not measurable from the available data. Low similarity is kept separate from synthetic/deepfake risk.
- Legacy enrolled embeddings are marked incompatible and require consented re-enrollment; original recordings are not retained.
- Backend focused regressions passed (35 tests), and the frontend production build passed. During this continuation, Chrome showed the live-monitoring page connected to the backend, but the user denied the requested Chrome navigation; no speaker-page interaction or upload was performed. The backend was subsequently restarted to load the updated modules and its health/readiness endpoints were verified (`READY`, 192-dimensional output); both local servers are running. Live speaker verification in Chrome remains unverified because the UI navigation was denied.

The prior checked-in audio entry reported ROC-AUC 0.900, median latency 229.812 ms, and P95 latency 1390.660 ms. Its exact inference/preprocessing provenance is unavailable here, so those results are not used in the paired comparison above.

## Video benchmark

> Historical result from the prior evaluation record. The current checked-out model and weights were re-evaluated separately; see [Frame Analysis Accuracy Improvement](./frame-analysis-accuracy-improvement-report.md). The latest 20-video smoke run measured 45% accuracy and balanced accuracy, 80% synthetic recall, 90% false-positive rate, and 0.45 ROC-AUC. The historical and current runs are not directly comparable because the earlier model/weight revision is unavailable.

- Dataset: `angads24/deepfake-video`
- License: CC-BY-SA-4.0
- Samples: 20
- Genuine: 10
- Synthetic: 10
- Accuracy: 0.500
- Balanced accuracy: 0.500
- Precision: 0.000
- Recall: 0.000
- F1: 0.000
- Equal Error Rate: 0.000
- ROC-AUC: 0.490
- False-positive rate: 0.000
- False-negative rate: 1.000
- Specificity: 1.000
- Confusion matrix: `[[10, 0], [10, 0]]`
- Median latency: 1576.772 ms
- P95 latency: 1814.378 ms

The current ViT predicted every tested fake as genuine in this small subset.

## Compression benchmark

- 48 controlled labeled audio condition cases
- Conditions: clean, MP3, OGG, low-bitrate resampling, 11.025 kHz resampling, noise
- AAC: unavailable because FFmpeg/AAC encoding is not installed
- Platform testing: not performed

## ONNX

- Audio export validated
- ONNX Runtime graph valid
- Output parity passed with maximum absolute logits difference `2.1904706954956055e-06`
- ONNX inference remains disabled for end-to-end validation
- Audio dynamic INT8 quantization remains blocked by `Expected mul_2 to be an initializer`
- Quantized ViT ONNX asset exists, but numerical parity and accuracy validation are not complete
