from typing import List, Optional
from pydantic import BaseModel, Field


class AudioQuality(BaseModel):
    score: Optional[float] = None
    score_semantics: str
    snr_db_estimate: Optional[float] = None
    peak_level_dbfs: float
    speech_level_dbfs: Optional[float] = None
    noise_floor_dbfs: Optional[float] = None
    clipped_fraction: float = 0.0
    clipping_detected: bool
    voice_activity_ratio: float
    voiced_duration_seconds: float
    usable_for_inference: bool


class EvidenceSummary(BaseModel):
    voice_activity_ratio: float
    window_count: int
    suspicious_window_fraction: float
    genuine_window_fraction: float
    suspicious_segments: List[dict] = Field(default_factory=list)
    window_scores: List[dict] = Field(default_factory=list)
    uncertainty: float = 0.5
    uncertainty_semantics: Optional[str] = None
    voiced_duration_seconds: float = 0.0
    usable_for_inference: bool = False
    live_smoothing_window_count: Optional[int] = None
    live_smoothing_window_required: Optional[int] = None
    smoothed_model_score: Optional[float] = None


class AnalysisResult(BaseModel):
    analysis_id: str
    model_name: str
    model_version: str
    assessment: str
    actual_model_score: Optional[float] = None
    human_voice_score: Optional[float] = None
    model_confidence: Optional[float] = None
    smoothed_model_score: Optional[float] = None
    score_semantics: str
    assessment_reason: Optional[str] = None
    audio_quality: AudioQuality
    inference_latency_ms: float
    analysis_duration_ms: float
    evidence_summary: EvidenceSummary
    spectrogram: Optional[str] = None
    model_limitations: List[str]
    recommended_verification_action: str


class HealthResult(BaseModel):
    status: str
    local_only: bool
    model_available: bool


class ModelReadinessResult(BaseModel):
    status: str
    model_name: str
    model_version: str
    model_path: str
    message: str


class ErrorResult(BaseModel):
    error: dict = Field(default_factory=dict)
