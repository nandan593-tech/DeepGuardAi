# ONNX Export and Quantization Report

## Export

The PyTorch Wav2Vec2 checkpoint was exported to `models/audio_wav2vec2.onnx` on the current Apple Silicon environment.

- Requested opset: 17
- Exporter selected an opset-18 graph and then attempted conversion to opset 17.
- ONNX conversion reported dynamic-axis incompatibility while converting from opset 18 to 17.
- The export itself completed and was written successfully.
- No ONNX/PyTorch parity benchmark is claimed.

## Quantization

Dynamic INT8 quantization was attempted with ONNX Runtime.

- Result: failed
- Error: `Expected mul_2 to be an initializer`
- This graph has unsupported/unsupported-layout dynamic inputs for dynamic weight quantization in its current exported form.
- No quantized model is active in the application.

## Production status

The FastAPI service uses the original local PyTorch checkpoint. ONNX inference is not enabled until export stability, parity, quantized performance, and robustness are independently measured.
