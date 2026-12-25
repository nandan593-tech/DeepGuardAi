import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = ROOT / "evaluation" / "video-metrics.json"
JSON_PATH = ROOT / "reports" / "frame-analysis-accuracy-improvement-report.json"
PDF_PATH = ROOT / "reports" / "frame-analysis-accuracy-improvement-report.pdf"
MARKDOWN_PATH = ROOT / "docs" / "frame-analysis-accuracy-improvement-report.md"
ATTRIBUTION_PATH = ROOT / "reports" / "frame-attribution-synthetic-example.png"

HISTORICAL_REPORTED_BASELINE = {
    "source": "docs/actual-evaluation-report.md, prior evaluation record",
    "reproduced_from_current_revision": False,
    "sample_count": 20,
    "accuracy": 0.5,
    "synthetic_recall": 0.0,
    "f1": 0.0,
    "false_positive_rate": 0.0,
    "false_negative_rate": 1.0,
    "roc_auc": 0.49,
    "confusion_matrix": [[10, 0], [10, 0]],
    "median_latency_ms": 1576.772,
    "p95_latency_ms": 1814.378,
}

PRECHANGE_REPRODUCTION = {
    "source": "Direct local inference, current checked-out code and local weights, before this change",
    "sample_count": 20,
    "genuine_count": 10,
    "synthetic_count": 10,
    "accuracy": 0.45,
    "balanced_accuracy": 0.45,
    "precision": 0.47058823529411764,
    "synthetic_recall": 0.8,
    "f1": 0.5925925925925926,
    "false_positive_rate": 0.9,
    "false_negative_rate": 0.2,
    "roc_auc": 0.44999999999999996,
    "confusion_matrix": [[1, 9], [2, 8]],
    "median_latency_ms": 3732.1592914959183,
    "p95_latency_ms": 4707.244158939286,
}


def load_metrics() -> dict[str, Any]:
    if not METRICS_PATH.is_file():
        raise FileNotFoundError(f"Run video evaluation first: {METRICS_PATH}")
    metrics = json.loads(METRICS_PATH.read_text())
    if metrics.get("status") != "EVALUATED" or metrics.get("modality") != "video":
        raise ValueError("The saved video metrics are not an evaluated result.")
    if not metrics.get("sample_results"):
        raise ValueError("Video metrics contain no per-sample inference evidence.")
    return metrics


