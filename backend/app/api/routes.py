from fastapi import APIRouter, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect, Request
from pydantic import BaseModel
from pathlib import Path
import logging
import json
import base64
import io
import numpy as np
import soundfile as sf
import cv2
import sqlite3
import hashlib
from datetime import datetime, timezone
import uuid
import glob
import os
import time
import math
import csv
from scipy.signal import resample_poly
from ..services.database_service import DatabaseService
from ..services.transcription_service import TranscriptionService
from ..services.attribution_service import AttributionService
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, precision_score, recall_score,
    f1_score, confusion_matrix, roc_auc_score, roc_curve,
)
from ..services.metrics_service import compute_metrics

from ..core.config import settings
from ..models.schemas import AnalysisResult, HealthResult, ModelReadinessResult
from ..services.audio_service import AudioAnalysisService, LiveAnalysisSmoother
from ..services.video_service import VideoAnalysisService
from ..services.speaker_service import SpeakerService
from ..services.lipsync_service import LipSyncService
from ..services.syncnet_service import SyncNetInferenceError, SyncNetService
from ..services.scam_service import ScamIntelligenceService
from ..services.fusion_service import MultimodalFusionService

router = APIRouter()
logger = logging.getLogger(__name__)
audio_service = AudioAnalysisService()
video_service = VideoAnalysisService()
speaker_service = SpeakerService()
lipsync_service = LipSyncService()
syncnet_service = SyncNetService(
    settings.syncnet_weights_path,
    settings.syncnet_python,
    settings.syncnet_max_duration_seconds,
)
scam_service = ScamIntelligenceService()
fusion_service = MultimodalFusionService()
database = DatabaseService(settings.database_path)
transcription_service = TranscriptionService()
attribution_service = AttributionService(video_service)
session_events = {}


@router.post("/sessions/{session_id}/event")
async def session_event(session_id: str, event: dict):
    event["session_id"] = session_id
    event["received_at"] = datetime.now(timezone.utc).isoformat()
    session_events.setdefault(session_id, []).append(event)
    session_events[session_id] = session_events[session_id][-100:]
    return {"accepted": True, "session_id": session_id}


@router.get("/sessions/{session_id}")
def session_status(session_id: str):
    events = session_events.get(session_id, [])
    latest = events[-1] if events else None
    return {"session_id": session_id, "event_count": len(events), "latest": latest, "events": events}


@router.post("/monitoring/sessions")
def start_monitoring_session(payload: dict):
    try:
        return database.start_session(
            str(payload.get("source", "microphone")),
            bool(payload.get("consent", False)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": "CONSENT_REQUIRED",
            "message": str(exc),
        }) from exc


@router.post("/monitoring/sessions/{session_id}/events")
def add_monitoring_event(session_id: str, event: dict):
    session = database.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail={
            "code": "SESSION_NOT_FOUND",
            "message": "Monitoring session was not found.",
        })
    return database.save_event(session_id, event)


@router.post("/monitoring/sessions/{session_id}/stop")
async def stop_monitoring_session(
    session_id: str,
    request: Request,
):
    session = database.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail={
            "code": "SESSION_NOT_FOUND",
            "message": "Monitoring session was not found.",
        })
    summary_object = {}
    content = None
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        summary_value = form.get("summary", "{}")
        media = form.get("media")
        try:
            summary_object = json.loads(str(summary_value))
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail={
                "code": "INVALID_SUMMARY",
                "message": "Monitoring summary must be valid JSON.",
            })
        if hasattr(media, "read") and hasattr(media, "filename"):
            content = await media.read(settings.max_upload_mb * 1024 * 1024 + 1)
    else:
        try:
            summary_object = await request.json()
        except Exception:
            summary_object = {}
    if content:
        media_dir = Path(__file__).resolve().parents[3] / "data/media"
        media_dir.mkdir(parents=True, exist_ok=True)
        path = media_dir / f"{session_id}_recording.webm"
        path.write_bytes(content)
        media_name = getattr(media, "filename", None) or f"{session_id}_recording.webm"
        with sqlite3.connect(database.path) as con:
            con.execute(
                "UPDATE monitoring_sessions SET media_path=?,media_sha256=?,media_name=? WHERE id=?",
                (
                    str(path),
                    hashlib.sha256(content).hexdigest(),
                    media_name,
                    session_id,
                ),
            )
    return database.stop_session(session_id, summary_object)


@router.get("/monitoring/sessions/{session_id}")
def get_monitoring_session(session_id: str):
    session = database.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail={
            "code": "SESSION_NOT_FOUND",
            "message": "Monitoring session was not found.",
        })
    return session


@router.get("/monitoring/sessions")
def list_monitoring_sessions(limit: int = 100):
    con = database.connect()
    try:
        rows = con.execute(
            "SELECT id,source,status,consent,started_at,stopped_at,summary_json,"
            "waveform_json,risk_timeline_json,confidence_timeline_json,"
            "classification_timeline_json,transcript_json,media_path "
            "FROM monitoring_sessions ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        con.close()
    sessions = []
    for row in rows:
        item = dict(row)
        item["summary"] = json.loads(item.pop("summary_json") or "{}")
        item["waveform"] = json.loads(item.pop("waveform_json") or "[]")
        item["risk_timeline"] = json.loads(item.pop("risk_timeline_json") or "[]")
        item["confidence_timeline"] = json.loads(item.pop("confidence_timeline_json") or "[]")
        item["classification_timeline"] = json.loads(item.pop("classification_timeline_json") or "[]")
        item["transcript"] = json.loads(item.pop("transcript_json") or "[]")
        item["media_available"] = bool(item.get("media_path"))
        sessions.append(item)
    return {"sessions": sessions}


@router.delete("/monitoring/sessions/{session_id}")
def delete_monitoring_session(session_id: str):
    deleted = database.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail={
            "code": "SESSION_NOT_FOUND",
            "message": "Monitoring session was not found.",
        })
    return {"deleted": True, "session_id": session_id}


