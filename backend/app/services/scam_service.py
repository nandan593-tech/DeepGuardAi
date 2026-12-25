import re
from typing import Dict, List


class ScamIntelligenceService:
    def analyze(self, text: str) -> Dict[str, object]:
        patterns = {
            "digital_arrest": [
                r"\bdigital arrest\b", r"\bcbi\b", r"\bed\b", r"\bpolice\b",
                r"\barrest warrant\b", r"\blegal case\b",
            ],
            "coercion": [
                r"\bthreat\b", r"\bthreatening\b", r"\barrest\b", r"\bjurisdiction\b",
                r"\bdanger\b", r"\bsealed\b",
            ],
            "payment_transfer": [
                r"\bsend money\b", r"\btransfer\b", r"\bpayment\b", r"\bdeposit\b",
                r"\bpaisa\b", r"\brupees\b", r"\bupi\b",
            ],
            "urgency": [
                r"\bimmediately\b", r"\bnow\b", r"\burgent\b", r"\btoday\b",
                r"\btvarit\b", r"\bजल्दी\b", r"\bतुरंत\b", r"\bఇప్పుడే\b",
            ],
            "credentials": [
                r"\botp\b", r"\bpassword\b", r"\bpin\b", r"\bsecret code\b",
                r"\bcvv\b",
            ],
            "authority_impersonation": [
                r"\bofficer\b", r"\bexecutive\b", r"\bceo\b", r"\bcfo\b",
                r"\bmanager\b", r"\bgovernment\b", r"\bbank\b",
            ],
        }
        lowered = text.lower()
        indicators: Dict[str, List[str]] = {}
        for category, expressions in patterns.items():
            matches = []
            for expression in expressions:
                if re.search(expression, lowered, flags=re.IGNORECASE):
                    matches.append(expression)
            if matches:
                indicators[category] = matches
        score = min(100, sum({
            "digital_arrest": 30,
            "coercion": 20,
            "payment_transfer": 20,
            "urgency": 15,
            "credentials": 25,
            "authority_impersonation": 15,
        }[key] for key in indicators))
        return {
            "risk_score": score,
            "risk_category": "CRITICAL" if score >= 81 else
                              "HIGH" if score >= 61 else
                              "SUSPICIOUS" if score >= 31 else "LOW",
            "indicator_categories": list(indicators.keys()),
            "matched_indicators": indicators,
            "method": "Keyword and regex heuristic",
            "separation_notice":
                "Transcript indicators are separate from any deepfake/media prediction.",
            "supported_languages": ["English", "Hindi", "Telugu"],
            "model_limitations": [
                "No semantic multilingual model is used.",
                "Keywords can cause false positives and misses.",
            ],
        }
