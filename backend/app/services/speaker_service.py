import sqlite3
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

from .audio_service import AudioAnalysisService


MODEL_NAME = "WeSpeaker ECAPA-TDNN"
MODEL_VERSION = "VoxCeleb ECAPA-TDNN (192-dimensional ONNX)"
FEATURE_DIMENSION = 80
EMBEDDING_DIMENSION = 192
EMBEDDING_VERSION = "wespeaker-ecapa-fbank-v1"
SPEAKER_SAMPLE_RATE = 16000
MIN_SPEAKER_VOICED_SECONDS = 2.0


class InsufficientAudioEvidence(ValueError):
    def __init__(self, message: str, quality: Dict[str, object]) -> None:
        super().__init__(message)
        self.quality = quality


class SpeakerService:
    def __init__(self) -> None:
        self.db_path = Path(__file__).resolve().parents[3] / "data"
        self.db_path.mkdir(parents=True, exist_ok=True)
        self.db = self.db_path / "speaker_consent.sqlite3"
        self.model_path = (
            Path(__file__).resolve().parents[3]
            / "models" / "weights" / "speaker-ecapa"
            / "voxceleb_ECAPA512_LM.onnx"
        )
        self.session = None
        self.input_name: Optional[str] = None
        self.embedding_dimension: Optional[int] = None
        self.load_error: Optional[str] = None
        self.audio_service = AudioAnalysisService()
        self.init_db()

    def init_db(self) -> None:
        with sqlite3.connect(self.db) as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS voice_references "
                "(subject_id TEXT PRIMARY KEY, embedding TEXT NOT NULL, "
                "consent_at TEXT NOT NULL)"
            )
            columns = {
                row[1] for row in con.execute(
                    "PRAGMA table_info(voice_references)"
                ).fetchall()
            }
            if "embedding_version" not in columns:
                con.execute(
                    "ALTER TABLE voice_references ADD COLUMN "
                    "embedding_version TEXT NOT NULL DEFAULT 'legacy'"
                )

    def load_model(self) -> bool:
        if self.session is not None:
            return True
        if not self.model_path.exists():
            self.load_error = f"Model path not found: {self.model_path}"
            return False
        try:
            import onnxruntime as ort

            session = ort.InferenceSession(
                str(self.model_path),
                providers=["CPUExecutionProvider"],
            )
            inputs = session.get_inputs()
            outputs = session.get_outputs()
            if (
                len(inputs) != 1
                or not inputs[0].shape
                or inputs[0].shape[-1] != FEATURE_DIMENSION
                or len(outputs) != 1
                or not outputs[0].shape
                or outputs[0].shape[-1] != EMBEDDING_DIMENSION
            ):
                self.load_error = (
                    "ONNX model contract does not match expected "
                    "[batch, frames, 80] input and 192-dimensional output."
                )
                return False
            self.session = session
            self.input_name = inputs[0].name
            self.embedding_dimension = int(outputs[0].shape[-1])
            self.load_error = None
            return True
        except Exception as exc:
            self.load_error = f"{type(exc).__name__}: {exc}"
            return False

    def readiness(self) -> Dict[str, object]:
        if not self.load_model():
            return {
                "status": "MODEL_UNAVAILABLE",
                "model_name": MODEL_NAME,
                "model_version": MODEL_VERSION,
                "embedding_dimension": EMBEDDING_DIMENSION,
                "message": self.load_error or "ECAPA ONNX model is not installed.",
            }
        return {
            "status": "READY",
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "embedding_dimension": self.embedding_dimension,
            "message": "Consent-based similarity model loaded; verification threshold is not calibrated.",
        }

    @staticmethod
    def _fbank_features(samples: np.ndarray, sample_rate: int) -> np.ndarray:
        import kaldi_native_fbank as knf

        options = knf.FbankOptions()
        options.frame_opts.samp_freq = float(sample_rate)
        options.frame_opts.frame_length_ms = 25.0
        options.frame_opts.frame_shift_ms = 10.0
        options.frame_opts.window_type = "hamming"
        options.frame_opts.snip_edges = True
        options.frame_opts.dither = 0.0
        options.mel_opts.num_bins = FEATURE_DIMENSION
        options.use_energy = False

        fbank = knf.OnlineFbank(options)
        kaldi_samples = (samples.astype(np.float32) * 32768.0).tolist()
        fbank.accept_waveform(sample_rate, kaldi_samples)
        fbank.input_finished()
        if fbank.num_frames_ready <= 0:
            raise ValueError("Insufficient evidence: no Kaldi fbank frames were produced")

        features = np.stack(
            [fbank.get_frame(index) for index in range(fbank.num_frames_ready)]
        ).astype(np.float32)
        features -= np.mean(features, axis=0, keepdims=True, dtype=np.float32)
        return features

    def _extract_embedding_and_quality(
        self, audio_bytes: bytes
    ) -> Tuple[np.ndarray, Dict[str, object], float]:
        samples, sample_rate = self.audio_service.decode_audio(audio_bytes)
        if sample_rate != SPEAKER_SAMPLE_RATE:
            raise RuntimeError(
                f"Speaker model requires {SPEAKER_SAMPLE_RATE} Hz audio; "
                f"decoder produced {sample_rate} Hz."
            )
        vad, _ = self.audio_service.voice_activity(samples, sample_rate)
        quality = self.audio_service.quality_assessment(samples, sample_rate, vad)
        if (
            not quality["usable_for_inference"]
            or float(quality["voiced_duration_seconds"])
            < MIN_SPEAKER_VOICED_SECONDS
        ):
            raise InsufficientAudioEvidence(
                "At least two seconds of clear voiced speech are required for speaker comparison.",
                quality,
            )

        features = self._fbank_features(samples, sample_rate)
        if not self.load_model():
            raise RuntimeError(self.load_error or "MODEL_UNAVAILABLE")
        if features.shape[1] != FEATURE_DIMENSION:
            raise RuntimeError("MODEL_INPUT_FEATURE_DIMENSION_MISMATCH")

        started = time.perf_counter()
        outputs = self.session.run(
            None,
            {self.input_name: features[None, :, :]},
        )
        inference_ms = (time.perf_counter() - started) * 1000
        embedding = np.asarray(outputs[0], dtype=np.float32)
        if embedding.size != self.embedding_dimension:
            raise RuntimeError("MODEL_OUTPUT_EMBEDDING_DIMENSION_MISMATCH")
        embedding = embedding.reshape(-1)
        norm = float(np.linalg.norm(embedding))
        if not np.isfinite(norm) or norm <= 0 or not np.all(np.isfinite(embedding)):
            raise ValueError("Insufficient evidence: embedding was not measurable")
        return embedding / norm, quality, inference_ms

    def extract_embedding(self, audio_bytes: bytes) -> np.ndarray:
        embedding, _, _ = self._extract_embedding_and_quality(audio_bytes)
        return embedding

    def enroll(
        self, subject_id: str, consent: bool, audio_bytes: bytes
    ) -> Dict[str, object]:
        if not consent:
            raise ValueError("Consent is required for reference voice enrollment")
        embedding, quality, inference_ms = self._extract_embedding_and_quality(
            audio_bytes
        )
        with sqlite3.connect(self.db) as con:
            con.execute(
                "INSERT OR REPLACE INTO voice_references "
                "(subject_id, embedding, consent_at, embedding_version) "
                "VALUES (?, ?, datetime('now'), ?)",
                (
                    subject_id,
                    ",".join(map(str, embedding.tolist())),
                    EMBEDDING_VERSION,
                ),
            )
        return {
            "subject_id": subject_id,
            "consent": True,
            "status": "ENROLLED",
            "model": MODEL_NAME,
            "embedding_dimension": self.embedding_dimension,
            "audio_quality": quality,
            "inference_latency_ms": inference_ms,
            "raw_recording_retained": False,
            "limitation": (
                "Similarity supports consistency screening only; it is not "
                "unknown-person identification."
            ),
        }

    def verify(self, subject_id: str, audio_bytes: bytes) -> Dict[str, object]:
        with sqlite3.connect(self.db) as con:
            row = con.execute(
                "SELECT embedding, embedding_version FROM voice_references "
                "WHERE subject_id=?",
                (subject_id,),
            ).fetchone()
        if row is None:
            raise ValueError("No consented reference voice is enrolled for this subject")
        if row[1] != EMBEDDING_VERSION:
            return {
                "subject_id": subject_id,
                "similarity_score": None,
                "assessment": "INCONCLUSIVE",
                "assessment_reason": (
                    "The saved reference used an older, incompatible feature "
                    "pipeline. Re-enroll with explicit consent."
                ),
                "reference_status": "REENROLL_REQUIRED",
                "calibration_status": "NOT_CALIBRATED",
                "score_semantics": (
                    "Cosine similarity from normalized speaker embeddings; "
                    "not a probability."
                ),
            }

        try:
            embedding, quality, inference_ms = self._extract_embedding_and_quality(
                audio_bytes
            )
        except InsufficientAudioEvidence as exc:
            return {
                "subject_id": subject_id,
                "similarity_score": None,
                "assessment": "INCONCLUSIVE",
                "assessment_reason": str(exc),
                "audio_quality": exc.quality,
                "calibration_status": "NOT_CALIBRATED",
                "score_semantics": (
                    "Cosine similarity from normalized speaker embeddings; "
                    "not a probability."
                ),
            }

        reference = np.fromstring(row[0], sep=",", dtype=np.float32)
        if (
            reference.shape != (self.embedding_dimension,)
            or not np.all(np.isfinite(reference))
        ):
            raise ValueError("Stored speaker reference is invalid; re-enroll with consent")
        reference_norm = float(np.linalg.norm(reference))
        if not np.isfinite(reference_norm) or reference_norm <= 0:
            raise ValueError("Stored speaker reference is invalid; re-enroll with consent")
        reference /= reference_norm
        similarity = float(np.clip(np.dot(reference, embedding), -1.0, 1.0))
        return {
            "subject_id": subject_id,
            "similarity_score": similarity,
            "assessment": "INCONCLUSIVE",
            "assessment_reason": (
                "The cosine similarity was measured, but no speaker-identity "
                "validation trials are available to calibrate a decision threshold."
            ),
            "calibration_status": "NOT_CALIBRATED",
            "audio_quality": quality,
            "embedding_dimension": self.embedding_dimension,
            "inference_latency_ms": inference_ms,
            "score_semantics": (
                "Cosine similarity from normalized speaker embeddings; "
                "not a probability or calibrated verification score."
            ),
            "limitation": (
                "A speaker change or low similarity is not evidence of synthetic "
                "speech. Similarity is not identity verification and may vary "
                "by audio quality or language."
            ),
        }

    def delete_reference(self, subject_id: str) -> Dict[str, object]:
        with sqlite3.connect(self.db) as con:
            changed = con.execute(
                "DELETE FROM voice_references WHERE subject_id=?", (subject_id,)
            ).rowcount
        return {"subject_id": subject_id, "deleted": changed > 0}