@router.get("/monitoring/sessions/{session_id}/media")
def download_monitoring_media(session_id: str):
    session = database.get_session(session_id)
    if not session or not session.get("media_path"):
        raise HTTPException(status_code=404, detail={
            "code": "MEDIA_NOT_RETAINED",
            "message": "Original monitoring audio was not retained for this session.",
        })
    path = Path(session["media_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail={
            "code": "MEDIA_NOT_FOUND",
            "message": "Retained monitoring audio was not found.",
        })
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    media_name = session.get("media_name") or path.name
    return FileResponse(
        path,
        filename=media_name,
        media_type="audio/webm",
        headers={"X-Content-SHA256": digest},
    )


@router.get("/history")
def history(limit: int = 200):
    return {"records": database.list_analysis(limit)}


@router.get("/history/{record_id}")
def get_history_record(record_id: str):
    record = database.get_analysis(record_id)
    if not record:
        raise HTTPException(status_code=404, detail={
            "code": "RECORD_NOT_FOUND",
            "message": "Analysis record was not found.",
        })
    return record


@router.get("/history/{record_id}/media")
def download_history_media(record_id: str):
    record = database.get_analysis(record_id)
    if not record or not record.get("media_path"):
        raise HTTPException(status_code=404, detail={
            "code": "MEDIA_NOT_RETAINED",
            "message": "Original media was not retained for this record.",
        })
    path = Path(record["media_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail={
            "code": "MEDIA_NOT_FOUND",
            "message": "Retained media file was not found.",
        })
    return FileResponse(
        path,
        filename=record.get("media_name") or path.name,
        media_type=record.get("media_mime") or "application/octet-stream",
    )


@router.delete("/history/{record_id}")
def delete_history_record(record_id: str):
    return {"deleted": database.delete_analysis(record_id)}


@router.delete("/history")
def clear_history():
    try:
        counts = database.clear_analysis()
    except (OSError, RuntimeError, sqlite3.Error, ValueError) as exc:
        logger.exception("Could not clear analysis history")
        raise HTTPException(status_code=500, detail={
            "code": "HISTORY_CLEAR_FAILED",
            "message": "Analysis history could not be cleared. Check the backend logs for details.",
        }) from exc
    return {
        "deleted": counts["analysis_records"] + counts["monitoring_sessions"],
        "deleted_counts": counts,
    }


@router.get("/dashboard/stats")
def dashboard_stats():
    return database.dashboard_stats()


@router.post("/testing/run")
def run_system_tests(payload: dict):
    import subprocess
    run_type = str(payload.get("type", "system"))
    results = []
    started = time.perf_counter()
    if run_type in {"system", "all"}:
        checks = [
            ("Backend health", "http", lambda: __import__("urllib.request").request.urlopen(
                "http://127.0.0.1:8080/health", timeout=5).status == 200),
            ("Audio model readiness", "http", lambda: json.loads(
                __import__("urllib.request").request.urlopen(
                    "http://127.0.0.1:8080/model/readiness", timeout=30).read()
            ).get("status") == "READY"),
            ("Video model readiness", "http", lambda: json.loads(
                __import__("urllib.request").request.urlopen(
                    "http://127.0.0.1:8080/model/readiness/video", timeout=180).read()
            ).get("status") == "READY"),
            ("Database persistence", "database", lambda: bool(database.dashboard_stats())),
            ("Evaluation metrics API", "evaluation", lambda: json.loads(
                __import__("urllib.request").request.urlopen(
                    "http://127.0.0.1:8080/evaluation/metrics", timeout=30).read()
            ).get("status") in {"EVALUATED", "NOT_EVALUATED"}),
            ("Extension manifest", "extension", lambda: (
                Path(__file__).resolve().parents[3] / "extension/build/manifest.json"
            ).exists()),
            ("STT readiness", "transcription", lambda: transcription_service.load_model()),
            ("Privacy status", "privacy", lambda: bool(database.get_privacy()["privacy_mode"])),
            ("History persistence", "history", lambda: isinstance(database.list_analysis(), list)),
            ("Analysis job lifecycle", "jobs", lambda: (
                bool(database.create_job("audio", "registry-smoke.wav"))
            )),
            ("Monitoring session lifecycle", "monitoring", lambda: (
                bool(database.start_session("microphone", True)["session_id"])
            )),
        ]
        for name, category, check in checks:
            item_started = time.perf_counter()
            try:
                ok = bool(check())
                results.append({
                    "name": name, "category": category,
                    "expected": "Available and responsive",
                    "actual": "Available and responsive" if ok else "Unavailable",
                    "status": "PASSED" if ok else "FAILED",
                    "duration_ms": (time.perf_counter() - item_started) * 1000,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as exc:
                results.append({
                    "name": name, "category": category,
                    "expected": "Available and responsive",
                    "actual": str(exc),
                    "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}",
                    "duration_ms": (time.perf_counter() - item_started) * 1000,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
    return database.save_test_run(run_type, results)


@router.get("/testing/runs")
def testing_runs():
    return {"runs": database.list_test_runs()}


@router.delete("/testing/runs")
def clear_test_runs():
    return {"deleted": database.clear_test_runs()}


@router.post("/evaluation/runs")
def save_evaluation_run(payload: dict):
    return database.save_evaluation_run(
        payload.get("results", payload),
        payload.get("gaps"),
    )


@router.get("/evaluation/runs")
def evaluation_runs():
    return {"runs": database.list_evaluation_runs()}


@router.get("/gaps")
def gaps():
    return {"gaps": database.list_gaps()}


@router.post("/analysis/jobs")
def create_analysis_job(payload: dict):
    analysis_type = str(payload.get("analysis_type", "audio"))
    filename = str(payload.get("filename", "unnamed"))
    if analysis_type not in {"audio", "video", "transcription"}:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_ANALYSIS_TYPE",
            "message": "Unsupported analysis job type.",
        })
    return database.create_job(analysis_type, filename)


@router.get("/analysis/jobs")
def analysis_jobs():
    return {"jobs": database.list_jobs()}


@router.get("/analysis/jobs/{job_id}")
def get_analysis_job(job_id: str):
    job = database.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail={
            "code": "JOB_NOT_FOUND",
            "message": "Analysis job was not found.",
        })
    return job


@router.patch("/analysis/jobs/{job_id}")
def update_analysis_job(job_id: str, payload: dict):
    status = str(payload.get("status", "queued"))
    if status not in {"queued", "running", "completed", "failed", "cancelled"}:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_JOB_STATUS",
            "message": "Unsupported analysis job status.",
        })
    job = database.update_job(
        job_id,
        status,
        payload.get("progress"),
        payload.get("result"),
        payload.get("error"),
    )
    if not job:
        raise HTTPException(status_code=404, detail={
            "code": "JOB_NOT_FOUND",
            "message": "Analysis job was not found.",
        })
    return job


