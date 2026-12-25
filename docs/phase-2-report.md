# DeepGuardAI Phase 2 Report

## Classification

- Audio Wav2Vec2 detection: WORKING
- Audio spectrogram and streaming: WORKING
- Audio timestamps and uncertainty: WORKING
- Video upload and frame-level ViT: WORKING
- Face detection: WORKING
- Face-swap/temporal detector: PARTIAL
- Speaker ECAPA enrollment and verification: WORKING
- Lip-sync detection: PARTIAL, heuristic
- Multimodal fusion: WORKING
- Scam text intelligence: WORKING
- Dataset collection: NOT IMPLEMENTED due licensing/access review
- Accuracy metrics: NOT EVALUATED
- Compression benchmarks: PARTIAL scripts/NOT IMPLEMENTED real codec corpus
- ONNX export: WORKING
- ONNX INT8: BLOCKED
- Frontend: NOT IMPLEMENTED
- Chrome extension: NOT IMPLEMENTED

## Available Models

1. `Hemgg/Deepfake-audio-detection`
   - Apache-2.0
   - Wav2Vec2 fine-tune
2. `dima806/deepfake_vs_real_image_detection`
   - Apache-2.0
   - ViT frame classifier
3. `Wespeaker/wespeaker-ecapa-tdnn512-LM`
   - CC-BY-4.0
   - ECAPA-TDNN 512 ONNX speaker embedding

## Tests

- Phase 1 and Phase 2 tests: 16 passed.
- ECAPA enroll/verify smoke test: passed with a synthetic tone.
- Video model: READY.
- No genuine/synthetic labeled dataset was available.
- No accuracy, EER, confusion matrix, or ROC-AUC was fabricated.
