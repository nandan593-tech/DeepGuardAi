import json
import os
import sqlite3
import tempfile
import uuid
import hashlib
import numpy as np
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


def _downsample_waveform(values: List, maximum: int = 600) -> tuple[List, List[int]]:
    if len(values) <= maximum:
        return values, list(range(len(values)))

    bucket_count = max(1, maximum // 2)
    edges = np.linspace(0, len(values), bucket_count + 1, dtype=int)
    selected = set()
    for start, end in zip(edges[:-1], edges[1:]):
        if end <= start:
            continue
        bucket = values[start:end]
        if isinstance(bucket[0], dict):
            low_index = min(
                range(start, end),
                key=lambda index: float(values[index].get("min", values[index].get("rms", 0))),
            )
            high_index = max(
                range(start, end),
                key=lambda index: float(values[index].get("max", values[index].get("rms", 0))),
            )
        else:
            low_index = min(range(start, end), key=lambda index: float(values[index]))
            high_index = max(range(start, end), key=lambda index: float(values[index]))
        selected.add(low_index)
        selected.add(high_index)
    indices = sorted(selected)[:maximum]
    return [values[index] for index in indices], indices


def _downsample_series(values: List, maximum: int = 600) -> List:
    if len(values) <= maximum:
        return values
    indices = np.linspace(0, len(values) - 1, maximum).astype(int)
    return [values[int(index)] for index in indices]


class DatabaseService:
    def __init__(self, path: Optional[Path] = None) -> None:
        root = Path(__file__).resolve().parents[3]
        data_dir = root / "data"
        data_dir.mkdir(exist_ok=True)
        self.path = Path(path) if path is not None else data_dir / "deepguard.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def init_db(self) -> None:
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS analysis_jobs (
                    id TEXT PRIMARY KEY,
                    analysis_type TEXT NOT NULL,
                    filename TEXT,
                    status TEXT NOT NULL,
                    progress REAL,
                    result_json TEXT,
                    error TEXT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT
                );
                CREATE TABLE IF NOT EXISTS privacy_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    privacy_mode INTEGER NOT NULL DEFAULT 1,
                    retain_media INTEGER NOT NULL DEFAULT 0,
                    retention_days INTEGER NOT NULL DEFAULT 7,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS analysis_records (
                    id TEXT PRIMARY KEY,
                    analysis_type TEXT NOT NULL,
                    title TEXT,
                    classification TEXT,
                    risk_score REAL,
                    result_json TEXT,
                    media_path TEXT,
                    media_name TEXT,
                    media_mime TEXT,
                    media_size INTEGER,
                    sha256 TEXT,
                    record_type TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS monitoring_sessions (
                    id TEXT PRIMARY KEY,
                    source TEXT,
                    status TEXT,
                    consent INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT,
                    stopped_at TEXT,
                    summary_json TEXT,
                    waveform_json TEXT,
                    risk_timeline_json TEXT,
                    confidence_timeline_json TEXT,
                    classification_timeline_json TEXT,
                    transcript_json TEXT,
                    media_path TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS monitoring_events (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    classification TEXT,
                    risk_score REAL,
                    confidence REAL,
                    audio_quality REAL,
                    latency_ms REAL,
                    event_json TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS test_runs (
                    id TEXT PRIMARY KEY,
                    run_type TEXT,
                    status TEXT,
                    summary_json TEXT,
                    results_json TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS evaluation_runs (
                    id TEXT PRIMARY KEY,
                    application_version TEXT,
                    configuration_json TEXT,
                    results_json TEXT,
                    gaps_json TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gaps (
                    id TEXT PRIMARY KEY,
                    feature TEXT,
                    description TEXT,
                    evidence TEXT,
                    root_cause TEXT,
                    solution TEXT,
                    priority TEXT,
                    status TEXT,
                    acceptance TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)
            for statement in (
                "ALTER TABLE analysis_records ADD COLUMN sha256 TEXT",
                "ALTER TABLE analysis_records ADD COLUMN record_type TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN waveform_json TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN risk_timeline_json TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN confidence_timeline_json TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN classification_timeline_json TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN transcript_json TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN media_sha256 TEXT",
                "ALTER TABLE monitoring_sessions ADD COLUMN media_name TEXT",
            ):
                try:
                    con.execute(statement)
                except sqlite3.OperationalError:
                    pass

    def save_analysis(self, analysis_type: str, title: str, result: Dict,
                      media_name: Optional[str] = None,
                      media_mime: Optional[str] = None,
                      media_size: Optional[int] = None,
                      media_path: Optional[str] = None) -> Dict:
        record_id = str(uuid.uuid4())
        classification = str(result.get("assessment") or result.get("risk_category") or result.get("status") or "")
        score = result.get("actual_model_score")
        risk_score = float(score * 100) if isinstance(score, (int, float)) else result.get("overall_risk_score")
        sha256 = None
        if media_path:
            sha256 = hashlib.sha256(Path(media_path).read_bytes()).hexdigest()
        with self.connect() as con:
            con.execute(
                "INSERT INTO analysis_records "
                "(id,analysis_type,title,classification,risk_score,result_json,media_path,media_name,media_mime,media_size,sha256,record_type,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (record_id, analysis_type, title, classification,
                 risk_score, json.dumps(result), media_path, media_name,
                 media_mime, media_size, sha256, analysis_type,
                 datetime.now(timezone.utc).isoformat()),
            )
        return self.get_analysis(record_id)

    def get_analysis(self, record_id: str) -> Optional[Dict]:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM analysis_records WHERE id=?", (record_id,)
            ).fetchone()
        return self._analysis_dict(row) if row else None

    def _analysis_dict(self, row: sqlite3.Row) -> Dict:
        item = dict(row)
        item["type"] = item["analysis_type"]
        item["result"] = json.loads(item.pop("result_json") or "{}")
        item["createdAt"] = item.pop("created_at")
        item["mediaAvailable"] = bool(item.get("media_path"))
        return item

    def list_analysis(self, limit: int = 200) -> List[Dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM analysis_records ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._analysis_dict(row) for row in rows]

    def delete_analysis(self, record_id: str) -> bool:
        record = self.get_analysis(record_id)
        if record and record.get("media_path"):
            try:
                Path(record["media_path"]).unlink(missing_ok=True)
            except OSError:
                pass
        with self.connect() as con:
            changed = con.execute(
                "DELETE FROM analysis_records WHERE id=?", (record_id,)
            ).rowcount
        return changed > 0

    def clear_analysis(self) -> Dict:
        media_root = (self.path.parent / "media").resolve()
        staged_media: List[tuple[Path, Path]] = []
        staging_dir: Optional[Path] = None
        con = self.connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            records = con.execute(
                "SELECT media_path FROM analysis_records"
            ).fetchall()
            sessions = con.execute(
                "SELECT media_path FROM monitoring_sessions"
            ).fetchall()
            media_paths: Dict[str, Path] = {}
            for row in [*records, *sessions]:
                if not row["media_path"]:
                    continue
                path = Path(os.path.abspath(row["media_path"]))
                resolved = path.resolve(strict=False)
                if resolved == media_root or not resolved.is_relative_to(media_root):
                    raise ValueError("Retained media path is outside the managed media directory")
                if path.is_dir():
                    raise ValueError("A retained media path points to a directory")
                media_paths[str(path)] = path

            existing_media = [
                path for path in media_paths.values()
                if path.exists() or path.is_symlink()
            ]
            if existing_media:
                staging_dir = Path(tempfile.mkdtemp(
                    prefix=".deepguard-clear-",
                    dir=media_root,
                ))
                for index, path in enumerate(existing_media):
                    staged_path = staging_dir / f"{index}-{path.name}"
                    os.replace(path, staged_path)
                    staged_media.append((path, staged_path))

            deleted_events = con.execute(
                "DELETE FROM monitoring_events "
                "WHERE session_id IN (SELECT id FROM monitoring_sessions)"
            ).rowcount
            deleted_sessions = con.execute(
                "DELETE FROM monitoring_sessions"
            ).rowcount
            deleted_records = con.execute(
                "DELETE FROM analysis_records"
            ).rowcount
            con.commit()
        except Exception as exc:
            con.rollback()
            restore_errors = []
            for original_path, staged_path in reversed(staged_media):
                try:
                    os.replace(staged_path, original_path)
                except OSError as restore_error:
                    restore_errors.append(restore_error)
            if staging_dir:
                try:
                    staging_dir.rmdir()
                except OSError:
                    pass
            if restore_errors:
                raise RuntimeError(
                    "History clearing failed and retained media could not be fully restored"
                ) from exc
            raise
        finally:
            con.close()

        media_cleanup_errors = []
        for original_path, staged_path in staged_media:
            try:
                staged_path.unlink()
            except OSError as exc:
                media_cleanup_errors.append({
                    "file": original_path.name,
                    "error": str(exc),
                })
        if staging_dir:
            try:
                staging_dir.rmdir()
            except OSError as exc:
                media_cleanup_errors.append({
                    "file": "staging directory",
                    "error": str(exc),
                })

        return {
            "analysis_records": deleted_records,
            "monitoring_sessions": deleted_sessions,
            "monitoring_events": deleted_events,
            "media_cleanup_errors": media_cleanup_errors,
        }

    def dashboard_stats(self) -> Dict:
        records = self.list_analysis()
        types = {}
        classifications = {}
        for record in records:
            types[record["analysis_type"]] = types.get(record["analysis_type"], 0) + 1
            key = str(record.get("classification") or "UNKNOWN")
            classifications[key] = classifications.get(key, 0) + 1
        risks = [float(r["risk_score"]) for r in records if r.get("risk_score") is not None]
        return {
            "total_analyses": len(records),
            "analysis_types": types,
            "classifications": classifications,
            "average_risk": sum(risks) / len(risks) if risks else None,
            "latest_analysis": records[0] if records else None,
        }

    def start_session(self, source: str, consent: bool) -> Dict:
        if not consent:
            raise ValueError("Explicit participant consent is required")
        session_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO monitoring_sessions "
                "(id,source,status,consent,started_at,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (session_id, source, "MONITORING", 1, now, now),
            )
        return {"session_id": session_id, "status": "MONITORING", "started_at": now}

    def save_event(self, session_id: str, event: Dict) -> Dict:
        event_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO monitoring_events "
                "(id,session_id,classification,risk_score,confidence,audio_quality,latency_ms,event_json,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (event_id, session_id, event.get("assessment"),
                 event.get("risk_score"), event.get("confidence"),
                 event.get("audio_quality"), event.get("inference_latency_ms"),
                 json.dumps(event), now),
            )
        return {"event_id": event_id, "session_id": session_id, "saved": True}

    def stop_session(self, session_id: str, summary: Dict) -> Dict:
        now = datetime.now(timezone.utc).isoformat()
        summary = dict(summary)
        waveform = summary.get("waveform")
        if isinstance(waveform, list):
            original_length = len(waveform)
            waveform, selected_indices = _downsample_waveform(waveform)
            summary["waveform"] = waveform
            timestamps = summary.get("waveform_timestamps")
            if isinstance(timestamps, list) and len(timestamps) == original_length:
                summary["waveform_timestamps"] = [
                    timestamps[index] for index in selected_indices
                ]
            elif waveform and isinstance(waveform[0], dict):
                summary["waveform_timestamps"] = [
                    point.get("time_seconds") for point in waveform
                ]
            for key in (
                "risk_timeline",
                "confidence_timeline",
                "classification_timeline",
                "detection_timestamps",
                "suspicious_timestamps",
                "suspicious_intervals",
            ):
                if isinstance(summary.get(key), list):
                    summary[key] = _downsample_series(summary[key])
        else:
            waveform = None
        with self.connect() as con:
            con.execute(
                "UPDATE monitoring_sessions SET status='STOPPED',stopped_at=?,summary_json=?,"
                "waveform_json=?,risk_timeline_json=?,confidence_timeline_json=?,"
                "classification_timeline_json=?,transcript_json=? "
                "WHERE id=?",
                (
                    now,
                    json.dumps(summary),
                    json.dumps(waveform) if isinstance(waveform, list) else None,
                    json.dumps(summary.get("risk_timeline")) if isinstance(summary.get("risk_timeline"), list) else None,
                    json.dumps(summary.get("confidence_timeline")) if isinstance(summary.get("confidence_timeline"), list) else None,
                    json.dumps(summary.get("classification_timeline")) if isinstance(summary.get("classification_timeline"), list) else None,
                    json.dumps(summary.get("transcript")) if isinstance(summary.get("transcript"), list) else None,
                    session_id,
                ),
            )
        return self.get_session(session_id)

    def get_session(self, session_id: str) -> Optional[Dict]:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM monitoring_sessions WHERE id=?", (session_id,)
            ).fetchone()
            events = con.execute(
                "SELECT event_json FROM monitoring_events WHERE session_id=? ORDER BY created_at",
                (session_id,),
            ).fetchall()
        if not row:
            return None
        item = dict(row)
        item["summary"] = json.loads(item.pop("summary_json") or "{}")
        item["waveform"] = json.loads(item.pop("waveform_json") or "[]")
        item["risk_timeline"] = json.loads(item.pop("risk_timeline_json") or "[]")
        item["confidence_timeline"] = json.loads(item.pop("confidence_timeline_json") or "[]")
        item["classification_timeline"] = json.loads(item.pop("classification_timeline_json") or "[]")
        item["transcript"] = json.loads(item.pop("transcript_json") or "[]")
        item["media_available"] = bool(item.get("media_path"))
        if item["media_available"]:
            try:
                path = Path(item["media_path"])
                item["media_size"] = path.stat().st_size
                item["media_sha256"] = item.pop("media_sha256", None) or hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                item["media_available"] = False
        item["events"] = [json.loads(e["event_json"]) for e in events]
        return item

    def delete_session(self, session_id: str) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        if session.get("media_path"):
            try:
                Path(session["media_path"]).unlink(missing_ok=True)
            except OSError:
                pass
        with self.connect() as con:
            con.execute(
                "DELETE FROM monitoring_events WHERE session_id=?",
                (session_id,),
            )
            changed = con.execute(
                "DELETE FROM monitoring_sessions WHERE id=?",
                (session_id,),
            ).rowcount
        return changed > 0

    def save_test_run(self, run_type: str, results: List[Dict]) -> Dict:
        run_id = str(uuid.uuid4())
        passed = sum(r["status"] == "PASSED" for r in results)
        failed = sum(r["status"] == "FAILED" for r in results)
        summary = {"total": len(results), "passed": passed, "failed": failed,
                   "skipped": sum(r["status"] == "SKIPPED" for r in results)}
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO test_runs (id,run_type,status,summary_json,results_json,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (run_id, run_type,
                 "PASSED" if failed == 0 else "FAILED",
                 json.dumps(summary), json.dumps(results), now),
            )
        return {"id": run_id, "run_type": run_type, "summary": summary,
                "results": results, "created_at": now}

    def list_test_runs(self, limit: int = 50) -> List[Dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM test_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{
            "id": r["id"], "run_type": r["run_type"], "status": r["status"],
            "summary": json.loads(r["summary_json"]),
            "results": json.loads(r["results_json"]),
            "created_at": r["created_at"],
        } for r in rows]

    def clear_test_runs(self) -> int:
        with self.connect() as con:
            changed = con.execute("DELETE FROM test_runs").rowcount
        return changed

    def save_evaluation_run(self, results: Dict, gaps: Optional[List[Dict]] = None) -> Dict:
        run_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO evaluation_runs "
                "(id,application_version,configuration_json,results_json,gaps_json,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (run_id, "0.4.0",
                 json.dumps(results.get("configuration", {})),
                 json.dumps(results),
                 json.dumps(gaps or []),
                 now),
            )
        return {
            "id": run_id,
            "application_version": "0.4.0",
            "configuration": results.get("configuration", {}),
            "results": results,
            "gaps": gaps or [],
            "created_at": now,
        }

    def list_evaluation_runs(self, limit: int = 50) -> List[Dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM evaluation_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{
            "id": r["id"],
            "application_version": r["application_version"],
            "configuration": json.loads(r["configuration_json"] or "{}"),
            "results": json.loads(r["results_json"] or "{}"),
            "gaps": json.loads(r["gaps_json"] or "[]"),
            "created_at": r["created_at"],
        } for r in rows]

    def create_job(
        self,
        analysis_type: str,
        filename: str,
    ) -> Dict:
        job_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO analysis_jobs "
                "(id,analysis_type,filename,status,progress,result_json,error,started_at,ended_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (job_id, analysis_type, filename, "queued", None, None, None, now, None),
            )
        return self.get_job(job_id)

    def update_job(
        self,
        job_id: str,
        status: str,
        progress: Optional[float] = None,
        result: Optional[Dict] = None,
        error: Optional[str] = None,
    ) -> Optional[Dict]:
        now = datetime.now(timezone.utc).isoformat() if status in {
            "completed", "failed", "cancelled",
        } else None
        with self.connect() as con:
            con.execute(
                "UPDATE analysis_jobs "
                "SET status=?,progress=?,result_json=?,error=?,ended_at=COALESCE(?,ended_at) "
                "WHERE id=?",
                (
                    status,
                    progress,
                    json.dumps(result) if result is not None else None,
                    error,
                    now,
                    job_id,
                ),
            )
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> Optional[Dict]:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM analysis_jobs WHERE id=?",
                (job_id,),
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["result"] = json.loads(item.pop("result_json") or "null")
        return item

    def list_jobs(self, limit: int = 100) -> List[Dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM analysis_jobs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        jobs = []
        for row in rows:
            item = dict(row)
            item["result"] = json.loads(item.pop("result_json") or "null")
            jobs.append(item)
        return jobs

    def save_gap(self, gap: Dict) -> Dict:
        gap_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "INSERT INTO gaps (id,feature,description,evidence,root_cause,solution,priority,status,acceptance,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (gap_id, gap.get("feature"), gap.get("description"), gap.get("evidence"),
                 gap.get("root_cause"), gap.get("solution"), gap.get("priority", "P2"),
                 gap.get("status", "Open"), gap.get("acceptance"), now, now),
            )
        return self.get_gap(gap_id)

    def get_gap(self, gap_id: str) -> Optional[Dict]:
        with self.connect() as con:
            row = con.execute("SELECT * FROM gaps WHERE id=?", (gap_id,)).fetchone()
        return dict(row) if row else None

    def list_gaps(self) -> List[Dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM gaps ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    def update_gap(self, gap_id: str, status: str) -> Optional[Dict]:
        with self.connect() as con:
            con.execute(
                "UPDATE gaps SET status=?,updated_at=? WHERE id=?",
                (status, datetime.now(timezone.utc).isoformat(), gap_id),
            )
        return self.get_gap(gap_id)

    def get_privacy(self) -> Dict:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM privacy_settings WHERE id=1"
            ).fetchone()
            if not row:
                now = datetime.now(timezone.utc).isoformat()
                con.execute(
                    "INSERT INTO privacy_settings "
                    "(id,privacy_mode,retain_media,retention_days,updated_at) "
                    "VALUES (1,1,0,7,?)",
                    (now,),
                )
                row = con.execute(
                    "SELECT * FROM privacy_settings WHERE id=1"
                ).fetchone()
        return dict(row)

    def update_privacy(self, payload: Dict) -> Dict:
        current = self.get_privacy()
        privacy_mode = int(payload.get("privacy_mode", current["privacy_mode"]))
        retain_media = int(payload.get("retain_media", current["retain_media"]))
        retention_days = max(1, int(payload.get("retention_days", current["retention_days"])))
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute(
                "UPDATE privacy_settings "
                "SET privacy_mode=?,retain_media=?,retention_days=?,updated_at=? "
                "WHERE id=1",
                (privacy_mode, retain_media, retention_days, now),
            )
        return self.get_privacy()