@router.get("/phase2/remaining-features")
def remaining_features():
    path = Path(__file__).resolve().parents[3] / "reports/phase-2-remaining-18-feature-completion-report.json"
    if path.exists():
        return json.loads(path.read_text())
    return {
        "status": "PARTIAL",
        "total_mandatory_features": 18,
        "features": [],
    }


@router.get("/privacy/status")
def privacy_status():
    settings = database.get_privacy()
    data_dir = Path(__file__).resolve().parents[3] / "data/media"
    media_bytes = sum(
        path.stat().st_size
        for path in data_dir.rglob("*")
        if path.is_file()
    ) if data_dir.exists() else 0
    return {
        "privacy_mode": bool(settings["privacy_mode"]),
        "retain_media": bool(settings["retain_media"]),
        "retention_days": settings["retention_days"],
        "local_processing": True,
        "external_transfer": False,
        "stored_media_bytes": media_bytes,
        "updated_at": settings["updated_at"],
    }


@router.patch("/privacy/status")
def update_privacy(payload: dict):
    return privacy_status_value(database.update_privacy(payload))


def privacy_status_value(settings):
    data_dir = Path(__file__).resolve().parents[3] / "data/media"
    media_bytes = sum(
        path.stat().st_size
        for path in data_dir.rglob("*")
        if path.is_file()
    ) if data_dir.exists() else 0
    return {
        "privacy_mode": bool(settings["privacy_mode"]),
        "retain_media": bool(settings["retain_media"]),
        "retention_days": settings["retention_days"],
        "local_processing": True,
        "external_transfer": False,
        "stored_media_bytes": media_bytes,
        "updated_at": settings["updated_at"],
    }


@router.post("/gaps")
def create_gap(payload: dict):
    return database.save_gap(payload)


@router.patch("/gaps/{gap_id}")
def update_gap(gap_id: str, payload: dict):
    gap = database.update_gap(gap_id, str(payload.get("status", "Open")))
    if not gap:
        raise HTTPException(status_code=404, detail={
            "code": "GAP_NOT_FOUND",
            "message": "Improvement gap was not found.",
        })
    return gap


class ScamRequest(BaseModel):
    text: str


def validate_upload(file: UploadFile) -> None:
    if not file.filename:
        raise HTTPException(status_code=400, detail={
            "code": "EMPTY_FILENAME",
            "message": "A file name is required.",
        })


@router.get("/health", response_model=HealthResult)
def health():
    return HealthResult(
        status="ok",
        local_only=settings.local_only,
        model_available=audio_service.load_model(),
    )


@router.get("/model/readiness", response_model=ModelReadinessResult)
def readiness():
    return ModelReadinessResult(**audio_service.readiness())


@router.post("/analyze/audio", response_model=AnalysisResult)
async def analyze_audio(
    file: UploadFile = File(...),
    save_original: bool = Form(False),
):
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail={
            "code": "FILE_TOO_LARGE",
            "message": f"Uploaded file exceeds {settings.max_upload_mb} MB.",
        })
    if not data:
        raise HTTPException(status_code=400, detail={
            "code": "EMPTY_FILE",
            "message": "Uploaded file is empty.",
        })
    try:
        result = audio_service.analyze(data)
    except RuntimeError as exc:
        if str(exc) == "MODEL_UNAVAILABLE":
            raise HTTPException(status_code=503, detail={
                "code": "MODEL_UNAVAILABLE",
                "message": "The pretrained model is unavailable or could not be loaded.",
            }) from exc
        raise
    except ValueError as exc:
        code = str(exc)
        if code == "EMPTY_OR_TRUNCATED_AUDIO":
            detail_code = "EMPTY_FILE"
        elif code == "AUDIO_HAS_NO_CHANNELS":
            detail_code = "INVALID_AUDIO"
        elif code == "UNSUPPORTED_OR_CORRUPT_AUDIO":
            detail_code = "UNSUPPORTED_OR_CORRUPT_AUDIO"
        else:
            detail_code = "INVALID_AUDIO"
        raise HTTPException(status_code=400, detail={
            "code": detail_code,
            "message": (
                "The uploaded file could not be decoded as valid audio."
                if detail_code == "UNSUPPORTED_OR_CORRUPT_AUDIO"
                else str(exc)
            ),
        }) from exc
    media_path = None
    if save_original:
        media_dir = Path(__file__).resolve().parents[3] / "data/media"
        media_dir.mkdir(parents=True, exist_ok=True)
        media_path = str(media_dir / f"{uuid.uuid4().hex}_{file.filename or 'audio'}")
        Path(media_path).write_bytes(data)
    database.save_analysis(
        "audio", file.filename or "Audio analysis", result,
        media_name=file.filename,
        media_mime=file.content_type,
        media_size=len(data),
        media_path=media_path,
    )
    return AnalysisResult(**result)


