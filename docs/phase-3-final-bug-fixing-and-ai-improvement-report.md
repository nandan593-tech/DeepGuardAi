# DeepGuardAI Phase 3 Bug-Fixing and AI Improvement Report

## Confirmed defects

### Video synthetic recall

- Observed baseline: 10 genuine/10 synthetic; every synthetic sample was predicted as Real.
- Pipeline audit: correct processor, RGB conversion, `id2label={0: Real, 1: Fake}`, fake index and softmax.
- Raw logits showed fake probability near zero on synthetic first frames.
- Result: pipeline label mapping is not the root cause; checkpoint/domain limitation is the strongest evidence.
- Response: no unsafe model inversion or fake-score fabrication. An alternate Apache ViT candidate was tested but has incompatible `m/w` labels and was not activated.

### Audio false negatives

- 20-sample window audit found:
  - 6 synthetic-classified/suspicious
  - 2 genuine
  - 2 inconclusive
- No evidence supports a forced global threshold change.
- The existing checkpoint remains with quality-aware uncertainty handling and no artificial recall inflation.

### Metric calculation

- A shared independent binary metric helper was added.
- Unit tests cover TN/TP/FP/FN, accuracy and specificity.
- EER is only reported when both classes exist and is set to unavailable otherwise.

### STT

- faster-whisper loaded locally.
- PyAV file-decoding mismatch was fixed by NumPy PCM input.
- A separate unsupported `sampling_rate` argument was removed.
- The tone fixture produces INCONCLUSIVE language detection, not fabricated text.

### Attribution

- Gradient-based ViT attribution now returns a model-derived PNG.
- It is labeled attribution, not confirmed manipulation localization.

### INT8

- Remains blocked by `Expected mul_2 to be an initializer`.
- PyTorch fallback remains active.

## Verification

- Expanded backend suite: 34 tests passed.
- Frontend production build: passed.
- 20-sample audio baseline and 20-sample video baseline preserved.
- 48 controlled compression cases remain measured.
