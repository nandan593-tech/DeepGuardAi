import math
from typing import Dict, Optional


def risk_category(score: Optional[float]) -> str:
    if score is None:
        return "INCONCLUSIVE"
    if score <= 30:
        return "LOW RISK"
    if score <= 60:
        return "SUSPICIOUS"
    if score <= 80:
        return "HIGH RISK"
    return "CRITICAL RISK"


class MultimodalFusionService:
    @staticmethod
    def _valid_number(value, minimum: float, maximum: float) -> Optional[float]:
        if isinstance(value, bool):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number) or not minimum <= number <= maximum:
            return None
        return number

    def fuse(
        self,
        audio: Optional[Dict] = None,
        video: Optional[Dict] = None,
        speaker: Optional[Dict] = None,
        lipsync: Optional[Dict] = None,
        scam: Optional[Dict] = None,
    ) -> Dict[str, object]:
        contributions = {}
        non_risk_evidence = {}
        weighted_sum = 0.0
        weight_sum = 0.0

        if audio:
            assessment = audio.get("assessment")
            score = (
                self._valid_number(audio.get("actual_model_score"), 0.0, 1.0)
                if assessment == "GENUINE"
                or assessment == "SUSPICIOUS_SYNTHETIC"
                else None
            )
            quality = self._valid_number(
                (audio.get("audio_quality") or {}).get("score"), 0.0, 1.0
            )
            if score is not None and quality is not None:
                weight = 0.35 * quality
                contributions["audio"] = {
                    "risk_0_100": score * 100,
                    "weight": weight,
                    "assessment": assessment,
                }
                weighted_sum += score * 100 * weight
                weight_sum += weight
        if video:
            score = self._valid_number(video.get("actual_model_score"), 0.0, 1.0)
            quality = self._valid_number(
                (video.get("video_quality") or {}).get("score"), 0.0, 1.0
            )
            if score is not None and quality is not None:
                weight = 0.35 * quality
                contributions["video"] = {"risk_0_100": score * 100, "weight": weight}
                weighted_sum += score * 100 * weight
                weight_sum += weight
        if speaker:
            similarity = self._valid_number(speaker.get("similarity_score"), -1.0, 1.0)
            if similarity is not None:
                non_risk_evidence["speaker_similarity"] = {
                    "similarity_score": similarity,
                    "assessment": speaker.get("assessment", "INCONCLUSIVE"),
                    "calibration_status": speaker.get(
                        "calibration_status", "NOT_CALIBRATED"
                    ),
                    "included_in_deepfake_risk": False,
                }
        if lipsync:
            consistency = self._valid_number(
                lipsync.get("consistency_score"), 0.0, 1.0
            )
            if consistency is not None:
                mismatch = 1.0 - consistency
                weight = 0.15
                contributions["lipsync"] = {
                    "risk_0_100": mismatch * 100,
                    "weight": weight,
                }
                weighted_sum += mismatch * 100 * weight
                weight_sum += weight
        if scam:
            score = self._valid_number(scam.get("risk_score"), 0.0, 100.0)
            if score is not None:
                weight = 0.10
                contributions["scam_intelligence"] = {
                    "risk_0_100": score,
                    "weight": weight,
                }
                weighted_sum += score * weight
                weight_sum += weight

        overall = weighted_sum / weight_sum if weight_sum else None
        uncertainty = 1.0 - (weight_sum / 0.95)
        return {
            "overall_risk_score": round(overall, 2) if overall is not None else None,
            "risk_category": risk_category(overall),
            "uncertainty": round(max(0.0, uncertainty), 3),
            "contributions": contributions,
            "non_risk_evidence": non_risk_evidence,
            "present_modalities": list(contributions.keys()),
            "warning":
                "These are heuristic, quality-aware fusion scores, not calibrated probabilities. Audio scores are excluded unless the audio assessment is decisive; speaker similarity is not deepfake evidence.",
            "inconclusive": weight_sum == 0.0,
        }
