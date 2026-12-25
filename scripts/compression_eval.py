import argparse
import io
import glob
import os

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from backend.app.services.audio_service import AudioAnalysisService


def mp3_simulation(samples, sr):
    buffer = io.BytesIO()
    sf.write(buffer, samples, sr, format="MP3", subtype="MPEG_LAYER_III")
    buffer.seek(0)
    degraded, sr2 = sf.read(buffer, dtype="float32")
    return degraded, sr2


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    service = AudioAnalysisService()
    if not service.load_model():
        raise SystemExit("MODEL_UNAVAILABLE")

    for path in glob.glob(args.input):
        with open(path, "rb") as handle:
            original = service.analyze(handle.read())
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        mono = audio.mean(axis=1)
        degradation = {
            "clean": mono,
            "noise": mono + np.random.default_rng(42).normal(0, 0.01, mono.shape).astype(np.float32),
            "resampled": resample_poly(mono, 1, 2),
        }
        print(os.path.basename(path), "clean_assessment", original["assessment"])
        for name, samples in degradation.items():
            buffer = io.BytesIO()
            sf.write(buffer, samples, sr // (2 if name == "resampled" else 1),
                     format="WAV")
            result = service.analyze(buffer.getvalue())
            print(name, result["actual_model_score"], result["assessment"])


if __name__ == "__main__":
    main()
