import asyncio
import io
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import torch
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from app.api import routes
from app.services.attribution_service import AttributionService
from app.services.video_service import VideoAnalysisService


def _write_video(path: Path, frames: list[np.ndarray], fps: float = 2.0) -> bytes:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (64, 64),
    )
    assert writer.isOpened()
    for frame in frames:
        writer.write(frame)
    writer.release()
    return path.read_bytes()


def test_video_without_detectable_faces_is_inconclusive(tmp_path: Path):
    data = _write_video(
        tmp_path / "blank.mp4",
        [np.zeros((64, 64, 3), dtype=np.uint8) for _ in range(4)],
    )
    service = VideoAnalysisService()
    service.load_model = lambda: True
    service.model = SimpleNamespace(config=SimpleNamespace(
        id2label={0: "Real", 1: "Fake"},
    ))
    result = service.analyze(data)

    assert result["assessment"] == "INCONCLUSIVE"
    assert result["actual_model_score"] is None
    assert result["video_quality"]["sampled_frame_count"] == 4
    assert result["video_quality"]["usable_frame_count"] == 0
    assert result["video_quality"]["inconclusive_frame_count"] == 4
    assert result["face_detection"]["temporal_face_consistency"] is None
    assert all(point["score"] is None for point in result["frame_scores"])


def test_video_result_contains_real_per_frame_model_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    class FakeCascade:
        def empty(self) -> bool:
            return False

        def detectMultiScale(self, image, *args, **kwargs):
            return np.array([[8, 8, 48, 48]], dtype=np.int32)

    class FakeModel:
        config = SimpleNamespace(id2label={0: "Real", 1: "Fake"})

        def __call__(self, **kwargs):
            return SimpleNamespace(logits=torch.tensor([[2.0, -1.0]]))

    monkeypatch.setattr(cv2, "CascadeClassifier", lambda _path: FakeCascade())
    data = _write_video(
        tmp_path / "sample.mp4",
        [
            np.full((64, 64, 3), 80 + index * 30, dtype=np.uint8)
            for index in range(4)
        ],
    )
    service = VideoAnalysisService()
    service.load_model = lambda: True
    service.model = FakeModel()
    service.processor = lambda **kwargs: {"pixel_values": torch.zeros((1, 3, 224, 224))}

    result = service.analyze(data, max_sampled_frames=2, analysis_depth="quick")

    assert result["assessment"] == "INCONCLUSIVE"
    assert result["analysis_depth"] == "quick"
    assert result["video_quality"]["sampled_frame_count"] == 2
    assert result["video_quality"]["usable_frame_count"] == 2
    assert result["video_quality"]["fps"] == 2.0
    assert result["video_quality"]["resolution"] == "64x64"
    assert len(result["frame_scores"]) == 2
    frame = result["frame_scores"][0]
    assert frame["frame_index"] == 0
    assert frame["time_seconds"] == 0.0
    assert frame["raw_logits"] == [2.0, -1.0]
    assert frame["provisional_model_classification"] == "GENUINE"
    assert frame["face_available"] is True
    assert frame["face_boxes_xywh"] == [[8, 8, 48, 48]]
    assert frame["quality"]["mean_luminance_0_255"] > 0
    assert result["inference_latency_ms"] > 0


