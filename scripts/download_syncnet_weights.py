import hashlib
import os
import ssl
import tempfile
import urllib.request
from pathlib import Path

import certifi


WEIGHTS = {
    "syncnet_v2.model": (
        "https://www.robots.ox.ac.uk/~vgg/software/lipsync/data/syncnet_v2.model",
        "961e8696f888fce4f3f3a6c3d5b3267cf5b343100b238e79b2659bff2c605442",
    ),
    "sfd_face.pth": (
        "https://www.robots.ox.ac.uk/~vgg/software/lipsync/data/sfd_face.pth",
        "d54a87c2b7543b64729c9a25eafd188da15fd3f6e02f0ecec76ae1b30d86c491",
    ),
}
DESTINATION = Path(__file__).resolve().parents[1] / "models" / "weights" / "syncnet"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(name: str, url: str, expected_digest: str) -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    target = DESTINATION / name
    if target.is_file() and sha256(target) == expected_digest:
        print(f"Verified existing {target}")
        return

    with tempfile.NamedTemporaryFile(
        prefix=f".{name}.",
        dir=DESTINATION,
        delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "DeepGuardAI local model setup"},
        )
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(request, context=context, timeout=60) as response:
            with temporary_path.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        actual_digest = sha256(temporary_path)
        if actual_digest != expected_digest:
            raise ValueError(f"SHA-256 verification failed for {name}.")
        os.replace(temporary_path, target)
        print(f"Downloaded and verified {target}")
    finally:
        temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    for filename, (url, digest) in WEIGHTS.items():
        download(filename, url, digest)
