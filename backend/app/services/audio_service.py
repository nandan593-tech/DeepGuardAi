import base64
from collections import deque
import io
import time
import uuid
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from ..core.config import settings


MODEL_NAME = "Hemgg/Deepfake-audio-detection"
MODEL_VERSION = "wav2vec2-base-finetune-0.9545-card-accuracy"
SYNTHETIC_SCORE_THRESHOLD = 0.65
GENUINE_SCORE_THRESHOLD = 0.35
MIN_CLASSIFICATION_WINDOWS = 2
MIN_VOICED_SECONDS = 0.5
MIN_SNR_DB = 6.0
MAX_CLIPPED_FRACTION = 0.01
LIVE_SMOOTHING_WINDOWS = 3


@dataclass
class LoadedModel:
    feature_extractor: object
    model: object


class LiveAnalysisSmoother:
    def __init__(self) -> None:
        self._scores: deque[float] = deque(maxlen=LIVE_SMOOTHING_WINDOWS)

    def reset(self) -> None:
        self._scores.clear()

    def update(self, result: Dict[str, object]) -> Dict[str, object]:
        score = result.get("actual_model_score")
        quality = result.get("audio_quality")
        usable = (
            isinstance(score, (int, float))
            and not isinstance(score, bool)
            and np.isfinite(score)
            and 0 <= score <= 1
            and isinstance(quality, dict)
            and quality.get("usable_for_inference") is True
        )
        if usable:
            self._scores.append(float(score))
        else:
            self.reset()

        smoothed_score = (
            float(np.median(self._scores))
            if len(self._scores) == LIVE_SMOOTHING_WINDOWS
            else None
        )
        if smoothed_score is None:
            assessment = "INCONCLUSIVE"
            reason = (
                f"Waiting for {LIVE_SMOOTHING_WINDOWS} consecutive usable audio "
                "windows before making a live assessment."
            )
        elif smoothed_score >= SYNTHETIC_SCORE_THRESHOLD:
            assessment = "SUSPICIOUS_SYNTHETIC"
            reason = "The median synthetic-voice model score remained above the provisional threshold across consecutive windows."
        elif smoothed_score <= GENUINE_SCORE_THRESHOLD:
            assessment = "GENUINE"
            reason = "The median synthetic-voice model score remained below the provisional threshold across consecutive windows."
        else:
            assessment = "INCONCLUSIVE"
            reason = "The smoothed synthetic-voice model score is between the provisional decision thresholds."

        result["smoothed_model_score"] = smoothed_score
        result["assessment"] = assessment
        result["assessment_reason"] = reason
        evidence = result.get("evidence_summary")
        if isinstance(evidence, dict):
            evidence["live_smoothing_window_count"] = len(self._scores)
            evidence["live_smoothing_window_required"] = LIVE_SMOOTHING_WINDOWS
            evidence["smoothed_model_score"] = smoothed_score
        return result