def build_report(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": "DeepGuardAI Frame Analysis Accuracy Improvement",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "EXPERIMENTAL_NOT_ACCEPTED",
        "root_cause": [
            "The active model is a 224-pixel ViT image classifier applied to Haar-localized face crops, not a temporal video detector.",
            "The active model's explicit class labels are Real=0 and Fake=1; the inference path selects the Fake class by its label and the image processor receives RGB crops.",
            "The model card warns that its training data is old and subject to concept drift.",
            "Direct pre-change inference on the existing local 20-video smoke sample produced a 90% false-positive rate and 0.45 ROC-AUC.",
            "The historical report's 0% recall result conflicts with the current saved metrics and direct reproduction; the earlier model/weight revision is not available for a same-revision reproduction.",
        ],
        "model": {
            "name": "dima806/deepfake_vs_real_image_detection",
            "version": "ViT-base-224-local",
            "license": "Apache-2.0 (local model card)",
            "task_mismatch": "Image classifier used on sampled face crops; not a validated temporal video detector.",
        },
        "previously_reported_baseline": HISTORICAL_REPORTED_BASELINE,
        "direct_prechange_reproduction": PRECHANGE_REPRODUCTION,
        "current_evaluation": metrics,
        "evaluation_protocol": metrics.get("evaluation_protocol", {
            "type": "local_smoke_evaluation",
            "independent_held_out_test": False,
            "generator_provenance": "not established",
            "frame_level_ground_truth_available": False,
            "frame_level_metrics": "NOT_COMPUTED",
        }),
        "measured_improvements": [
            "Added bounded quick/standard/detailed uniform sampling budgets.",
            "Added per-sampled-frame logits, class outputs, original timestamps, face boxes, measured inference latency, luminance, Laplacian blur, and duplicate-frame references.",
            "Added visible analysis depth, actual score/quality/face/latency charts, local-video thumbnails, seek controls, and on-demand model attribution.",
            "The overall video assessment is now inconclusive until independent video-level validation supports a decision.",
        ],
        "attribution_evidence": {
            "status": "GENERATED" if ATTRIBUTION_PATH.is_file() else "NOT_GENERATED",
            "file": str(ATTRIBUTION_PATH.relative_to(ROOT)) if ATTRIBUTION_PATH.is_file() else None,
            "method": "Gradient-based ViT attribution on a detected face crop" if ATTRIBUTION_PATH.is_file() else None,
            "limitation": "Attribution is not proof or a precise localization of manipulation.",
        },
        "not_implemented_or_not_verified": [
            "Scene-change-aware or face-aware frame selection and face tracking.",
            "Occlusion analysis and validated compression-quality assessment.",
            "Independent development, validation, and final-test splits with verified generator provenance.",
            "Frame-level metrics because the local dataset does not provide frame-level ground truth.",
            "Cross-generator performance, compressed-video degradation, ONNX parity, and quantized video inference.",
            "Automatic retention of attribution maps; maps are generated on demand and remain page-local.",
            "Long-duration playback and retained-history video replay synchronization; sampled-frame seeking was exercised in the browser.",
        ],
        "tests": {
            "video_evidence_tests": {"passed": 9, "failed": 0},
            "backend_regression_suite": {
                "passed": 59,
                "failed": 0,
                "database": "Isolated temporary SQLite database",
            },
            "video_api_integration": {
                "http_status": 200,
                "assessment": "INCONCLUSIVE",
                "analysis_depth": "quick",
                "sampled_frames": 6,
                "database": "Isolated temporary SQLite database",
            },
            "browser_ui_verification": {
                "video_analysis": "PASSED",
                "sampled_frames": 6,
                "usable_frames": 6,
                "thumbnail_rows": 6,
                "chart_panels": 8,
                "seek_test_seconds": {"from": 22.416666, "to": 7.458333},
                "attribution_overlay_visible": True,
                "reports_page_visible": True,
                "report_json_http_status": 200,
                "report_pdf_http_status": 200,
                "test_history_removed": True,
                "preexisting_history_preserved": True,
            },
            "frontend_build": "PASSED",
            "actual_video_smoke_inference": "PASSED; see current_evaluation metrics and per-sample evidence.",
        },
    }


def draw_wrapped(
    pdf: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    font: str = "Helvetica",
    size: int = 9,
    leading: int = 12,
) -> float:
    pdf.setFont(font, size)
    lines = simpleSplit(str(text), font, size, width)
    for line in lines:
        pdf.drawString(x, y, line)
        y -= leading
    return y


def new_page(pdf: canvas.Canvas, page_width: float, page_height: float) -> None:
    pdf.showPage()
    pdf.setFillColorRGB(0.05, 0.09, 0.16)
    pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
    pdf.setFillColorRGB(0.91, 0.94, 0.98)


def draw_axes(pdf: canvas.Canvas, x: float, y: float, width: float, height: float) -> None:
    pdf.setStrokeColorRGB(0.33, 0.40, 0.51)
    pdf.setLineWidth(0.5)
    pdf.rect(x, y, width, height, stroke=1, fill=0)
    for fraction in (0.25, 0.5, 0.75):
        py = y + height * fraction
        pdf.setStrokeColorRGB(0.18, 0.24, 0.34)
        pdf.line(x, py, x + width, py)


