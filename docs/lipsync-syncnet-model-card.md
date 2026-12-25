# SyncNet V2 Integration Model Card

## Status and intended use

DeepGuardAI integrates Oxford SyncNet V2 only to measure audio-video synchronization for research and authorized-media analysis. It is not a deepfake detector, authenticity classifier, or calibrated probability model. The API continues to return `assessment: INCONCLUSIVE`; it does not infer suspicious intervals.

The model is optional. `GET /lipsync/readiness` reports `MODEL_UNAVAILABLE` until both verified weight files and the isolated worker environment are present. `POST /analyze/lipsync` returns raw per-face-track frame offset, LSE-C, and LSE-D only when inference succeeds.

## Provenance and license

- Model source and weight publisher: [Oxford VGG LipSync project](https://www.robots.ox.ac.uk/~vgg/software/lipsync/).
- Model: SyncNet V2; face detector: S3FD.
- The Oxford page states research-purpose use under Creative Commons Attribution. This does not grant commercial-use rights.
- The maintained wrapper is `syncnet-python==0.2.3`, with MIT and Apache-2.0 code components. The project keeps it in `.venv-syncnet` because its `scenedetect` dependency requires Click `<8.3`, which conflicts with the main Hugging Face environment. Wrapper code terms do not replace the separate model-weight terms.
- Model weights are ignored by Git and downloaded only from the Oxford URLs by `scripts/download_syncnet_weights.py`. The downloader and API verify:

| File | Size | SHA-256 |
|---|---:|---|
| `syncnet_v2.model` | 54,573,114 bytes | `961e8696f888fce4f3f3a6c3d5b3267cf5b343100b238e79b2659bff2c605442` |
| `sfd_face.pth` | 89,844,381 bytes | `d54a87c2b7543b64729c9a25eafd188da15fd3f6e02f0ecec76ae1b30d86c491` |

## Inputs and processing

- Video is resampled and face tracks/crops are prepared by the upstream SyncNet pipeline using S3FD; speech audio is converted to mono 16 kHz and MFCC features.
- A separately supplied audio file overrides embedded video audio. The service assumes audio and video share the same starting timestamp; this is not independently checked.
- CPU inference processes at most the first 10 seconds by default. `measured_duration_seconds` and `duration_coverage_ratio` disclose partial video coverage. Scene lengths, S3FD detection coverage, tracking attempts, accepted track spans, decoded audio duration, audio coverage, model-load time, and pipeline time are returned as diagnostics.
- Raw input media is written to temporary files for inference and is not retained. The analysis result is stored using the existing history database.
- Raw per-track offset and LSE outputs are withheld unless decoded audio covers the complete detected face-track window (within one 25-fps frame). This does not verify that separate audio and video share a true start timestamp.
- The optional worker shares the base Python installation's large numerical/PyTorch packages to avoid duplicating them on the constrained development disk, while its conflicting Click/OpenCV packages are installed in the isolated venv. It is for SyncNet worker execution only, not for running the main application.

## Output interpretation

- `offset_frames` and `offset_ms` follow the upstream SyncNet convention at 25 frames per second.
- LSE-C is an uncalibrated model confidence-like alignment measurement; LSE-D is an uncalibrated feature distance. Neither is a probability or manipulation score.
- Different tracks may produce different measurements. No global maximum or cross-track authenticity verdict is reported.
- Track outputs include the actual track start/end/duration and measured audio coverage. Incomplete audio coverage yields `INSUFFICIENT_EVIDENCE` and no track measurements.
- Low LSE-C/high LSE-D must not be interpreted as evidence that media is fake; the result may reflect mismatch, speech/face quality, cropping, compression, or model-domain limitations.

## Limitations

- No identity-separated, matched audio-video evaluation set is available. The same-basename audio/video dataset files are not verified as synchronized pairs.
- No accuracy, balanced accuracy, precision, recall, F1, false-positive rate, EER, ROC-AUC, calibrated alignment score, or offset-error distribution has been measured.
- A single smoke run is not an accuracy or latency benchmark.
- CPU latency is high for this prototype; a 10-second diagnostic took 133,598 ms in the local worker (model load 268 ms), and a five-second browser request took 49,764 ms end-to-end. These are isolated sample measurements, not a benchmark, and do not support real-time use.
- On the selected 12.708-second sample, the first five seconds contained 0 S3FD face detections across 130 decoded frames, although the scene was eligible for tracking. A separate 10-second diagnostic found one face track, but the paired audio lasted only 5.24 seconds and did not cover the track. The API therefore withholds those raw offset/LSE values.
- No model currently detects edits, synthesis, identity mismatch, or suspicious intervals.
- The weights are research-use only. Do not deploy for commercial use without the necessary permissions.
