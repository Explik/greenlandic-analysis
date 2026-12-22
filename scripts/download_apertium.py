"""Download Apertium transducers for the endings builder (Hungarian, Mongolian, Georgian).

The Apertium nightly apt repository publishes compiled language packages as
``.deb`` files. They are unpacked in pure Python (ar + tar) and only the
analyser/generator are kept, as AT&T text under ``models/apertium/<code>/``:

* some packages ship ``<code>.automorf.att.gz`` / ``<code>.autogen.att.gz``;
* hun ships lttoolbox binaries only, which are converted with :mod:`agg.lttoolbox`.

Mongolian (khk) and Georgian (kat) are not downloaded: patched builds live in
``vendor/apertium-<code>/`` (see their READMEs) and are copied into place. A copy
whose ``VERSION`` differs, such as an older nightly download, is replaced.

For Hungarian the LibreOffice Hunspell dictionary (MPL 2.0 / LGPL 3+) is also
downloaded, to check generated forms.

Usage:  python scripts/download_apertium.py [hun khk kat] [--force]
"""
from __future__ import annotations

import io
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agg.lttoolbox import bin_to_att  # noqa: E402
from agg.profiles import MODELS_DIR  # noqa: E402
from agg.speller import clean_aff, clean_dic  # noqa: E402

REPO = "https://apertium.projectjj.com/apt/nightly"
PACKAGES_URL = f"{REPO}/dists/noble/main/binary-amd64/Packages"
HUNSPELL_URL = "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/hu_HU/hu_HU.{ext}"
CODES = ("hun", "khk", "kat")
FILES = ("analyser.att.gz", "generator.att.gz")
VENDORED = {code: Path(__file__).resolve().parent.parent / "vendor" / f"apertium-{code}" for code in ("khk", "kat")}


def models_present(code: str, models_dir: Path = MODELS_DIR) -> bool:
    d = models_dir / code
    if not all((d / f).is_file() for f in FILES):
        return False
    if code in VENDORED:      # an older (e.g. unpatched nightly) copy counts as missing
        version = d / "VERSION"
        return version.is_file() and version.read_bytes() == (VENDORED[code] / "VERSION").read_bytes()
    return True


def install_vendored(code: str, models_dir: Path = MODELS_DIR, log=print) -> None:
    src, dest = VENDORED[code], models_dir / code
    dest.mkdir(parents=True, exist_ok=True)
    for name in (*FILES, "VERSION"):
        shutil.copyfile(src / name, dest / name)
    log(f"Installed the patched apertium-{code} from {src} into {dest}")


def package_info(code: str, index: str) -> dict[str, str]:
    """Fields of the ``apertium-<code>`` stanza in an apt ``Packages`` index."""
    for stanza in index.split("\n\n"):
        fields = {}
        for line in stanza.splitlines():
            if ":" in line and not line.startswith(" "):
                k, _, v = line.partition(":")
                fields[k.strip()] = v.strip()
        if fields.get("Package") == f"apertium-{code}":
            return fields
    raise RuntimeError(f"apertium-{code} not found in {PACKAGES_URL}")


def deb_members(data: bytes) -> dict[str, bytes]:
    """Files of a .deb's data tarball under ``share/apertium/``, by base name."""
    if not data.startswith(b"!<arch>\n"):
        raise RuntimeError("not a .deb archive")
    pos = 8
    while pos + 60 <= len(data):
        name = data[pos:pos + 16].decode("ascii").strip().rstrip("/")
        size = int(data[pos + 48:pos + 58].decode("ascii").strip())
        body = data[pos + 60:pos + 60 + size]
        pos += 60 + size + (size % 2)
        if not name.startswith("data.tar"):
            continue
        if name.endswith(".zst"):
            import zstandard
            body = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(body)).read()
        out: dict[str, bytes] = {}
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:*") as tar:
            for m in tar:
                if m.isfile() and "/share/apertium/" in m.name:
                    fh = tar.extractfile(m)
                    if fh is not None:
                        out[Path(m.name).name] = fh.read()
        return out
    raise RuntimeError("no data.tar in .deb")


def download_language(code: str, index: str, models_dir: Path = MODELS_DIR, log=print) -> None:
    info = package_info(code, index)
    url = f"{REPO}/{info['Filename']}"
    log(f"Downloading {Path(url).name} ({int(info.get('Size', 0)) / 1e6:.1f} MB) ...")
    resp = requests.get(url, timeout=300)
    resp.raise_for_status()
    members = deb_members(resp.content)
    dest = models_dir / code
    dest.mkdir(parents=True, exist_ok=True)
    for kind, out_name in (("automorf", "analyser.att.gz"), ("autogen", "generator.att.gz")):
        att, binary = f"{code}.{kind}.att.gz", f"{code}.{kind}.bin"
        if att in members:
            (dest / out_name).write_bytes(members[att])
        elif binary in members:
            log(f"  converting {binary} to AT&T ...")
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / binary
                src.write_bytes(members[binary])
                bin_to_att(src, dest / out_name)
        else:
            raise RuntimeError(f"apertium-{code} has neither {att} nor {binary}")
    (dest / "VERSION").write_text(f"apertium-{code} {info.get('Version', '')}\n", encoding="utf8")
    if code == "hun":
        download_hunspell(dest, log)
    log(f"Done: {dest}")


def download_hunspell(dest: Path, log=print) -> None:
    log("Downloading Hungarian Hunspell dictionary (LibreOffice) ...")
    for ext, clean in (("aff", clean_aff), ("dic", clean_dic)):
        resp = requests.get(HUNSPELL_URL.format(ext=ext), timeout=120)
        resp.raise_for_status()
        (dest / f"hu_HU.{ext}").write_bytes(clean(resp.content))


def download_models(codes=CODES, models_dir: Path = MODELS_DIR, force: bool = False, log=print) -> None:
    todo = [c for c in codes if force or not models_present(c, models_dir)]
    for code in [c for c in todo if c in VENDORED]:
        install_vendored(code, models_dir, log)
    todo = [c for c in todo if c not in VENDORED]
    if not todo:
        log(f"Apertium models present in {models_dir}")
        return
    log("Reading the Apertium nightly package index ...")
    resp = requests.get(PACKAGES_URL, timeout=60)
    resp.raise_for_status()
    for code in todo:
        download_language(code, resp.text, models_dir, log)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    download_models(args or CODES, force="--force" in sys.argv)