@router.websocket("/ws/analyze")
async def websocket_analyze(websocket: WebSocket):
    await websocket.accept()
    seen_sequences = set()
    smoother = LiveAnalysisSmoother()
    try:
        while True:
            message = await websocket.receive()
            if message.get("text"):
                try:
                    envelope = json.loads(message["text"])
                    sequence = envelope.get("sequence")
                    if isinstance(sequence, int):
                        if sequence in seen_sequences:
                            await websocket.send_json({
                                "type": "duplicate",
                                "sequence": sequence,
                            })
                            continue
                        seen_sequences.add(sequence)
                        if len(seen_sequences) > 1000:
                            seen_sequences.clear()
                    if envelope.get("type") == "pcm":
                        pcm = base64.b64decode(envelope["data"])
                        if len(pcm) % 2:
                            raise ValueError("PCM payload must contain 16-bit samples")
                        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
                        buffer = io.BytesIO()
                        sf.write(buffer, samples, int(envelope.get("sampleRate", 16000)), format="WAV")
                        result = smoother.update(audio_service.analyze(buffer.getvalue()))
                        if isinstance(sequence, int):
                            result["stream_sequence"] = sequence
                        await websocket.send_json(result)
                    elif envelope.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                    else:
                        await websocket.send_json({
                            "error": "UNSUPPORTED_MESSAGE",
                            "message": "Use PCM or ping messages.",
                        })
                except Exception as exc:
                    smoother.reset()
                    await websocket.send_json({
                        "error": "ANALYSIS_FAILED",
                        "message": str(exc),
                    })
            elif "bytes" in message:
                data = message["bytes"]
                if len(data) > settings.max_upload_mb * 1024 * 1024:
                    await websocket.send_json({
                        "error": "FILE_TOO_LARGE",
                        "message": "Streaming frame exceeds the configured limit.",
                    })
                    continue
                try:
                    result = smoother.update(audio_service.analyze(data))
                    await websocket.send_json(result)
                except Exception as exc:
                    smoother.reset()
                    await websocket.send_json({
                        "error": "ANALYSIS_FAILED",
                        "message": str(exc),
                    })
            elif message.get("type") == "websocket.disconnect":
                break
    except WebSocketDisconnect:
        pass


@router.get("/model/readiness/video")
def video_readiness():
    return video_service.readiness()


@router.post("/analyze/video")
async def analyze_video(
    file: UploadFile = File(...),
    save_original: bool = Form(False),
    analysis_depth: str = Form("standard"),
):
    validate_upload(file)
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail={"code": "FILE_TOO_LARGE"})
    if not data:
        raise HTTPException(status_code=400, detail={"code": "EMPTY_FILE"})
    sample_budget = video_service.ANALYSIS_DEPTHS.get(analysis_depth)
    if sample_budget is None:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_ANALYSIS_DEPTH",
            "message": "analysis_depth must be quick, standard, or detailed.",
        })
    try:
        result = video_service.analyze(
            data,
            max_sampled_frames=sample_budget,
            analysis_depth=analysis_depth,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "MODEL_UNAVAILABLE", "message": str(exc),
        }) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_VIDEO", "message": str(exc),
        }) from exc
    media_path = None
    if save_original:
        media_dir = Path(__file__).resolve().parents[3] / "data/media"
        media_dir.mkdir(parents=True, exist_ok=True)
        media_path = str(media_dir / f"{uuid.uuid4().hex}_{file.filename or 'video'}")
        Path(media_path).write_bytes(data)
    database.save_analysis(
        "video", file.filename or "Video analysis", result,
        media_name=file.filename,
        media_mime=file.content_type,
        media_size=len(data),
        media_path=media_path,
    )
    return result


@router.get("/speaker/readiness")
def speaker_readiness():
    return speaker_service.readiness()


@router.get("/transcription/readiness")
def transcription_readiness():
    return transcription_service.readiness()


@router.post("/transcribe/audio")
async def transcribe_audio(
    file: UploadFile = File(...),
    retain_transcript: bool = Form(False),
):
    validate_upload(file)
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail={
            "code": "FILE_TOO_LARGE",
            "message": f"Uploaded file exceeds {settings.max_upload_mb} MB.",
        })
    if not data:
        raise HTTPException(status_code=400, detail={
            "code": "EMPTY_FILE",
            "message": "Uploaded file is empty.",
        })
    try:
        result = transcription_service.transcribe(data)
        if retain_transcript:
            database.save_analysis(
                "transcription",
                file.filename or "Transcript analysis",
                result,
                media_name=file.filename,
                media_mime=file.content_type,
                media_size=len(data),
            )
        result["retained_in_history"] = retain_transcript
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "MODEL_UNAVAILABLE",
            "message": str(exc),
        }) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": str(exc),
            "message": "The uploaded audio could not be decoded.",
        }) from exc


@router.post("/video/attribution")
async def video_attribution(
    file: UploadFile = File(...),
    timestamp_seconds: float = Form(0.0),
):
    validate_upload(file)
    if not math.isfinite(timestamp_seconds) or timestamp_seconds < 0:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_TIMESTAMP",
            "message": "timestamp_seconds must be a finite nonnegative number.",
        })
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail={"code": "FILE_TOO_LARGE"})
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".mp4") as temp:
        temp.write(data)
        temp.flush()
        capture = cv2.VideoCapture(temp.name)
        if not capture.isOpened():
            raise HTTPException(status_code=400, detail={
                "code": "INVALID_VIDEO",
                "message": "Could not decode video.",
            })
        capture.set(cv2.CAP_PROP_POS_MSEC, timestamp_seconds * 1000)
        ok, frame = capture.read()
        actual_timestamp_ms = float(capture.get(cv2.CAP_PROP_POS_MSEC))
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        capture.release()
    if not ok:
        raise HTTPException(status_code=400, detail={
            "code": "NO_FRAMES",
            "message": "Video contains no decodable frames.",
        })
    try:
        result = attribution_service.image_attribution(frame)
        result["timestamp_seconds"] = (
            actual_timestamp_ms / 1000
            if math.isfinite(actual_timestamp_ms) and actual_timestamp_ms >= 0
            else timestamp_seconds
        )
        result["frame_index"] = (
            int(round(result["timestamp_seconds"] * fps))
            if fps > 0 and math.isfinite(fps)
            else None
        )
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "ATTRIBUTION_UNAVAILABLE",
            "message": str(exc),
        }) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": str(exc),
            "message": "A face could not be located for attribution at this timestamp.",
        }) from exc


