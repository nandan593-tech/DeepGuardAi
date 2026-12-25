# Phase 2 Test Execution Tracker

| Workflow | Status | Evidence |
|---|---|---|
| Backend regression | PASSED | 34 tests passed |
| Frontend production build | PASSED | Vite/TypeScript build |
| Audio model readiness | PASSED | `READY` |
| Video model readiness | PASSED | `READY` |
| STT readiness | PASSED | faster-whisper tiny loaded |
| STT tone upload | PASSED | INCONCLUSIVE and detected language en |
| ViT attribution | PASSED | Model-derived PNG returned |
| Controlled notification | PASSED | Controlled event response |
| Audio evaluation | EXECUTED | 20 labeled samples |
| Video evaluation | EXECUTED | 20 labeled samples |
| Compression | EXECUTED | 48 condition cases |
| ONNX parity | EXECUTED | 2.190e-06 max difference |
| INT8 | BLOCKED | `Expected mul_2 to be an initializer` |
| Browser navigation | MANUAL REQUIRED | Browser automation/page sharing unavailable |
| Chrome tab/popup | MANUAL REQUIRED | Actual Chrome permission execution unavailable |
