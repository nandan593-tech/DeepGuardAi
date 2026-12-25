import io
import os
import subprocess
import tempfile
import time
from typing import Dict, Optional

import imageio_ffmpeg
import soundfile as sf
from scipy.signal import resample_poly
import numpy as np


class TranscriptionService:
    def __init__(self) -> None:
        self.model = None
        self.error: Optional[str] = None

    def load_model(self) -> bool:
        if self.model is not None:
            return True
        try:
            from faster_whisper import WhisperModel
            self.model = WhisperModel(
                "tiny",
                device="cpu",
                compute_type="int8",
                download_root="models/weights/stt",
            )
            return True
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            return False

    def readiness(self) -> Dict[str, str]:
        if not self.load_model():
            return {
                "status": "MODEL_UNAVAILABLE",
                "model_name": "faster-whisper-tiny",
                "model_version": "tiny-multilingual",
                "message": self.error or "Local STT model unavailable.",
            }
        return {
            "status": "READY",
            "model_name": "faster-whisper-tiny",
            "model_version": "tiny-multilingual",
            "message": "Local multilingual transcription model loaded.",
        }

    def transcribe(self, data: bytes) -> Dict[str, object]:
        if not self.load_model():
            raise RuntimeError("MODEL_UNAVAILABLE")
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "input.audio")
            target = os.path.join(tmp, "input.wav")
            with open(source, "wb") as handle:
                handle.write(data)
            completed = subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-v", "error", "-y",
                    "-i", source,
                    "-ac", "1", "-ar", "16000",
                    "-acodec", "pcm_s16le",
                    target,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
            if completed.returncode != 0:
                raise ValueError("INVALID_AUDIO")
            started = time.perf_counter()
            pcm, pcm_sr = sf.read(target, dtype="float32")
            if pcm.ndim > 1:
                pcm = pcm.mean(axis=1)
            segments, info = self.model.transcribe(
                pcm,
                language=None,
                beam_size=1,
                vad_filter=True,
            )
            transcript = []
            for segment in segments:
                text = segment.text.strip()
                if text:
                    transcript.append({
                        "start_seconds": round(segment.start, 3),
                        "end_seconds": round(segment.end, 3),
                        "text": text,
                        "confidence": (
                            float(np.exp(segment.avg_logprob))
                            if hasattr(segment, "avg_logprob")
                            else None
                        ),
                    })
            latency = (time.perf_counter() - started) * 1000
        return {
            "status": "TRANSCRIBED" if transcript else "INCONCLUSIVE",
            "model_name": "faster-whisper-tiny",
            "model_version": "tiny-multilingual",
            "detected_language": getattr(info, "language", None),
            "language_probability": getattr(info, "language_probability", None),
            "segments": transcript,
            "full_text": " ".join(segment["text"] for segment in transcript),
            "transcription_latency_ms": latency,
            "model_limitations": [
                "Fast multilingual smoke model; not formally evaluated.",
                "Confidence is derived from model log probability where available.",
                "Sensitive transcript retention is optional and redaction should be verified.",
            ],
        }
