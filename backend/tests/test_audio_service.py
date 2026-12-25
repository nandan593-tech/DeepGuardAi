import numpy as np

from app.services.audio_service import AudioAnalysisService, LiveAnalysisSmoother


def _speech_bursts(sample_rate=16000, duration=2.0, amplitude=0.002):
    samples = np.arange(int(sample_rate * duration), dtype=np.float32) / sample_rate
    active = (samples % 1.0) < 0.65
    return amplitude * np.sin(2 * np.pi * 220 * samples) * active


def test_vad_detects_quiet_speech_but_rejects_stationary_noise():
    speech = _speech_bursts()
    speech_vad, speech_ratio = AudioAnalysisService.voice_activity(speech, 16000)
    noise = np.random.default_rng(42).normal(0, 0.02, 16000 * 2).astype(np.float32)
    noise_vad, noise_ratio = AudioAnalysisService.voice_activity(noise, 16000)

    assert speech_vad.any()
    assert speech_ratio > 0.05
    assert not noise_vad.any()
    assert noise_ratio == 0


def test_quality_gate_rejects_clipping_and_preserves_loud_unclipped_speech():
    loud_speech = _speech_bursts(amplitude=0.8)
    vad, _ = AudioAnalysisService.voice_activity(loud_speech, 16000)
    loud_quality = AudioAnalysisService.quality_assessment(loud_speech, 16000, vad)
    clipped_speech = np.clip(_speech_bursts(amplitude=1.5), -1.0, 1.0)
    clipped_vad, _ = AudioAnalysisService.voice_activity(clipped_speech, 16000)
    clipped_quality = AudioAnalysisService.quality_assessment(
        clipped_speech, 16000, clipped_vad
    )

    assert loud_quality["usable_for_inference"] is True
    assert loud_quality["clipping_detected"] is False
    assert clipped_quality["clipping_detected"] is True
    assert clipped_quality["usable_for_inference"] is False


def test_silence_and_stationary_noise_skip_model_inference(monkeypatch):
    service = AudioAnalysisService()
    sr = 16000
    noise = np.random.default_rng(7).normal(0, 0.02, sr * 2).astype(np.float32)

    def fail_model_load():
        raise AssertionError("model inference must not run for stationary noise")

    monkeypatch.setattr(service, "decode_audio", lambda _data: (noise, sr))
    monkeypatch.setattr(service, "load_model", fail_model_load)
    monkeypatch.setattr(
        AudioAnalysisService,
        "spectrogram_png",
        staticmethod(lambda _audio, _sr: ""),
    )

    result = service.analyze(b"valid-enough-input")

    assert result["assessment"] == "INCONCLUSIVE"
    assert result["actual_model_score"] is None
    assert result["audio_quality"]["usable_for_inference"] is False
    assert result["evidence_summary"]["window_count"] == 0


def test_live_smoother_requires_three_consecutive_usable_results():
    smoother = LiveAnalysisSmoother()

    def result(score):
        return {
            "actual_model_score": score,
            "assessment": "SUSPICIOUS_SYNTHETIC",
            "audio_quality": {"usable_for_inference": True},
            "evidence_summary": {},
        }

    assert smoother.update(result(0.9))["assessment"] == "INCONCLUSIVE"
    assert smoother.update(result(0.85))["assessment"] == "INCONCLUSIVE"
    third = smoother.update(result(0.8))
    assert third["assessment"] == "SUSPICIOUS_SYNTHETIC"
    assert third["smoothed_model_score"] == 0.85
    assert third["evidence_summary"]["live_smoothing_window_count"] == 3

    reset = smoother.update({
        "actual_model_score": None,
        "audio_quality": {"usable_for_inference": False},
        "evidence_summary": {},
    })
    assert reset["assessment"] == "INCONCLUSIVE"
    assert reset["smoothed_model_score"] is None