@router.post("/notifications/test")
def notification_test(payload: dict):
    return {
        "status": "CONTROLLED_TEST_EVENT",
        "title": "DeepGuardAI controlled notification test",
        "message": "No AI model prediction was used.",
        "risk": payload.get("risk"),
        "permission_required": True,
        "browser_delivery": "MANUAL VERIFICATION REQUIRED",
    }


@router.post("/speaker/enroll")
async def speaker_enroll(
    subject_id: str = Form(...),
    consent: bool = Form(...),
    file: UploadFile = File(...),
):
    validate_upload(file)
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    try:
        return speaker_service.enroll(subject_id, consent, data)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "MODEL_UNAVAILABLE", "message": str(exc),
        }) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_REFERENCE", "message": str(exc),
        }) from exc


@router.post("/speaker/verify")
async def speaker_verify(
    subject_id: str = Form(...),
    file: UploadFile = File(...),
):
    validate_upload(file)
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    try:
        return speaker_service.verify(subject_id, data)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "MODEL_UNAVAILABLE", "message": str(exc),
        }) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={
            "code": "INSUFFICIENT_EVIDENCE", "message": str(exc),
        }) from exc


@router.delete("/speaker/reference/{subject_id}")
def delete_speaker_reference(subject_id: str):
    return speaker_service.delete_reference(subject_id)


@router.post("/analyze/lipsync")
async def analyze_lipsync(
    video: UploadFile = File(...),
    audio: UploadFile = File(None),
):
    validate_upload(video)
    if Path(video.filename or "").suffix.lower() not in {
        ".mp4", ".mov", ".mkv", ".webm", ".avi",
    }:
        raise HTTPException(status_code=415, detail={
            "code": "UNSUPPORTED_VIDEO_FORMAT",
            "message": "Supported video formats are MP4, MOV, MKV, WebM, and AVI.",
        })
    limit = settings.max_upload_mb * 1024 * 1024
    video_data = await video.read(limit + 1)
    if len(video_data) > limit:
        raise HTTPException(status_code=413, detail={
            "code": "FILE_TOO_LARGE",
            "message": f"Uploaded video exceeds {settings.max_upload_mb} MB.",
        })
    if not video_data:
        raise HTTPException(status_code=400, detail={
            "code": "EMPTY_FILE",
            "message": "Uploaded video is empty.",
        })
    audio_data = None
    audio_filename = "upload.wav"
    if audio is not None:
        validate_upload(audio)
        audio_data = await audio.read(limit + 1)
        if len(audio_data) > limit:
            raise HTTPException(status_code=413, detail={
                "code": "FILE_TOO_LARGE",
                "message": f"Uploaded audio exceeds {settings.max_upload_mb} MB.",
            })
        audio_filename = audio.filename or audio_filename
    logger.info(
        "Lip-sync analysis started (video_bytes=%d, separate_audio=%s)",
        len(video_data),
        audio_data is not None,
    )
    request_started = time.perf_counter()
    try:
        result = await run_in_threadpool(
            lipsync_service.analyze,
            video_data,
            audio_data,
            video.filename or "upload.mp4",
            audio_filename,
            settings.max_duration_seconds,
        )
        syncnet_result = await run_in_threadpool(
            syncnet_service.analyze,
            video_data,
            audio_data,
            video.filename or "upload.mp4",
            audio_filename,
            float(result["video_quality"]["duration_seconds"]),
            bool(result["audio_present"]),
        )
        result["syncnet_model"] = syncnet_result
        result["analysis_duration_ms"] = (time.perf_counter() - request_started) * 1000
        record = database.save_analysis(
            "lipsync",
            video.filename or "Lip-sync analysis",
            result,
        )
        logger.info(
            "Lip-sync analysis completed (analysis_id=%s, duration_ms=%.1f, audio_present=%s)",
            record["id"],
            result["analysis_duration_ms"],
            result["audio_present"],
        )
        return {
            **result,
            "analysis_id": record["id"],
            "created_at": record["createdAt"],
        }
    except ValueError as exc:
        logger.warning("Lip-sync media rejected: %s", exc)
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_MEDIA", "message": str(exc),
        }) from exc
    except SyncNetInferenceError as exc:
        logger.exception("SyncNet lip-sync inference failed")
        raise HTTPException(status_code=503, detail={
            "code": "SYNCNET_INFERENCE_FAILED",
            "message": str(exc),
        }) from exc
    except RuntimeError as exc:
        logger.error("Lip-sync decoder unavailable: %s", exc)
        raise HTTPException(status_code=503, detail={
            "code": "LIPSYNC_DECODER_UNAVAILABLE", "message": str(exc),
        }) from exc


@router.get("/lipsync/readiness")
def lipsync_model_readiness():
    return syncnet_service.readiness()


@router.post("/scam/intelligence")
def scam_intelligence(request: ScamRequest):
    if len(request.text.strip()) < 3:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_TRANSCRIPT",
            "message": "Transcript must contain at least 3 characters.",
        })
    result = scam_service.analyze(request.text)
    database.save_analysis("scam", "Transcript indicator analysis", result)
    return result