class AudioAnalysisService:
    def __init__(self) -> None:
        self.model: Optional[LoadedModel] = None
        self.load_error: Optional[str] = None
        self._load_attempted = False

    def load_model(self) -> bool:
        if self._load_attempted:
            return self.model is not None
        self._load_attempted = True
        path = settings.model_path
        if not path.exists():
            self.load_error = f"Model path not found: {path}"
            return False
        try:
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
            feature_extractor = AutoFeatureExtractor.from_pretrained(
                str(path), local_files_only=True
            )
            model = AutoModelForAudioClassification.from_pretrained(
                str(path), local_files_only=True
            )
            model.eval()
            self.model = LoadedModel(feature_extractor, model)
            return True
        except Exception as exc:
            self.load_error = f"{type(exc).__name__}: {exc}"
            return False

    def readiness(self) -> Dict[str, str]:
        available = self.load_model()
        if not available:
            return {
                "status": "MODEL_UNAVAILABLE",
                "model_name": MODEL_NAME,
                "model_version": MODEL_VERSION,
                "model_path": str(settings.model_path),
                "message": self.load_error or "Pretrained model is not installed.",
            }
        return {
            "status": "READY",
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "model_path": str(settings.model_path),
            "message": "Local pretrained checkpoint loaded.",
        }

    def decode_audio(self, data: bytes) -> Tuple[np.ndarray, int]:
        if not data or len(data) < 12:
            raise ValueError("EMPTY_OR_TRUNCATED_AUDIO")
        try:
            with sf.SoundFile(io.BytesIO(data)) as audio:
                if audio.channels < 1:
                    raise ValueError("AUDIO_HAS_NO_CHANNELS")
                samples = audio.read(dtype="float32", always_2d=True)
                sr = int(audio.samplerate)
                format_name = str(audio.format)
        except (sf.LibsndfileError, RuntimeError):
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as tmp:
                    source = os.path.join(tmp, "input.audio")
                    target = os.path.join(tmp, "output.wav")
                    with open(source, "wb") as handle:
                        handle.write(data)
                    completed = subprocess.run(
                        [
                            ffmpeg,
                            "-v", "error",
                            "-y",
                            "-i", source,
                            "-ac", "1",
                            "-ar", str(settings.sample_rate),
                            "-acodec", "pcm_s16le",
                            target,
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        timeout=30,
                        check=False,
                    )
                    if completed.returncode != 0 or not os.path.exists(target):
                        raise ValueError("UNSUPPORTED_OR_CORRUPT_AUDIO")
                    with sf.SoundFile(target) as audio:
                        if audio.channels != 1:
                            raise ValueError("AUDIO_HAS_NO_CHANNELS")
                        samples = audio.read(dtype="float32", always_2d=True)
                        sr = int(audio.samplerate)
                format_name = "WAV/FFMPEG"
            except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
                if isinstance(exc, ValueError) and str(exc) == "UNSUPPORTED_OR_CORRUPT_AUDIO":
                    raise
                raise ValueError("UNSUPPORTED_OR_CORRUPT_AUDIO") from exc
        mono = samples.mean(axis=1).astype(np.float32)
        duration = len(mono) / sr
        if duration > settings.max_duration_seconds:
            raise ValueError(
                f"Audio duration exceeds {settings.max_duration_seconds} seconds"
            )
        if sr != settings.sample_rate:
            gcd = np.gcd(sr, settings.sample_rate)
            mono = resample_poly(mono, settings.sample_rate // gcd, sr // gcd)
        mono = mono.astype(np.float32)
        return mono, settings.sample_rate

    @staticmethod
    def _frame_rms(audio: np.ndarray, sr: int) -> Tuple[np.ndarray, int]:
        frame = max(1, int(sr * 0.025))
        hop = max(1, int(sr * 0.010))
        if len(audio) < frame:
            return np.zeros(0, dtype=np.float32), hop
        rms = np.array([
            np.sqrt(np.mean(np.square(audio[i:i + frame])))
            for i in range(0, len(audio) - frame + 1, hop)
        ], dtype=np.float32)
        return rms, hop

    @classmethod
    def quality_assessment(
        cls,
        audio: np.ndarray,
        sr: int,
        vad: Optional[np.ndarray] = None,
    ) -> Dict[str, object]:
        peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
        peak_db = 20 * np.log10(max(peak, 1e-8))
        clipped_fraction = float(np.mean(np.abs(audio) >= 0.999)) if len(audio) else 0.0
        frame_rms, hop = cls._frame_rms(audio, sr)
        if vad is None or len(vad) != len(frame_rms):
            vad, _ = cls.voice_activity(audio, sr)
        voiced_duration = float(np.count_nonzero(vad) * hop / sr) if len(vad) else 0.0
        speech_rms = float(np.median(frame_rms[vad])) if len(vad) and np.any(vad) else 0.0
        noise_rms = (
            float(np.median(frame_rms[~vad]))
            if len(vad) and np.any(~vad)
            else 0.0
        )
        speech_db = 20 * np.log10(max(speech_rms, 1e-8)) if speech_rms else None
        noise_db = (
            20 * np.log10(noise_rms)
            if noise_rms >= 1e-5
            else None
        )
        snr_db = (
            float(speech_db - noise_db)
            if speech_db is not None and noise_db is not None
            else None
        )
        usable = (
            voiced_duration >= MIN_VOICED_SECONDS
            and clipped_fraction <= MAX_CLIPPED_FRACTION
            and (snr_db is None or snr_db >= MIN_SNR_DB)
        )
        level_component = (
            float(np.clip((speech_db + 60.0) / 40.0, 0.0, 1.0))
            if speech_db is not None
            else 0.0
        )
        snr_component = (
            float(np.clip(snr_db / 24.0, 0.0, 1.0))
            if snr_db is not None
            else level_component
        )
        clipping_component = float(np.clip(
            1.0 - clipped_fraction / MAX_CLIPPED_FRACTION, 0.0, 1.0
        ))
        quality_score = min(level_component, snr_component, clipping_component)
        return {
            "score": quality_score,
            "score_semantics": "Heuristic acoustic-quality index; not a probability or deepfake score.",
            "snr_db_estimate": snr_db,
            "peak_level_dbfs": peak_db,
            "speech_level_dbfs": speech_db,
            "noise_floor_dbfs": noise_db,
            "clipped_fraction": clipped_fraction,
            "clipping_detected": clipped_fraction > 0,
            "voice_activity_ratio": float(np.mean(vad)) if len(vad) else 0.0,
            "voiced_duration_seconds": voiced_duration,
            "usable_for_inference": usable,
        }

    @staticmethod
    def voice_activity(audio: np.ndarray, sr: int) -> Tuple[np.ndarray, float]:
        rms, _ = AudioAnalysisService._frame_rms(audio, sr)
        if not len(rms):
            return np.zeros(0, dtype=bool), 0.0
        noise_floor = float(np.percentile(rms, 20))
        upper_energy = float(np.percentile(rms, 90))
        if upper_energy < 1e-5:
            return np.zeros(len(rms), dtype=bool), 0.0
        threshold = max(1e-5, noise_floor * 2.5, upper_energy * 0.08)
        if threshold >= upper_energy:
            return np.zeros(len(rms), dtype=bool), 0.0
        vad = rms > threshold
        return vad, float(vad.mean())

    @staticmethod
    def spectrogram_png(audio: np.ndarray, sr: int) -> str:
        import cv2
        n_fft = min(1024, max(32, len(audio)))
        if len(audio) < 32:
            return ""
        from scipy.signal import spectrogram
        freqs, times, spec = spectrogram(audio, fs=sr, nperseg=n_fft,
                                         noverlap=n_fft // 2)
        db = 10 * np.log10(spec + 1e-10)
        db = np.clip((db + 100) / 100, 0, 1)
        image = (db * 255).astype(np.uint8)
        image = cv2.applyColorMap(image, cv2.COLORMAP_VIRIDIS)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            return ""
        return "data:image/png;base64," + base64.b64encode(encoded.tobytes()).decode()

    def analyze(self, data: bytes) -> Dict[str, object]:
        started = time.perf_counter()
        try:
            audio, sr = self.decode_audio(data)
        except (sf.LibsndfileError, RuntimeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc

        vad, vad_ratio = self.voice_activity(audio, sr)
        quality = self.quality_assessment(audio, sr, vad)
        spectrogram = self.spectrogram_png(audio, sr)
        if not quality["usable_for_inference"]:
            return self._result(
                assessment="INCONCLUSIVE",
                score=None,
                model_confidence=None,
                human_score=None,
                quality=quality,
                vad_ratio=vad_ratio,
                window_count=0,
                suspicious_fraction=0.0,
                genuine_fraction=0.0,
                spectrogram=spectrogram,
                inference_ms=0.0,
                analysis_ms=(time.perf_counter() - started) * 1000,
                evidence="Insufficient usable voiced-speech evidence; model inference was not performed.",
                assessment_reason=(
                    "Audio was rejected by the voiced-duration, clipping, or measured-SNR quality gate."
                ),
                action="Record clear, unclipped voiced speech with a usable signal-to-noise ratio and analyze again.",
                suspicious_segments=[],
                window_scores=[],
                uncertainty=1.0,
            )

        if not self.load_model():
            raise RuntimeError("MODEL_UNAVAILABLE")

        window_samples = int(3.0 * sr)
        hop_samples = int(1.5 * sr)
        if len(audio) < window_samples:
            window_offsets = [0]
        else:
            window_offsets = list(range(0, len(audio) - window_samples + 1, hop_samples))
            final_offset = len(audio) - window_samples
            if window_offsets[-1] != final_offset:
                window_offsets.append(final_offset)
        windows = [audio[i:i + window_samples] for i in window_offsets]

        import torch
        scores: List[float] = []
        model_confidences: List[float] = []
        valid_windows: List[Tuple[int, np.ndarray]] = []
        for offset, window in zip(window_offsets, windows):
            _, window_vad_ratio = self.voice_activity(window, sr)
            if window_vad_ratio * (len(window) / sr) >= MIN_VOICED_SECONDS:
                valid_windows.append((offset, window))

        if not valid_windows:
            return self._result(
                assessment="INCONCLUSIVE",
                score=None,
                model_confidence=None,
                human_score=None,
                quality=quality,
                vad_ratio=vad_ratio,
                window_count=0,
                suspicious_fraction=0.0,
                genuine_fraction=0.0,
                spectrogram=spectrogram,
                inference_ms=0.0,
                analysis_ms=(time.perf_counter() - started) * 1000,
                evidence="No inference window contained sufficient voiced speech.",
                assessment_reason="Audio windows did not contain enough voiced speech for inference.",
                action="Record a longer segment of clear, voiced speech and analyze again.",
                suspicious_segments=[],
                window_scores=[],
                uncertainty=1.0,
            )

        id2label = {
            int(index): str(label).strip().lower()
            for index, label in self.model.model.config.id2label.items()
        }
        ai_indices = [
            index for index, label in id2label.items()
            if label.startswith(("ai", "fake", "synthetic"))
        ]
        human_indices = [
            index for index, label in id2label.items()
            if label.startswith(("human", "real", "genuine"))
        ]
        if len(ai_indices) != 1 or len(human_indices) != 1 or ai_indices[0] == human_indices[0]:
            raise RuntimeError("MODEL_LABEL_UNSUPPORTED")
        ai_index, human_index = ai_indices[0], human_indices[0]
        window_scores: List[Dict[str, object]] = []
        inference_started = time.perf_counter()
        with torch.inference_mode():
            for offset, window in valid_windows:
                inputs = self.model.feature_extractor(
                    window,
                    sampling_rate=sr,
                    return_tensors="pt",
                    padding=True,
                )
                logits = self.model.model(**inputs).logits
                probs = torch.softmax(logits, dim=-1).squeeze(0)
                if max(ai_index, human_index) >= len(probs):
                    raise RuntimeError("MODEL_LABEL_UNSUPPORTED")
                score = float(probs[ai_index].item())
                human_score = float(probs[human_index].item())
                if not np.isfinite(score) or not 0 <= score <= 1:
                    raise RuntimeError("MODEL_OUTPUT_INVALID")
                scores.append(score)
                model_confidences.append(max(score, human_score))
                _, activity_ratio = self.voice_activity(window, sr)
                window_scores.append({
                    "start_seconds": round(offset / sr, 3),
                    "end_seconds": round((offset + len(window)) / sr, 3),
                    "synthetic_voice_score": score,
                    "human_voice_score": human_score,
                    "model_confidence": max(score, human_score),
                    "voice_activity_ratio": activity_ratio,
                })
        inference_ms = (time.perf_counter() - inference_started) * 1000
        median_score = float(np.median(scores))
        model_confidence = float(np.median(model_confidences))
        human_score = 1.0 - median_score
        suspicious_fraction = float(np.mean([
            score >= SYNTHETIC_SCORE_THRESHOLD for score in scores
        ]))
        genuine_fraction = float(np.mean([
            score <= GENUINE_SCORE_THRESHOLD for score in scores
        ]))
        if (
            len(scores) >= MIN_CLASSIFICATION_WINDOWS
            and median_score >= SYNTHETIC_SCORE_THRESHOLD
            and suspicious_fraction >= 2.0 / 3.0
        ):
            assessment = "SUSPICIOUS_SYNTHETIC"
            assessment_reason = (
                "The median AIVoice-class score exceeded the provisional threshold "
                "in at least two thirds of usable windows."
            )
        elif (
            len(scores) >= MIN_CLASSIFICATION_WINDOWS
            and median_score <= GENUINE_SCORE_THRESHOLD
            and genuine_fraction >= 2.0 / 3.0
        ):
            assessment = "GENUINE"
            assessment_reason = (
                "The median AIVoice-class score remained below the provisional "
                "threshold in at least two thirds of usable windows."
            )
        else:
            assessment = "INCONCLUSIVE"
            assessment_reason = (
                f"At least {MIN_CLASSIFICATION_WINDOWS} usable windows with "
                "consistent scores are required for an assessment."
            )
        evidence = (
            f"Median uncalibrated AIVoice-class score: {median_score:.4f}; "
            f"{len(scores)} voiced window(s) evaluated."
        )
        segments = [
            {
                "start_seconds": round(offset / sr, 3),
                "end_seconds": round(min((offset + len(window)) / sr, len(audio) / sr), 3),
                "uncalibrated_score": round(float(item["synthetic_voice_score"]), 4),
            }
            for (offset, window), item in zip(valid_windows, window_scores)
            if assessment == "SUSPICIOUS_SYNTHETIC"
            and float(item["synthetic_voice_score"]) >= SYNTHETIC_SCORE_THRESHOLD
        ]
        uncertainty = float(
            np.clip(1.0 - abs(median_score - 0.5) * 2.0, 0.0, 1.0)
        )
        action = {
            "SUSPICIOUS_SYNTHETIC":
                "Do not rely on this result alone. Verify identity through a previously trusted channel.",
            "GENUINE":
                "No synthetic-speech indicators exceeded the configured threshold; continue normal verification.",
            "INCONCLUSIVE":
                "Evidence is insufficient or mixed. Verify identity through a trusted out-of-band channel.",
        }[assessment]
        return self._result(
            assessment=assessment,
            score=median_score,
            model_confidence=model_confidence,
            human_score=human_score,
            quality=quality,
            vad_ratio=vad_ratio,
            window_count=len(scores),
            suspicious_fraction=suspicious_fraction,
            genuine_fraction=genuine_fraction,
            spectrogram=spectrogram,
            inference_ms=inference_ms,
            analysis_ms=(time.perf_counter() - started) * 1000,
            evidence=evidence,
            action=action,
            suspicious_segments=segments,
            window_scores=window_scores,
            uncertainty=uncertainty,
            assessment_reason=assessment_reason,
        )

    def _result(self, **kwargs) -> Dict[str, object]:
        return {
            "analysis_id": str(uuid.uuid4()),
            "model_name": "MODEL_UNAVAILABLE" if kwargs["assessment"] == "MODEL_UNAVAILABLE" else MODEL_NAME,
            "model_version": MODEL_VERSION,
            "assessment": kwargs["assessment"],
            "actual_model_score": kwargs["score"],
            "human_voice_score": kwargs.get("human_score"),
            "model_confidence": kwargs.get("model_confidence"),
            "smoothed_model_score": None,
            "score_semantics": (
                "Uncalibrated softmax class score for AIVoice; not a calibrated "
                "probability or general risk score."
            ),
            "assessment_reason": kwargs.get("assessment_reason", kwargs.get("evidence")),
            "audio_quality": kwargs["quality"],
            "inference_latency_ms": kwargs["inference_ms"],
            "analysis_duration_ms": kwargs["analysis_ms"],
            "evidence_summary": {
                "voice_activity_ratio": kwargs["vad_ratio"],
                "window_count": kwargs["window_count"],
                "suspicious_window_fraction": kwargs["suspicious_fraction"],
                "genuine_window_fraction": kwargs["genuine_fraction"],
                "suspicious_segments": kwargs.get("suspicious_segments", []),
                "window_scores": kwargs.get("window_scores", []),
                "uncertainty": kwargs.get("uncertainty", 0.5),
                "uncertainty_semantics": "Score-margin proxy; not calibrated model confidence.",
                "voiced_duration_seconds": kwargs["quality"]["voiced_duration_seconds"],
                "usable_for_inference": kwargs["quality"]["usable_for_inference"],
            },
            "spectrogram": kwargs["spectrogram"],
            "model_limitations": [
                "Scores are not calibrated as verified probabilities.",
                "Third-party fine-tune; cross-generator and compression robustness are not yet established.",
                "Decision thresholds are provisional; no separate validation dataset is available.",
                "The model card describes English training data; Hindi and Telugu performance is unvalidated.",
                "Poor quality does not independently prove synthetic speech.",
                "No speaker identity or video evidence is used in this audio-only MVP.",
            ],
            "recommended_verification_action": kwargs["action"],
        }
