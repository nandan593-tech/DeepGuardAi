# DeepGuardAI Optimized Test Report

## Copy and storage

- Original: `/Users/jyothisreenivas/AIDEEPCLONEPROJECT`
- Optimized copy: `/Users/jyothisreenivas/DeepGuardAI_Optimized`
- Original apparent file size: 7.103 GiB (7,626,574,485 bytes)
- Optimized apparent file size: 1.010 GiB (1,084,037,359 bytes)
- Apparent file-size savings: 6.093 GiB (6,542,536,126 bytes)
- No final ZIP was created.
- The original project was not modified.

## Exclusions

Excluded from the optimized copy:

- `.venv/`
- `.venv-syncnet/`
- `frontend/node_modules/`
- ViT training checkpoints `3571`, `5653`, and `28265`
- 384-pixel ViT gender model
- Duplicate root ViT `pytorch_model.bin`
- Experimental image ONNX directory
- Experimental audio ONNX exports
- Duplicate backend Faster-Whisper cache
- Hugging Face cache and download metadata
- Python and pytest cache directories

Preserved:

- Audio Wav2Vec2 model: 361 MB
- Active image ViT model: 327 MB
- Faster-Whisper STT cache: 75 MB
- Speaker ECAPA ONNX model: 24 MB
- Oxford SyncNet/S3FD weights: 138 MB
- Backend, frontend, Chrome extension, Stitch UI/UX, databases, datasets, reports and scripts

## Dependency reconstruction

Fresh Python and Node dependencies were provisioned from `requirements.txt`, `requirements-syncnet.txt`, and `frontend/package-lock.json`. These test environments were removed afterward, and `OPTIMIZED_SETUP.md` contains reproducible installation instructions.

## Automated tests

- Backend pytest: **84 passed**
- Frontend production build: **passed**
- Extension manifest JSON: **valid**
- Extension JavaScript syntax:
  - `popup/popup.js`: passed
  - `background.js`: passed
  - `offscreen/offscreen.js`: passed

## Live API smoke tests

- Health: HTTP 200, status `ok`, local-only mode enabled
- Audio model readiness: HTTP 200, checkpoint loaded
- Audio detection: HTTP 200
- Video model readiness: HTTP 200, checkpoint loaded
- Video detection: HTTP 200
- Speaker readiness: HTTP 200
- Speaker enrollment: passed
- Speaker verification: passed, consistent result for the same sample
- Transcription readiness: HTTP 200
- Transcription inference: HTTP 200
- Monitoring session start/event/stop lifecycle: passed
- WebSocket ping: passed
- Lip-sync readiness: initially cold-started, then HTTP 200 after the worker warmed
- Lip-sync inference: HTTP 200 after the worker compatibility fix

## Compatibility restoration

The first live lip-sync inference failed because PyTorch 2.6+ changed `torch.load` behavior for the trusted legacy Oxford/S3FD weight formats. The optimized copy was restored by:

- Adding `torch<2.6` to `requirements-syncnet.txt`
- Setting `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1` in the isolated SyncNet worker before SyncNet imports

A second live lip-sync request returned HTTP 200 and an inconclusive alignment assessment.

## Website and extension UI

- Website root and backend connection indicator: loaded in browser
- Website routes loaded:
  - `/audio`
  - `/video`
  - `/speaker`
  - `/lipsync`
  - `/transcription`
  - `/monitor`
  - `/extension`
- Live monitor page: loaded with connected backend status and idle session controls
- Extension popup: loaded from a local HTTP server
- An actual installed Chrome extension context is required for `chrome.storage` and Chrome-only APIs. A normal HTTP-served popup cannot provide those APIs, so popup loading outside Chrome produced an expected `chrome.storage.local` page error.
- The extension manifest and static JavaScript contract passed validation.

## Not manufactured or claimed

The video and lip-sync results remain inconclusive or experimental as implemented by the project. These tests verify loading and endpoint behavior, not calibrated forensic accuracy.