@router.post("/analyze/multimodal")
async def analyze_multimodal(
    audio: UploadFile = File(None),
    video: UploadFile = File(None),
    transcript: str = Form(None),
):
    if audio is None and video is None and not (transcript and transcript.strip()):
        raise HTTPException(status_code=400, detail={
            "code": "NO_EVIDENCE",
            "message": "Provide at least one audio, video, or transcript input.",
        })

    limit = settings.max_upload_mb * 1024 * 1024
    audio_result = None
    video_result = None
    audio_data = None
    video_data = None
    if audio is not None:
        validate_upload(audio)
        audio_data = await audio.read(limit + 1)
        if len(audio_data) > limit:
            raise HTTPException(status_code=413, detail={
                "code": "FILE_TOO_LARGE",
                "message": f"Uploaded audio exceeds {settings.max_upload_mb} MB.",
            })
        if not audio_data:
            raise HTTPException(status_code=400, detail={
                "code": "EMPTY_FILE",
                "message": "Uploaded audio is empty.",
            })
        try:
            audio_result = audio_service.analyze(audio_data)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail={
                "code": "AUDIO_ANALYSIS_UNAVAILABLE",
                "message": str(exc),
            }) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={
                "code": "INVALID_AUDIO",
                "message": str(exc),
            }) from exc
    if video is not None:
        validate_upload(video)
        video_data = await video.read(limit + 1)
        if len(video_data) > limit:
            raise HTTPException(status_code=413, detail={
                "code": "FILE_TOO_LARGE",
                "message": f"Uploaded video exceeds {settings.max_upload_mb} MB.",
            })
        if not video_data:
            raise HTTPException(status_code=400, detail={
                "code": "EMPTY_FILE",
                "message": "Uploaded video is empty.",
            })
        try:
            video_result = video_service.analyze(video_data)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail={
                "code": "VIDEO_ANALYSIS_UNAVAILABLE",
                "message": str(exc),
            }) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={
                "code": "INVALID_VIDEO",
                "message": str(exc),
            }) from exc
    scam_result = None
    if transcript and transcript.strip():
        if len(transcript.strip()) < 3:
            raise HTTPException(status_code=400, detail={
                "code": "INVALID_TRANSCRIPT",
                "message": "Transcript must contain at least 3 characters.",
            })
        scam_result = scam_service.analyze(transcript)
    result = fusion_service.fuse(
        audio=audio_result, video=video_result, scam=scam_result
    )
    result["analysis_id"] = str(uuid.uuid4())
    result["component_results"] = {
        key: value
        for key, value in (
            ("audio", audio_result),
            ("video", video_result),
            ("scam_intelligence", scam_result),
        )
        if value is not None
    }
    database.save_analysis(
        "multimodal",
        "Multimodal evidence analysis",
        result,
    )
    return result


@router.get("/evaluation/metrics")
def evaluation_metrics():
    root = Path(__file__).resolve().parents[3]
    results = {}
    for modality in ("audio", "video"):
        path = root / f"evaluation/{modality}-metrics.json"
        if path.exists():
            results[modality] = json.loads(path.read_text())
    if results:
        return {"status": "EVALUATED", "modalities": results}
    path = root / "evaluation/metrics.json"
    if path.exists():
        return json.loads(path.read_text())
    return {
        "status": "NOT_EVALUATED",
        "message": "No appropriately licensed labeled dataset has been evaluated.",
        "audio": None,
        "video": None,
    }


@router.get("/reports/frame-analysis-accuracy-improvement-report.{format}")
def frame_analysis_improvement_report(format: str):
    reports = {
        "json": ("frame-analysis-accuracy-improvement-report.json", "application/json"),
        "pdf": ("frame-analysis-accuracy-improvement-report.pdf", "application/pdf"),
    }
    if format not in reports:
        raise HTTPException(status_code=404, detail={
            "code": "REPORT_FORMAT_NOT_FOUND",
            "message": "Supported report formats are JSON and PDF.",
        })
    filename, media_type = reports[format]
    path = Path(__file__).resolve().parents[3] / "reports" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail={
            "code": "REPORT_NOT_GENERATED",
            "message": "Run the video evaluation and report generator first.",
        })
    return FileResponse(path, media_type=media_type, filename=filename)


