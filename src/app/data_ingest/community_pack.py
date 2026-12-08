"""Install / verify community Qlib CN bin pack (chenditc/investment_data)."""

from __future__ import annotations

import hashlib
import json
import tarfile
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_URL = (
    "https://github.com/chenditc/investment_data/releases/latest/download/qlib_bin.tar.gz"
)


def download_file(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url} -> {dest}", flush=True)

    def _reporthook(block_num: int, block_size: int, total_size: int) -> None:
        if total_size <= 0 or block_num % 200 != 0:
            return
        done = block_num * block_size
        pct = min(100.0, done * 100.0 / total_size)
        print(f"  … {pct:5.1f}% ({done // (1024 * 1024)} / {total_size // (1024 * 1024)} MiB)", flush=True)

    urllib.request.urlretrieve(url, dest, reporthook=_reporthook)  # noqa: S310 — URL from trusted config
    print("Download complete", flush=True)
    return dest


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_qlib_bin(archive: Path, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        # Python 3.12+ supports filter=; keep compatible extract for 3.10/3.11
        tar.extractall(path=target_dir)


def looks_like_qlib_cn(provider_uri: Path) -> bool:
    calendars = provider_uri / "calendars"
    instruments = provider_uri / "instruments"
    features = provider_uri / "features"
    return calendars.is_dir() and instruments.is_dir() and features.is_dir()


def write_watermark(meta_dir: Path, *, source: str, url: str, archive_sha256: str) -> Path:
    meta_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": source,
        "url": url,
        "archive_sha256": archive_sha256,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "license_note": (
            "chenditc/investment_data LICENSE reviewed 2026-12-07: Apache-2.0. "
            "Confirm suitability for your use before redistribution/commercial use."
        ),
    }
    out = meta_dir / "sync_watermark.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out


def bootstrap_community_pack(
    provider_uri: Path,
    meta_dir: Path,
    url: str = DEFAULT_URL,
    *,
    force: bool = False,
) -> Path:
    provider_uri = provider_uri.resolve()
    if looks_like_qlib_cn(provider_uri) and not force:
        print(f"cn_data already present at {provider_uri}; skip download (use --force to redo)")
        return provider_uri

    with tempfile.TemporaryDirectory(prefix="qlib_bin_") as tmp:
        archive = Path(tmp) / "qlib_bin.tar.gz"
        download_file(url, archive)
        digest = sha256_file(archive)
        print(f"archive sha256={digest}")
        # Extract into parent; tarball usually contains calendars/features/instruments at top
        # or a single root folder — normalize afterward.
        staging = Path(tmp) / "extract"
        staging.mkdir()
        extract_qlib_bin(archive, staging)

        # Find directory that contains calendars/
        candidates = [staging] + [p for p in staging.rglob("calendars") if p.is_dir()]
        root = None
        for c in candidates:
            base = c if c.name != "calendars" else c.parent
            if looks_like_qlib_cn(base):
                root = base
                break
        if root is None:
            raise RuntimeError("extracted archive does not look like Qlib cn_data")

        import shutil

        provider_uri.mkdir(parents=True, exist_ok=True)
        # Move children into provider_uri (shutil.move works across filesystems)
        for child in root.iterdir():
            dest = provider_uri / child.name
            if dest.exists():
                if dest.is_dir():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
            shutil.move(str(child), str(dest))

        write_watermark(meta_dir, source="community_pack", url=url, archive_sha256=digest)

    if not looks_like_qlib_cn(provider_uri):
        raise RuntimeError(f"bootstrap finished but {provider_uri} is incomplete")
    print(f"bootstrap ok: {provider_uri}")
    return provider_uri
