# API Contracts

## Existing Phase 1

- `GET /health`
- `GET /model/readiness`
- `POST /analyze/audio`
- `WS /ws/analyze`

## Phase 2

- `GET /model/readiness/video`
- `POST /analyze/video`
- `GET /speaker/readiness`
- `POST /speaker/enroll`
- `POST /speaker/verify`
- `DELETE /speaker/reference/{subject_id}`
- `POST /analyze/lipsync`
- `POST /scam/intelligence`
- `POST /analyze/multimodal`
- `GET /evaluation/metrics`
- `GET /compression/results`
- `GET /onnx/status`
- `GET /performance/stats`

The server is expected to return structured JSON errors with stable `code` values.
