# DeepGuardAI Optimized Setup

## Main Python backend

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8080
```

## Optional isolated SyncNet environment

```bash
python3 -m venv .venv-syncnet
.venv-syncnet/bin/python -m pip install --upgrade pip
.venv-syncnet/bin/python -m pip install -r requirements-syncnet.txt
```

The SyncNet runner requires `torch<2.6` for compatibility with the trusted legacy Oxford and S3FD checkpoint formats.

## Frontend

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
npm run build
```

## Chrome extension

1. Open `chrome://extensions`.
2. Enable Developer mode.
3. Choose **Load unpacked**.
4. Select `./extension/build`.
5. Pin the extension and verify the backend at `http://127.0.0.1:8080`.

## API documentation

With the backend running, open `http://127.0.0.1:8080/docs`.
