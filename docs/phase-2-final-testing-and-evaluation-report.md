# DeepGuardAI Final Phase 2 Testing and Evaluation Report

## Executed verification

- Backend regression suite: 34 tests passed.
- Frontend production build: passed.
- Audio model readiness: READY.
- Video model readiness: READY.
- Faster-whisper local STT readiness: READY.
- STT smoke test: INCONCLUSIVE on a tone fixture; no transcript segments, detected language `en`.
- ViT gradient attribution: model-derived PNG returned successfully.
- Controlled notification test: returned a controlled event; browser delivery remains manual.
- Audio evaluation: 20 labeled samples.
- Video evaluation: 20 labeled samples.
- Compression: 48 controlled condition cases.
- ONNX graph validation: passed.
- ONNX/PyTorch one-sample parity: passed with maximum absolute difference `2.1904706954956055e-06`.
- INT8: blocked by `Expected mul_2 to be an initializer`.

## Audio accuracy

- Accuracy: 0.800
- Balanced accuracy: 0.800
- Precision: 1.000
- Recall: 0.600
- F1: 0.750
- Equal Error Rate: 0.100
- ROC-AUC: 0.900
- False-positive rate: 0.000
- False-negative rate: 0.400
- Specificity: 1.000
- Confusion matrix: `[[10, 0], [4, 6]]`

## Video accuracy

- Accuracy: 0.500
- Balanced accuracy: 0.500
- Precision: 0.000
- Recall: 0.000
- F1: 0.000
- Equal Error Rate: 0.000
- ROC-AUC: 0.490
- False-negative rate: 1.000
- Confusion matrix: `[[10, 0], [10, 0]]`

## Remaining manual blockers

- Actual browser navigation monitoring continuity.
- Chrome tab switching and popup continuity.
- Browser notification delivery.
- Genuine/synthetic live voice browser comparison.
- Representative cross-generator evaluation.
- Actual platform-specific AAC, WhatsApp, Zoom, Meet and cellular testing.
- Formal lip-sync, facial attribution and STT reference evaluations.
