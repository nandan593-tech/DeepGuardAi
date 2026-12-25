# DeepGuardAI Model Card

## Audio

- Model: `Hemgg/Deepfake-audio-detection`
- License: Apache-2.0
- Architecture: Wav2Vec2 audio sequence classifier
- Labels: `AIVoice`, `HumanVoice`
- Status: WORKING
- Limitation: Third-party fine-tune; cross-generator generalization is not independently measured.

## Video

- Model: `dima806/deepfake_vs_real_image_detection`
- License: Apache-2.0
- Architecture: ViT-base frame classifier
- Labels: `Real`, `Fake`
- Status: WORKING
- Limitation: Frame-level classifier is not independently cross-dataset validated.

## Speaker

- Model: `Wespeaker/wespeaker-ecapa-tdnn512-LM`
- License: CC-BY-4.0
- Architecture: ECAPA-TDNN 512 ONNX
- Status: WORKING
- Limitation: Similarity is not identity verification.

## Lip-Sync

- Method: FFmpeg audio-track decoding, OpenCV Haar face localization, mouth-region frame differences, and RMS-envelope cross-correlation.
- Status: PARTIAL / EXPERIMENTAL
- Output: Audio RMS waveform, face/mouth evidence coverage, and an experimental offset estimate only when measurable; the synchronization score is null and assessment remains inconclusive.
- Limitation: No trained or validated lip-sync detector is available. The offset and correlation are uncalibrated measurements and do not establish manipulation or authenticity.

All scores are uncalibrated unless future measurement demonstrates calibration.