@router.post("/evaluation/run")
def run_evaluation(payload: dict):
    modality = str(payload.get("modality", "")).lower()
    limit = min(int(payload.get("limit", 10)), 25)
    project_root = Path(__file__).resolve().parents[3]
    sample_results = []
    if modality == "audio":
        genuine_dir = project_root / "datasets/audio/genuine"
        synthetic_dir = project_root / "datasets/audio/synthetic"
        rows = []
        latencies = []
        inconclusive_count = 0
        inference_failures = {}
        genuine = sorted(genuine_dir.glob("*"))[:limit]
        synthetic = sorted(synthetic_dir.glob("*"))[:limit]
        for label, paths in ((0, genuine), (1, synthetic)):
            for path in paths:
                if path.suffix.lower() not in {".wav", ".mp3", ".flac", ".ogg", ".m4a"}:
                    continue
                try:
                    with open(path, "rb") as handle:
                        started = time.perf_counter()
                        result = audio_service.analyze(handle.read())
                    latencies.append((time.perf_counter() - started) * 1000)
                    score = result.get("actual_model_score")
                    if (isinstance(score, (int, float)) and not isinstance(score, bool)
                            and math.isfinite(score) and 0 <= score <= 1):
                        rows.append((label, float(score)))
                    else:
                        inconclusive_count += 1
                except Exception as exc:
                    name = type(exc).__name__
                    inference_failures[name] = inference_failures.get(name, 0) + 1
        source = "garystafford/deepfake-audio-detection (CC-BY-4.0)"
        target_metric_name = "audio"
    elif modality == "video":
        genuine_dir = project_root / "datasets/video/genuine"
        synthetic_dir = project_root / "datasets/video/synthetic"
        rows = []
        latencies = []
        inconclusive_count = 0
        inference_failures = {}
        genuine = sorted(genuine_dir.glob("*"))[:limit]
        synthetic = sorted(synthetic_dir.glob("*"))[:limit]
        for label, paths in ((0, genuine), (1, synthetic)):
            for path in paths:
                if path.suffix.lower() not in {".mp4", ".mov", ".avi", ".mkv", ".webm"}:
                    continue
                try:
                    with open(path, "rb") as handle:
                        started = time.perf_counter()
                        result = video_service.analyze(handle.read())
                    latencies.append((time.perf_counter() - started) * 1000)
                    score = result.get("actual_model_score")
                    sample_results.append({
                        "filename": path.name,
                        "label": "synthetic" if label else "genuine",
                        "assessment": result.get("assessment"),
                        "provisional_model_classification": result.get(
                            "provisional_model_classification"
                        ),
                        "actual_model_score": score,
                        "video_quality": result.get("video_quality"),
                        "frame_scores": result.get("frame_scores", []),
                    })
                    if result.get("assessment") == "INCONCLUSIVE":
                        inconclusive_count += 1
                    if (isinstance(score, (int, float)) and not isinstance(score, bool)
                            and math.isfinite(score) and 0 <= score <= 1):
                        rows.append((label, float(score)))
                    elif result.get("assessment") != "INCONCLUSIVE":
                        inconclusive_count += 1
                except Exception as exc:
                    name = type(exc).__name__
                    inference_failures[name] = inference_failures.get(name, 0) + 1
                    sample_results.append({
                        "filename": path.name,
                        "label": "synthetic" if label else "genuine",
                        "assessment": "ANALYSIS_FAILED",
                        "error": name,
                    })
        source = "angads24/deepfake-video (CC-BY-SA-4.0)"
        target_metric_name = "video"
    else:
        raise HTTPException(status_code=400, detail={
            "code": "INVALID_MODALITY",
            "message": "modality must be audio or video",
        })

    if not rows:
        return {
            "status": "NOT_EVALUATED",
            "modality": modality,
            "sample_count": len(sample_results) if modality == "video" else 0,
            "inconclusive_count": inconclusive_count,
            "inference_failures": inference_failures,
            **({"sample_results": sample_results} if modality == "video" else {}),
            "reason": "No labeled samples produced a usable model score.",
        }
    labels = np.array([row[0] for row in rows])
    scores = np.array([row[1] for row in rows])
    calculated = compute_metrics(labels.tolist(), scores.tolist(), threshold=0.65)
    cm = calculated["confusion_matrix"]["matrix"]
    tn = calculated["confusion_matrix"]["true_negatives"]
    fp = calculated["confusion_matrix"]["false_positives"]
    fn = calculated["confusion_matrix"]["false_negatives"]
    tp = calculated["confusion_matrix"]["true_positives"]
    metrics = {
        "status": "EVALUATED",
        "modality": target_metric_name,
        "dataset": source,
        "evaluation_date": datetime.now(timezone.utc).isoformat(),
        "threshold": 0.65,
        "threshold_semantics": "Provisional score threshold for smoke-test metrics only; the video analysis assessment remains inconclusive.",
        "sample_count": len(sample_results) if modality == "video" else len(rows) + inconclusive_count,
        "scored_sample_count": len(rows),
        "inconclusive_count": inconclusive_count,
        "inference_failures": inference_failures,
        "genuine_count": int(np.sum(labels == 0)),
        "synthetic_count": int(np.sum(labels == 1)),
        "accuracy": calculated["accuracy"],
        "balanced_accuracy": calculated["balanced_accuracy"],
        "precision": calculated["precision"],
        "recall": calculated["recall"],
        "f1": calculated["f1"],
        "equal_error_rate": calculated["equal_error_rate"],
        "roc_auc": calculated["roc_auc"],
        "false_positive_rate": calculated["false_positive_rate"],
        "false_negative_rate": calculated["false_negative_rate"],
        "specificity": calculated["specificity"],
        "confusion_matrix": {
            "labels": ["genuine", "synthetic"],
            "matrix": cm,
            "true_positives": int(tp),
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
        },
        "median_latency_ms": float(np.median(latencies)) if latencies else None,
        "p95_latency_ms": float(np.percentile(latencies, 95)) if latencies else None,
        **({
            "classification_status": "INCONCLUSIVE_UNTIL_INDEPENDENTLY_VALIDATED",
            "evaluation_protocol": {
                "type": "local_smoke_evaluation",
                "independent_held_out_test": False,
                "generator_provenance": "not established",
                "frame_level_ground_truth_available": False,
                "frame_level_metrics": "NOT_COMPUTED",
                "limitations": [
                    "The local sample is small and not partitioned into development, validation, and independent final-test sets.",
                    "The threshold metrics describe provisional score-threshold behavior, not the user-facing inconclusive assessment.",
                    "No cross-generator generalization claim is supported.",
                ],
            },
            "sample_results": sample_results,
        } if modality == "video" else {}),
    }
    metrics_path = project_root / f"evaluation/{modality}-metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2))
    results_path = project_root / "evaluation/results.csv"
    fields = [
        "modality", "dataset", "generator", "condition", "accuracy",
        "balanced_accuracy", "precision", "recall", "f1",
        "false_positive_rate", "false_negative_rate", "equal_error_rate",
        "roc_auc", "specificity", "sample_count", "median_latency_ms",
        "p95_latency_ms",
    ]
    results_by_modality = {}
    for metric_modality in ("audio", "video"):
        metric_file = project_root / f"evaluation/{metric_modality}-metrics.json"
        if metric_modality == modality:
            modality_metrics = metrics
        elif metric_file.exists():
            modality_metrics = json.loads(metric_file.read_text())
        else:
            continue
        if modality_metrics.get("status") != "EVALUATED":
            continue
        results_by_modality[metric_modality] = {
            "modality": metric_modality,
            "dataset": str(modality_metrics.get("dataset", "")).split()[0],
            "generator": "unreported",
            "condition": "mixed",
            **{
                key: modality_metrics.get(key)
                for key in fields
                if key in modality_metrics
            },
        }
    with results_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results_by_modality.values())
    return metrics


@router.get("/compression/results")
def compression_results():
    root = Path(__file__).resolve().parents[3]
    path = root / "evaluation/compression-results.json"
    if not path.exists():
        return {
            "status": "NOT_EVALUATED",
            "message": "Compression benchmark has not been evaluated.",
        }
    return json.loads(path.read_text())


