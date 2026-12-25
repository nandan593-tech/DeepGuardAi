# DeepGuardAI

Phase 1 is a local-first FastAPI audio deepfake detection prototype using a licensed pretrained Wav2Vec2 checkpoint.

## Requirements

- macOS
- Python 3.13 in `.venv`
- CPU support
- Internet is needed only to download the model

## Dependency installation

```bash
cd /Users/jyothisreenivas/AIDEEPCLONEPROJECT
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

The pretrained checkpoint is already downloaded by the implementation into:

```text
models/weights/deepfake-audio-wav2vec2
```

To download it again:

```bash
.venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="Hemgg/Deepfake-audio-detection",
    local_dir="models/weights/deepfake-audio-wav2vec2",
    local_dir_use_symlinks=False,
)
PY
```

## Start the backend

```bash
cd /Users/jyothisreenivas/AIDEEPCLONEPROJECT
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

The frontend defaults to `http://127.0.0.1:8080`, so start the backend on the same port:

```text
http://127.0.0.1:8080/docs
```

Open API docs at:

- http://127.0.0.1:8080/docs
- http://127.0.0.1:8080/health
- http://127.0.0.1:8080/model/readiness

## Analyze audio

```bash
curl -F "file=@sample.wav" http://127.0.0.1:8080/analyze/audio
```

WebSocket:

```text
ws://127.0.0.1:8080/ws/analyze
```

Send raw audio file bytes as a WebSocket binary message.

## Lip-sync evidence analysis

The endpoint accepts `multipart/form-data` fields named `video` and optional `audio`:

```bash
curl -F "video=@sample.mp4" http://127.0.0.1:8080/analyze/lipsync
```

To enable the research-only SyncNet V2 alignment measurement, install its dependencies in an isolated Python environment and download its SHA-256-verified Oxford weights:

```bash
cd /Users/jyothisreenivas/AIDEEPCLONEPROJECT
sh scripts/install_syncnet_env.sh
.venv/bin/python scripts/download_syncnet_weights.py
```

The optional environment keeps SyncNet's `scenedetect`/Click dependency constraints separate from the main Hugging Face environment. `GET /lipsync/readiness` reports whether weights and the isolated runtime are available. Embedded video audio is decoded locally; a separately uploaded audio file overrides it. SyncNet reports raw face-track offsets, LSE-C and LSE-D for at most the first 10 seconds by default; `measured_duration_seconds`, video duration coverage, and face-track diagnostics make partial evidence explicit. These are uncalibrated synchronization measurements—not probabilities, deepfake detections, or authenticity scores. The assessment remains inconclusive, and no suspicious interval is inferred. The Oxford model weights are licensed for research use; they are not cleared here for commercial use. Original media is not retained.

The frontend API address can be overridden with `VITE_API_BASE_URL`. When changing the frontend origin, add its exact origin to `DEEPGUARD_CORS_ORIGINS` (comma-separated); do not use a broad wildcard for the local API.

Override the optional model environment or measured-duration cap with `DEEPGUARD_SYNCNET_PYTHON`, `DEEPGUARD_SYNCNET_WEIGHTS_PATH`, and `DEEPGUARD_SYNCNET_MAX_DURATION_SECONDS`.

## Tests

```bash
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q
```

## Evaluation

Place genuine WAV/MP3/FLAC files in one directory and synthetic files in another. Prevent speaker and session overlap between folders.

```bash
PYTHONPATH=. .venv/bin/python scripts/evaluate.py --genuine datasets/genuine --synthetic datasets/synthetic
PYTHONPATH=. .venv/bin/python scripts/compression_eval.py --input "datasets/genuine/*.wav"
PYTHONPATH=. .venv/bin/python scripts/export_onnx.py --model models/weights/deepfake-audio-wav2vec2
```

The ONNX export script reports success or the exact unsupported operation failure. ONNX quantization is not claimed complete unless export and parity tests succeed.

## Phase 3 website

```bash
cd /Users/jyothisreenivas/AIDEEPCLONEPROJECT/frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open:

- Website: http://127.0.0.1:5173
- Backend API: http://127.0.0.1:8080
- API documentation: http://127.0.0.1:8080/docs

## Chrome Extension

Build folder:

```text
/Users/jyothisreenivas/AIDEEPCLONEPROJECT/extension/build
```

Installation:

1. Open `chrome://extensions`.
2. Enable Developer mode.
3. Select **Load unpacked**.
4. Choose the build folder above.
5. Pin DeepGuardAI.
6. Verify backend connectivity.
7. Grant consent and choose microphone or tab capture.

The extension does not claim identity and does not capture without explicit consent.

## Start and stop project services

```bash
./scripts/start_backend.sh
./scripts/start_frontend.sh
./scripts/check_services.sh
./scripts/stop_services.sh
```
# DeepGuardAI
