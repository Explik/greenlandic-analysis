"""Download the prebuilt giella-kal analyser/generator FSTs from GitHub.

The giellalt/lang-kal repository publishes nightly builds under the release tag
``analyser-kal/dev-latest``. The ``*.pkt.tar.zst`` asset contains compiled
HFST optimized-lookup transducers; we extract only the two we need.
"""
from __future__ import annotations

import io
import sys
import tarfile
from pathlib import Path

import requests
import zstandard

RELEASE_API = "https://api.github.com/repos/giellalt/lang-kal/releases/tags/analyser-kal/dev-latest"
MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
WANTED = ("analyser-gt-desc.hfstol", "generator-gt-norm.hfstol")


def models_present(models_dir: Path = MODELS_DIR) -> bool:
    return all((models_dir / name).is_file() for name in WANTED)


def download_models(models_dir: Path = MODELS_DIR, force: bool = False, log=print) -> None:
    if models_present(models_dir) and not force:
        log(f"Models already present in {models_dir}")
        return

    log("Querying GitHub release for giella-kal analyser package ...")
    release = requests.get(RELEASE_API, timeout=30, headers={"Accept": "application/vnd.github+json"})
    release.raise_for_status()
    assets = [a for a in release.json()["assets"] if a["name"].endswith(".pkt.tar.zst")]
    if not assets:
        raise RuntimeError("No .pkt.tar.zst asset found in release analyser-kal/dev-latest")
    asset = assets[0]
    log(f"Downloading {asset['name']} ({asset['size'] / 1e6:.1f} MB) ...")

    resp = requests.get(asset["browser_download_url"], timeout=300)
    resp.raise_for_status()

    log("Extracting transducers ...")
    raw = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(resp.content))
    models_dir.mkdir(parents=True, exist_ok=True)
    found = set()
    with tarfile.open(fileobj=raw, mode="r|") as tar:
        for member in tar:
            name = Path(member.name).name
            if name in WANTED and member.isfile():
                fh = tar.extractfile(member)
                assert fh is not None
                (models_dir / name).write_bytes(fh.read())
                found.add(name)
    missing = set(WANTED) - found
    if missing:
        raise RuntimeError(f"Archive did not contain: {', '.join(sorted(missing))}")
    (models_dir / "VERSION").write_text(release.json().get("name", "") + "\n", encoding="utf8")
    log(f"Done: {', '.join(WANTED)} -> {models_dir}")


if __name__ == "__main__":
    download_models(force="--force" in sys.argv)