@router.post("/compression/run")
def run_compression(payload: dict):
    limit = min(int(payload.get("limit", 4)), 8)
    root = Path(__file__).resolve().parents[3]
    source = root / "datasets/audio"
    conditions = ["clean", "mp3", "ogg", "low_bitrate", "resampled", "noise"]
    results = []
    rng = np.random.default_rng(42)
    for label_name, label in (("genuine", 0), ("synthetic", 1)):
        folder = source / ("genuine" if label_name == "genuine" else "synthetic")
        for path in sorted(folder.glob("*"))[:limit]:
            try:
                audio, sr = sf.read(path, dtype="float32")
                if audio.ndim > 1:
                    audio = audio.mean(axis=1)
                for condition in conditions:
                    samples = audio
                    condition_sr = sr
                    if condition == "low_bitrate":
                        condition_sr = 8000
                        gcd = np.gcd(sr, condition_sr)
                        samples = resample_poly(samples, condition_sr // gcd, sr // gcd)
                    elif condition == "resampled":
                        gcd = np.gcd(sr, 11025)
                        samples = resample_poly(samples, 11025 // gcd, sr // gcd)
                        condition_sr = 11025
                    elif condition == "noise":
                        samples = samples + rng.normal(0, 0.01, samples.shape).astype(np.float32)
                    buffer = io.BytesIO()
                    if condition == "mp3":
                        sf.write(buffer, samples, condition_sr, format="MP3")
                    elif condition == "ogg":
                        sf.write(buffer, samples, condition_sr, format="OGG")
                    else:
                        sf.write(buffer, samples, condition_sr, format="WAV")
                    started = time.perf_counter()
                    result = audio_service.analyze(buffer.getvalue())
                    elapsed = (time.perf_counter() - started) * 1000
                    results.append({
                        "label": label_name,
                        "ground_truth": label,
                        "condition": condition,
                        "score": float(result["actual_model_score"]),
                        "assessment": result["assessment"],
                        "latency_ms": elapsed,
                    })
            except Exception as exc:
                results.append({
                    "label": label_name,
                    "condition": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                })
    if not results:
        report = {
            "status": "NOT_EVALUATED",
            "message": "No labeled local audio samples were available.",
        }
    else:
        valid = [row for row in results if "score" in row]
        report = {
            "status": "EVALUATED",
            "evaluation_date": datetime.now(timezone.utc).isoformat(),
            "sample_count": len(valid),
            "conditions": conditions,
            "aac_test": "NOT_AVAILABLE",
            "aac_reason": "FFmpeg/AAC encoder is not installed.",
            "platform_testing": "NOT_TESTED",
            "results": valid,
        }
        for condition in conditions:
            rows = [row for row in valid if row["condition"] == condition]
            if rows:
                report.setdefault("summary", {})[condition] = {
                    "sample_count": len(rows),
                    "median_score": float(np.median([row["score"] for row in rows])),
                    "median_latency_ms": float(np.median([row["latency_ms"] for row in rows])),
                }
    (root / "evaluation/compression-results.json").write_text(json.dumps(report, indent=2))
    return report


@router.get("/onnx/status")
def onnx_status():
    root = Path(__file__).resolve().parents[3]
    export_path = root / "models/audio_wav2vec2.onnx"
    quantized_path = root / "models/audio_wav2vec2.int8.onnx"
    video_quantized = root / "models/weights/deepfake-image-onnx/onnx/model_quantized.onnx"
    parity_path = root / "evaluation/onnx-parity.json"
    parity = json.loads(parity_path.read_text()) if parity_path.exists() else {
        "status": "NOT_TESTED",
        "reason": "Numerical parity has not been recorded.",
    }
    return {
        "pytorch_status": "WORKING",
        "onnx_export": "WORKING" if export_path.exists() else "NOT_IMPLEMENTED",
        "onnx_export_path": str(export_path),
        "onnx_enabled": False,
        "onnx_parity": parity,
        "video_quantized_asset": "WORKING" if video_quantized.exists() else "NOT_AVAILABLE",
        "video_quantized_path": str(video_quantized),
        "quantized_status": "WORKING" if quantized_path.exists() else "BLOCKED",
        "quantized_error":
            None if quantized_path.exists() else "Expected mul_2 to be an initializer",
        "enabled_for_inference": False,
        "reason": "Export/parity/quantization validation is incomplete.",
    }


@router.get("/performance/stats")
def performance_stats():
    import psutil
    process = psutil.Process()
    audio_file = Path(__file__).resolve().parents[3] / "datasets/audio/genuine/real_001.flac"
    audio_latency = None
    if audio_file.exists():
        try:
            with open(audio_file, "rb") as handle:
                started = time.perf_counter()
                result = audio_service.analyze(handle.read())
                audio_latency = (time.perf_counter() - started) * 1000
        except Exception:
            audio_latency = None
    model_paths = [
        Path(__file__).resolve().parents[3] / "models/weights/deepfake-audio-wav2vec2",
        Path(__file__).resolve().parents[3] / "models/weights/deepfake-image-vit",
        Path(__file__).resolve().parents[3] / "models/weights/stt",
    ]
    model_sizes = {}
    for path in model_paths:
        if path.exists():
            model_sizes[str(path.name)] = sum(
                p.stat().st_size for p in path.rglob("*") if p.is_file()
            )
    return {
        "status": "PARTIAL",
        "hardware": {
            "platform": os.uname().sysname,
            "machine": os.uname().machine,
        },
        "process": {
            "cpu_percent": process.cpu_percent(interval=0.1),
            "rss_bytes": process.memory_info().rss,
        },
        "audio_inference_latency_ms": audio_latency,
        "model_sizes_bytes": model_sizes,
        "audio": {
            "model": "Hemgg/Deepfake-audio-detection",
            "measured_status": "Smoke test only; no dataset benchmark",
        },
        "video": video_service.readiness(),
        "onnx": onnx_status(),
    }
