import argparse
import os
import torch
from transformers import AutoModelForAudioClassification


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", default="models/audio_wav2vec2.onnx")
    args = parser.parse_args()
    model = AutoModelForAudioClassification.from_pretrained(
        args.model, local_files_only=True
    ).eval()
    dummy = torch.zeros((1, 16000), dtype=torch.float32)
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    try:
        torch.onnx.export(
            model,
            (dummy,),
            args.output,
            input_names=["input_values"],
            output_names=["logits"],
            dynamic_axes={
                "input_values": {0: "batch", 1: "samples"},
                "logits": {0: "batch"},
            },
            opset_version=17,
        )
        print("EXPORTED", args.output)
    except Exception as exc:
        print("EXPORT_FAILED", type(exc).__name__, str(exc))
        raise


if __name__ == "__main__":
    main()