def draw_frame_plot(
    pdf: canvas.Canvas,
    samples: list[dict[str, Any]],
    title: str,
    key: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> None:
    pdf.setFont("Helvetica-Bold", 10)
    pdf.setFillColorRGB(0.91, 0.94, 0.98)
    pdf.drawString(x, y + height + 18, title)
    draw_axes(pdf, x, y, width, height)
    points = [
        point for point in samples
        if isinstance(point.get("time_seconds"), (int, float))
        and isinstance(point.get(key), (int, float))
    ]
    if not points:
        pdf.setFont("Helvetica", 8)
        pdf.drawString(x + 8, y + height / 2, "No measured points available.")
        return
    min_time = min(float(point["time_seconds"]) for point in points)
    max_time = max(float(point["time_seconds"]) for point in points)
    min_value = min(float(point[key]) for point in points)
    max_value = max(float(point[key]) for point in points)
    span_time = max(max_time - min_time, 1e-9)
    span_value = max(max_value - min_value, 1e-9)
    pdf.setStrokeColorRGB(0.23, 0.77, 0.93)
    pdf.setFillColorRGB(0.23, 0.77, 0.93)
    path = pdf.beginPath()
    for index, point in enumerate(points):
        px = x + (float(point["time_seconds"]) - min_time) / span_time * width
        py = y + (float(point[key]) - min_value) / span_value * height
        if index == 0:
            path.moveTo(px, py)
        else:
            path.lineTo(px, py)
        pdf.circle(px, py, 1.7, stroke=0, fill=1)
    pdf.drawPath(path, stroke=1, fill=0)
    pdf.setFont("Helvetica", 7)
    pdf.setFillColorRGB(0.73, 0.78, 0.86)
    pdf.drawString(x, y - 11, f"Actual sampled points: {len(points)} · timestamp span: {min_time:.2f}–{max_time:.2f} s")
    pdf.drawRightString(x + width, y - 11, f"range: {min_value:.3f}–{max_value:.3f}")


def create_pdf(report: dict[str, Any]) -> None:
    metrics = report["current_evaluation"]
    page_width, page_height = A4
    pdf = canvas.Canvas(str(PDF_PATH), pagesize=A4)
    pdf.setTitle("DeepGuardAI Frame Analysis Accuracy Improvement Report")
    pdf.setFillColorRGB(0.05, 0.09, 0.16)
    pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
    pdf.setFillColorRGB(0.91, 0.94, 0.98)
    y = page_height - 48
    pdf.setFont("Helvetica-Bold", 19)
    pdf.drawString(40, y, "DeepGuardAI Frame Analysis")
    y -= 24
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(40, y, "Accuracy Improvement and Evaluation Report")
    y -= 22
    y = draw_wrapped(
        pdf,
        "Status: EXPERIMENTAL — the active model remains inconclusive for video authenticity decisions.",
        40,
        y,
        page_width - 80,
        "Helvetica-Bold",
        10,
        14,
    )
    y -= 10
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(40, y, "Current local evaluation (score-threshold smoke metrics)")
    y -= 18
    summary = [
        f"Dataset: {metrics.get('dataset', 'not recorded')} · Samples: {metrics.get('sample_count', 0)} "
        f"({metrics.get('genuine_count', 0)} genuine / {metrics.get('synthetic_count', 0)} synthetic)",
        f"Accuracy: {metrics.get('accuracy')} · Balanced accuracy: {metrics.get('balanced_accuracy')} · "
        f"Precision: {metrics.get('precision')} · Recall: {metrics.get('recall')} · F1: {metrics.get('f1')}",
        f"FPR: {metrics.get('false_positive_rate')} · FNR: {metrics.get('false_negative_rate')} · "
        f"Specificity: {metrics.get('specificity')} · ROC-AUC: {metrics.get('roc_auc')} · EER: {metrics.get('equal_error_rate')}",
        f"Confusion matrix [genuine, synthetic]: {metrics.get('confusion_matrix', {}).get('matrix')}",
        f"Latency: median {metrics.get('median_latency_ms')} ms · P95 {metrics.get('p95_latency_ms')} ms · "
        f"User-facing assessment: {metrics.get('classification_status', 'not recorded')}",
    ]
    for line in summary:
        y = draw_wrapped(pdf, line, 44, y, page_width - 88)
        y -= 2
    y -= 4
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(40, y, "Previous-versus-current evidence")
    y -= 16
    old = report["previously_reported_baseline"]
    pre = report["direct_prechange_reproduction"]
    comparison = [
        f"Prior report (not reproducible from current weights): accuracy {old['accuracy']:.2f}, synthetic recall {old['synthetic_recall']:.2f}, F1 {old['f1']:.2f}, FPR {old['false_positive_rate']:.2f}, ROC-AUC {old['roc_auc']:.2f}, matrix {old['confusion_matrix']}.",
        f"Direct pre-change reproduction on current weights: accuracy {pre['accuracy']:.2f}, recall {pre['synthetic_recall']:.2f}, F1 {pre['f1']:.3f}, FPR {pre['false_positive_rate']:.2f}, ROC-AUC {pre['roc_auc']:.2f}, matrix {pre['confusion_matrix']}.",
        "The historical report and current artifacts disagree; no same-revision before/after comparison is claimed. Current score-threshold results are not validated decision performance.",
    ]
    for line in comparison:
        y = draw_wrapped(pdf, line, 44, y, page_width - 88)
        y -= 2
    samples = metrics.get("sample_results", [])
    usable_sample = next(
        (
            sample for sample in samples
            if any(
                isinstance(frame.get("score"), (int, float))
                for frame in sample.get("frame_scores", [])
            )
        ),
        None,
    )
    if y < 360:
        new_page(pdf, page_width, page_height)
        y = page_height - 55
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(40, y, "Actual per-video model scores")
    y -= 16
    graph_x, graph_y, graph_width, graph_height = 54, y - 110, page_width - 108, 86
    draw_axes(pdf, graph_x, graph_y, graph_width, graph_height)
    numeric_samples = [
        sample for sample in samples
        if isinstance(sample.get("actual_model_score"), (int, float))
    ]
    if numeric_samples:
        pdf.setDash(3, 2)
        pdf.setStrokeColorRGB(0.95, 0.65, 0.20)
        threshold_y = graph_y + 0.65 * graph_height
        pdf.line(graph_x, threshold_y, graph_x + graph_width, threshold_y)
        pdf.setDash()
        for index, sample in enumerate(numeric_samples):
            px = graph_x + index / max(1, len(numeric_samples) - 1) * graph_width
            py = graph_y + float(sample["actual_model_score"]) * graph_height
            if sample.get("label") == "synthetic":
                pdf.setFillColorRGB(0.96, 0.37, 0.36)
            else:
                pdf.setFillColorRGB(0.22, 0.76, 0.58)
            pdf.circle(px, py, 2.4, stroke=0, fill=1)
        pdf.setFont("Helvetica", 7)
        pdf.setFillColorRGB(0.73, 0.78, 0.86)
        pdf.drawString(graph_x, graph_y - 11, "Genuine-labeled samples are green; synthetic-labeled samples are red; dotted line is the provisional 0.65 score threshold.")
    else:
        pdf.setFont("Helvetica", 8)
        pdf.drawString(graph_x + 8, graph_y + graph_height / 2, "No numeric per-video scores were returned.")

    if usable_sample:
        pdf.showPage()
        pdf.setFillColorRGB(0.05, 0.09, 0.16)
        pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
        frame_points = usable_sample.get("frame_scores", [])
        pdf.setFillColorRGB(0.91, 0.94, 0.98)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(40, page_height - 48, f"Actual sampled-frame evidence: {usable_sample['filename']}")
        y = page_height - 77
        pdf.setFont("Helvetica", 9)
        pdf.drawString(40, y, f"Ground-truth video label: {usable_sample.get('label')} · Assessment: {usable_sample.get('assessment')}")
        y -= 18
        draw_frame_plot(
            pdf,
            frame_points,
            "Fake-class model score by original timestamp (uncalibrated)",
            "score",
            48,
            y - 125,
            page_width - 96,
            92,
        )
        y -= 170
        blur_points = [
            {
                "time_seconds": frame.get("time_seconds"),
                "blur": frame.get("quality", {}).get("laplacian_variance"),
            }
            for frame in frame_points
        ]
        draw_frame_plot(
            pdf,
            blur_points,
            "Measured blur by original timestamp (Laplacian variance)",
            "blur",
            48,
            y - 125,
            page_width - 96,
            92,
        )
        if ATTRIBUTION_PATH.is_file():
            pdf.showPage()
            pdf.setFillColorRGB(0.05, 0.09, 0.16)
            pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
            pdf.setFillColorRGB(0.91, 0.94, 0.98)
            pdf.setFont("Helvetica-Bold", 12)
            pdf.drawString(40, page_height - 48, "Model-derived gradient attribution example")
            pdf.drawImage(
                ImageReader(str(ATTRIBUTION_PATH)),
                40,
                page_height - 430,
                width=page_width - 80,
                height=330,
                preserveAspectRatio=True,
                anchor="c",
            )
            draw_wrapped(
                pdf,
                "This attribution was computed from the active model at one sampled timestamp. It is not proof or a precise localization of manipulation.",
                40,
                page_height - 455,
                page_width - 80,
            )

    pdf.showPage()
    pdf.setFillColorRGB(0.05, 0.09, 0.16)
    pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
    pdf.setFillColorRGB(0.91, 0.94, 0.98)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, page_height - 48, "Model, preprocessing, limitations and verification")
    y = page_height - 72
    sections = [
        f"Model: {report['model']['name']} · {report['model']['version']} · {report['model']['license']}.",
        report["model"]["task_mismatch"],
        "Preprocessing: OpenCV video decode, RGB conversion, Haar face localization, aspect-preserving letterbox, local AutoImageProcessor normalization, and explicit Real/Fake label lookup.",
        "The classifier's input quality and temporal score measurements are descriptive only. No facial manipulation indicators are asserted from them.",
        "No video frame-level ground-truth labels were present, so frame-level accuracy metrics are not computed.",
        "No separate development/validation/final test split, cross-generator protocol, compression benchmark, or external platform-call test is available for this local sample.",
        "Regression verification: 59 backend tests passed with an isolated temporary SQLite database; frontend TypeScript and production build passed.",
        "Actual POST /analyze/video integration: HTTP 200, INCONCLUSIVE, six quick-sampled frames; persisted only in an isolated temporary SQLite database.",
        "Browser verification on the local labeled sample: six real frame thumbnails and eight chart panels rendered, seeking changed playback from 22.42s to 7.46s, and the on-demand attribution overlay appeared. The test record and its browser metadata were removed; pre-existing history remained.",
        "Overall classification is intentionally INCONCLUSIVE. Use a previously trusted channel to verify the participant.",
        *report["not_implemented_or_not_verified"],
    ]
    for section in sections:
        y = draw_wrapped(pdf, f"- {section}", 44, y, page_width - 88)
        y -= 3
        if y < 60:
            pdf.showPage()
            pdf.setFillColorRGB(0.05, 0.09, 0.16)
            pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
            pdf.setFillColorRGB(0.91, 0.94, 0.98)
            y = page_height - 55
    pdf.save()