def test_duplicate_sampled_frames_are_not_reinferred(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    class FakeCascade:
        def empty(self) -> bool:
            return False

        def detectMultiScale(self, image, *args, **kwargs):
            return np.array([[8, 8, 48, 48]], dtype=np.int32)

    class FakeModel:
        config = SimpleNamespace(id2label={0: "Real", 1: "Fake"})

        def __init__(self) -> None:
            self.calls = 0

        def __call__(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(logits=torch.tensor([[0.0, 2.0]]))

    monkeypatch.setattr(cv2, "CascadeClassifier", lambda _path: FakeCascade())
    frame = np.full((64, 64, 3), 120, dtype=np.uint8)
    data = _write_video(tmp_path / "duplicate.mp4", [frame.copy() for _ in range(4)])
    service = VideoAnalysisService()
    service.load_model = lambda: True
    service.model = FakeModel()
    service.processor = lambda **kwargs: {"pixel_values": torch.zeros((1, 3, 224, 224))}

    result = service.analyze(data)

    assert service.model.calls == 1
    assert result["video_quality"]["sampled_frame_count"] == 4
    assert sum(point["duplicate_of_frame"] is not None for point in result["frame_scores"]) == 3


def test_frame_sampling_is_bounded_and_includes_endpoints():
    assert VideoAnalysisService._sample_indices(100, 4) == {0, 33, 66, 99}
    assert VideoAnalysisService._sample_indices(2, 4) == {0, 1}
    assert VideoAnalysisService._sample_indices(0, 4) == set()


def test_letterbox_preserves_aspect_ratio():
    image = np.full((10, 20, 3), 255, dtype=np.uint8)
    result = VideoAnalysisService._letterbox_rgb(image)

    assert result.shape == (20, 20, 3)
    assert np.all(result[:5] == 127)
    assert np.all(result[5:15] == 255)
    assert np.all(result[15:] == 127)


def test_sample_budget_rejects_invalid_values():
    service = VideoAnalysisService()
    with pytest.raises(ValueError, match="Sample budget"):
        service.analyze(b"video", max_sampled_frames=0)


def test_attribution_uses_explicit_fake_label_and_face_crop(
    monkeypatch: pytest.MonkeyPatch,
):
    class FakeCascade:
        def empty(self) -> bool:
            return False

        def detectMultiScale(self, image, **kwargs):
            return np.array([[8, 8, 48, 48]], dtype=np.int32)

    class TinyModel(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.patch = torch.nn.Conv2d(3, 4, kernel_size=3, stride=4)
            self.classifier = torch.nn.Linear(4, 2)
            self.config = SimpleNamespace(id2label={0: "Real", 1: "Fake"})

        def forward(self, pixel_values):
            patches = self.patch(pixel_values)
            logits = self.classifier(patches.mean(dim=(2, 3)))
            return SimpleNamespace(logits=logits)

    monkeypatch.setattr(cv2, "CascadeClassifier", lambda _path: FakeCascade())
    video_service = VideoAnalysisService()
    video_service.load_model = lambda: True
    video_service.model = TinyModel()
    video_service.processor = lambda **kwargs: {
        "pixel_values": torch.zeros((1, 3, 224, 224))
    }

    result = AttributionService(video_service).image_attribution(
        np.full((64, 64, 3), 100, dtype=np.uint8)
    )

    assert result["status"] == "ATTRIBUTION_DERIVED"
    assert result["target_class"] == "Fake"
    assert result["face_bounding_box_xywh"] == [8, 8, 48, 48]
    assert 0 <= result["uncalibrated_fake_class_score"] <= 1
    assert result["heatmap_png"].startswith("data:image/png;base64,")


def test_video_api_passes_analysis_depth_without_writing_production_history(
    monkeypatch: pytest.MonkeyPatch,
):
    received = {}
    result = {"analysis_id": "isolated", "assessment": "INCONCLUSIVE"}

    def analyze(data: bytes, **kwargs):
        received.update(kwargs)
        assert data == b"video"
        return result

    monkeypatch.setattr(routes.video_service, "analyze", analyze)
    monkeypatch.setattr(routes.database, "save_analysis", lambda *args, **kwargs: {})
    upload = UploadFile(
        filename="sample.mp4",
        file=io.BytesIO(b"video"),
        headers=Headers({"content-type": "video/mp4"}),
    )

    response = asyncio.run(routes.analyze_video(upload, False, "quick"))

    assert response == result
    assert received == {"max_sampled_frames": 6, "analysis_depth": "quick"}


def test_video_api_rejects_unknown_analysis_depth():
    upload = UploadFile(
        filename="sample.mp4",
        file=io.BytesIO(b"video"),
        headers=Headers({"content-type": "video/mp4"}),
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(routes.analyze_video(upload, False, "unbounded"))

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "INVALID_ANALYSIS_DEPTH"
