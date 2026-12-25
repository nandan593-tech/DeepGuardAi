# Phase 4 Final Re-Testing Master Prompt

Do not change the frozen model, preprocessing or threshold configuration before the independent held-out evaluation.

Verify:

- Application-root monitoring continuity across every website route.
- Chrome tab switching and popup continuation.
- Stop capture and session summary.
- Genuine/synthetic live voice inference.
- English, Hindi and Telugu STT reference transcripts.
- Lip-sync synchronized/misaligned samples.
- ViT gradient attribution stability and limitations.
- Speaker verification licensed data.
- Browser notification delivery.
- Audio and video held-out confusion matrices.
- Independent cross-generator evaluation.
- Compression and real-platform testing.
- ONNX parity and INT8 compatibility.
- PDF and JSON chart consistency.
- Database/media integrity and privacy deletion.
- 18-feature acceptance gate.

Freeze:

- Audio model: `Hemgg/Deepfake-audio-detection`
- Video model: `dima806/deepfake_vs_real_image_detection`
- Audio threshold: `0.65`
- Video threshold: `0.65`
- Audio preprocessing: mono, 16 kHz
- Video preprocessing: model processor plus 224/224 frame input