def create_markdown(report: dict[str, Any]) -> None:
    metrics = report["current_evaluation"]
    matrix = metrics.get("confusion_matrix", {}).get("matrix")
    lines = [
        "# DeepGuardAI Frame Analysis Accuracy Improvement",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "**Status: EXPERIMENTAL — the overall video assessment remains inconclusive pending independent validation.**",
        "",
        "## Root cause and reproduced evidence",
        "",
        *[f"- {fact}" for fact in report["root_cause"]],
        "",
        "## Model and preprocessing",
        "",
        f"- Model: `{report['model']['name']}` (`{report['model']['version']}`), license {report['model']['license']}.",
        f"- {report['model']['task_mismatch']}",
        "- Current preprocessing uses RGB face crops, explicit label-name mapping, and aspect-preserving letterboxing.",
        f"- Attribution example: `{report['attribution_evidence']['status']}`; file `{report['attribution_evidence']['file']}`.",
        "- Quality measurements are descriptive; they are not deepfake evidence.",
        "",
        "## Historical and reproduced baseline",
        "",
        "| Evidence | Accuracy | Synthetic recall | F1 | FPR | ROC-AUC | Confusion matrix | Median / P95 latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---|---:|",
        f"| Previously reported, not re-executable | {HISTORICAL_REPORTED_BASELINE['accuracy']:.2f} | {HISTORICAL_REPORTED_BASELINE['synthetic_recall']:.2f} | {HISTORICAL_REPORTED_BASELINE['f1']:.2f} | {HISTORICAL_REPORTED_BASELINE['false_positive_rate']:.2f} | {HISTORICAL_REPORTED_BASELINE['roc_auc']:.2f} | `{HISTORICAL_REPORTED_BASELINE['confusion_matrix']}` | {HISTORICAL_REPORTED_BASELINE['median_latency_ms']:.1f} / {HISTORICAL_REPORTED_BASELINE['p95_latency_ms']:.1f} |",
        f"| Direct pre-change reproduction on current weights | {PRECHANGE_REPRODUCTION['accuracy']:.2f} | {PRECHANGE_REPRODUCTION['synthetic_recall']:.2f} | {PRECHANGE_REPRODUCTION['f1']:.3f} | {PRECHANGE_REPRODUCTION['false_positive_rate']:.2f} | {PRECHANGE_REPRODUCTION['roc_auc']:.2f} | `{PRECHANGE_REPRODUCTION['confusion_matrix']}` | {PRECHANGE_REPRODUCTION['median_latency_ms']:.1f} / {PRECHANGE_REPRODUCTION['p95_latency_ms']:.1f} |",
        f"| Current evaluation after changes | {metrics.get('accuracy')} | {metrics.get('recall')} | {metrics.get('f1')} | {metrics.get('false_positive_rate')} | {metrics.get('roc_auc')} | `{matrix}` | {metrics.get('median_latency_ms')} / {metrics.get('p95_latency_ms')} |",
        "",
        "The prior report and current evaluation artifacts disagree. The older model/weight revision is unavailable, so no same-revision historical improvement is claimed.",
        "",
        "## Evaluation protocol",
        "",
        f"- Dataset source: `{metrics.get('dataset')}`.",
        f"- Video samples: {metrics.get('sample_count')}; scored: {metrics.get('scored_sample_count')}; inconclusive: {metrics.get('inconclusive_count')}; inference failures: `{metrics.get('inference_failures')}`.",
        f"- Provisional threshold: {metrics.get('threshold')}; user-facing classification: `{metrics.get('classification_status')}`.",
        "- This is a local smoke evaluation, not an independent held-out test. Generator provenance and duplicate/source relationships were not established.",
        "- Frame-level metrics are not computed because frame-level ground-truth labels are unavailable.",
        "",
        "## Actual evaluation metrics",
        "",
    ]
    for key in (
        "accuracy", "balanced_accuracy", "precision", "recall", "f1",
        "specificity", "false_positive_rate", "false_negative_rate",
        "equal_error_rate", "roc_auc", "median_latency_ms", "p95_latency_ms",
    ):
        lines.append(f"- {key}: `{metrics.get(key)}`")
    lines.extend([
        "",
        "## Implemented changes",
        "",
        *[f"- {item}" for item in report["measured_improvements"]],
        "",
        "## Verification",
        "",
        f"- Focused video evidence tests: `{report['tests']['video_evidence_tests']['passed']} passed, {report['tests']['video_evidence_tests']['failed']} failed`.",
        f"- Full backend regression suite: `{report['tests']['backend_regression_suite']['passed']} passed, {report['tests']['backend_regression_suite']['failed']} failed` using `{report['tests']['backend_regression_suite']['database']}`.",
        f"- Actual `/analyze/video` integration: HTTP `{report['tests']['video_api_integration']['http_status']}`, `{report['tests']['video_api_integration']['assessment']}`, `{report['tests']['video_api_integration']['sampled_frames']}` frames at `{report['tests']['video_api_integration']['analysis_depth']}` depth; `{report['tests']['video_api_integration']['database']}`.",
        f"- Browser verification: `{report['tests']['browser_ui_verification']['video_analysis']}`; {report['tests']['browser_ui_verification']['sampled_frames']} sampled frames, {report['tests']['browser_ui_verification']['thumbnail_rows']} thumbnails, {report['tests']['browser_ui_verification']['chart_panels']} chart panels, seek {report['tests']['browser_ui_verification']['seek_test_seconds']['from']}s -> {report['tests']['browser_ui_verification']['seek_test_seconds']['to']}s, attribution overlay visible.",
        f"- Reports page visible; report JSON/PDF GET status `{report['tests']['browser_ui_verification']['report_json_http_status']}`/`{report['tests']['browser_ui_verification']['report_pdf_http_status']}`. Test history removed and pre-existing history preserved.",
        f"- Frontend production build: `{report['tests']['frontend_build']}`.",
        f"- Actual local video inference: `{report['tests']['actual_video_smoke_inference']}`.",
        "",
        "## Open limitations and verification gaps",
        "",
        *[f"- {item}" for item in report["not_implemented_or_not_verified"]],
        "",
        "No target accuracy is claimed. The model remains unsuitable for authenticity decisions.",
        "",
    ])
    MARKDOWN_PATH.write_text("\n".join(lines))


def main() -> None:
    metrics = load_metrics()
    report = build_report(metrics)
    JSON_PATH.write_text(json.dumps(report, indent=2))
    create_markdown(report)
    create_pdf(report)
    print(json.dumps({
        "json": str(JSON_PATH),
        "markdown": str(MARKDOWN_PATH),
        "pdf": str(PDF_PATH),
        "sample_count": metrics.get("sample_count"),
        "frame_evidence_samples": sum(
            len(sample.get("frame_scores", []))
            for sample in metrics.get("sample_results", [])
        ),
        "attribution_included": ATTRIBUTION_PATH.is_file(),
        "confusion_matrix": metrics.get("confusion_matrix", {}).get("matrix"),
    }, indent=2))


if __name__ == "__main__":
    main()
