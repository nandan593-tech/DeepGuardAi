import base64
import time
from typing import Dict

import cv2
import numpy as np
import torch

from .video_service import VideoAnalysisService

class AttributionService:
    def __init__(self, video_service: VideoAnalysisService) -> None:
        self.video_service = video_service
        self.model = None
        self.processor = None

    def load_model(self) -> bool:
        if not self.video_service.load_model():
            return False
        self.model = self.video_service.model
        self.processor = self.video_service.processor
        return self.model is not None and self.processor is not None

    def image_attribution(self, frame: np.ndarray) -> Dict[str, object]:
        if not self.load_model():
            raise RuntimeError("MODEL_UNAVAILABLE")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        if cascade.empty():
            raise RuntimeError("FACE_DETECTOR_UNAVAILABLE")
        boxes = cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(24, 24),
        )
        if len(boxes) == 0:
            raise ValueError("NO_FACE_FOR_ATTRIBUTION")
        x, y, width, height = max(boxes, key=lambda box: int(box[2]) * int(box[3]))
        x, y = max(0, int(x)), max(0, int(y))
        x2 = min(frame.shape[1], x + int(width))
        y2 = min(frame.shape[0], y + int(height))
        face = frame[y:y2, x:x2]
        if face.size == 0:
            raise ValueError("NO_FACE_FOR_ATTRIBUTION")
        rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
        prepared = VideoAnalysisService._letterbox_rgb(rgb)
        inputs = self.processor(images=prepared, return_tensors="pt")
        for value in inputs.values():
            if isinstance(value, torch.Tensor) and value.is_floating_point():
                value.requires_grad_(True)
        started = time.perf_counter()

        activations = None
        gradients = None
        target_module = None
        for module in reversed(list(self.model.modules())):
            if isinstance(module, torch.nn.Linear):
                continue
            if isinstance(module, torch.nn.Conv2d):
                target_module = module
                break

        if target_module is None:
            embeddings = self.model.vit.embeddings
            target_module = embeddings.patch_embeddings.projection

        def forward_hook(module, args, output):
            nonlocal activations
            activations = output

        def backward_hook(module, grad_input, grad_output):
            nonlocal gradients
            gradients = grad_output[0]

        handles = [
            target_module.register_forward_hook(forward_hook),
            target_module.register_full_backward_hook(backward_hook),
        ]
        try:
            logits = self.model(**inputs).logits
            labels = {
                str(index): str(label)
                for index, label in self.model.config.id2label.items()
            }
            fake_index = self.video_service._find_label_index(
                labels, {"fake", "synthetic", "deepfake"}
            )
            real_index = self.video_service._find_label_index(
                labels, {"real", "genuine", "authentic"}
            )
            if fake_index is None or real_index is None or fake_index == real_index:
                raise RuntimeError("MODEL_LABEL_UNSUPPORTED")
            score = logits[0, fake_index]
            self.model.zero_grad(set_to_none=True)
            score.backward()
        finally:
            for handle in handles:
                handle.remove()

        if activations is None or gradients is None:
            raise RuntimeError("ATTRIBUTION_UNAVAILABLE")
        activation = activations.detach()
        gradient = gradients.detach()
        if activation.ndim == 4:
            weights = gradient.mean(dim=(2, 3), keepdim=True)
            cam = (weights * activation).sum(dim=1).squeeze(0)
        elif activation.ndim == 3:
            weights = gradient.mean(dim=1, keepdim=True)
            cam = (weights * activation).sum(dim=-1).squeeze(0)
            size = int(np.ceil(np.sqrt(cam.shape[0])))
            cam = cam[:size * size].reshape(size, size)
        else:
            raise RuntimeError("ATTRIBUTION_UNSUPPORTED")
        cam = torch.relu(cam)
        cam = cam - cam.min()
        cam = cam / (cam.max() + 1e-8)
        cam = cam.detach().cpu().numpy()
        cam = cv2.resize(cam.astype(np.float32), (x2 - x, y2 - y))
        heatmap = cv2.applyColorMap(
            np.uint8(255 * cam),
            cv2.COLORMAP_JET,
        )
        overlay = frame.copy()
        overlay[y:y2, x:x2] = cv2.addWeighted(
            face, 0.65, heatmap, 0.35, 0
        )
        heatmap_image = np.zeros((*frame.shape[:2], 4), dtype=np.uint8)
        heatmap_image[y:y2, x:x2, :3] = heatmap
        heatmap_image[y:y2, x:x2, 3] = np.uint8(np.clip(cam * 220, 0, 220))
        overlay_ok, overlay_encoded = cv2.imencode(".png", overlay)
        heatmap_ok, heatmap_encoded = cv2.imencode(".png", heatmap_image)
        original_ok, original_encoded = cv2.imencode(".png", frame)
        if not overlay_ok or not heatmap_ok or not original_ok:
            raise RuntimeError("HEATMAP_ENCODING_FAILED")
        elapsed = (time.perf_counter() - started) * 1000
        fake_score = float(torch.softmax(logits, dim=-1)[0, fake_index].item())
        return {
            "status": "ATTRIBUTION_DERIVED",
            "method": "Gradient-based ViT attribution",
            "target_class": "Fake",
            "uncalibrated_fake_class_score": fake_score,
            "face_bounding_box_xywh": [x, y, x2 - x, y2 - y],
            "original_frame_png": "data:image/png;base64," +
                                  base64.b64encode(original_encoded.tobytes()).decode(),
            "heatmap_png": "data:image/png;base64," +
                           base64.b64encode(heatmap_encoded.tobytes()).decode(),
            "overlay_png": "data:image/png;base64," +
                           base64.b64encode(overlay_encoded.tobytes()).decode(),
            "latency_ms": elapsed,
            "limitation":
                "Model attribution does not prove the exact location of manipulation.",
        }
