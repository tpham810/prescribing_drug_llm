"""Download FDA Prescribing Information PDFs listed in data/drugs.csv."""

from __future__ import annotations

import csv
import hashlib
import re
import sys
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlparse

import httpx

DEFAULT_CSV = Path("data/drugs.csv")
DEFAULT_RAW_DIR = Path("data/raw")
ALLOWED_HOSTS = frozenset({"dailymed.nlm.nih.gov"})
DEFAULT_MAX_BYTES = 50 * 1024 * 1024
_DRUG_ID_RE = re.compile(r"^[a-z0-9_]+$")


def _validate_url(url: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> None:
    """Require HTTPS and an allowlisted hostname."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in allowed_hosts:
        raise ValueError(f"Disallowed PDF URL: {url}")


def _safe_dest(raw_dir: Path, drug_id: str) -> Path:
    """Validate drug_id and resolve destination inside raw_dir."""
    if not _DRUG_ID_RE.fullmatch(drug_id):
        raise ValueError(f"Invalid drug_id: {drug_id}")
    root = raw_dir.resolve()
    dest = (root / f"{drug_id}.pdf").resolve()
    if not dest.is_relative_to(root):
        raise ValueError(f"Unsafe output path for {drug_id}")
    return dest


def file_sha256(path: Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_all(
    csv_path: Path = DEFAULT_CSV,
    raw_dir: Path = DEFAULT_RAW_DIR,
    timeout: float = 60.0,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> tuple[int, int]:
    """Download missing label PDFs into raw_dir.

    Returns (downloaded_count, failed_count).
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    downloaded = 0
    failed = 0
    client_ctx = (
        nullcontext(client)
        if client is not None
        else httpx.Client(timeout=timeout, follow_redirects=True)
    )
    with client_ctx as active_client:
        for row in rows:
            drug_id = row["drug_id"].strip()
            url = row["pdf_url"].strip()
            expected_sha = row.get("sha256", "").strip()

            try:
                dest = _safe_dest(raw_dir, drug_id)
                _validate_url(url)
            except Exception as exc:
                failed += 1
                print(f"Failed {drug_id}: {exc}", file=sys.stderr)
                continue

            if dest.exists():
                if expected_sha and file_sha256(dest) != expected_sha:
                    print(f"SHA mismatch for existing {dest}; re-downloading", file=sys.stderr)
                else:
                    continue

            tmp = dest.with_suffix(".pdf.tmp")
            try:
                with active_client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    _validate_url(str(resp.url))
                    buf = bytearray()
                    for chunk in resp.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            raise ValueError(f"Response exceeds max_bytes ({max_bytes})")
                data = bytes(buf)
                if not data.startswith(b"%PDF"):
                    raise ValueError(f"Response from {url} is not a PDF")
                tmp.write_bytes(data)
                if expected_sha and file_sha256(tmp) != expected_sha:
                    raise ValueError(f"SHA mismatch for {drug_id}")
                tmp.replace(dest)
                downloaded += 1
                print(f"Downloaded {drug_id} ({len(data) // 1024} KB)")
            except Exception as exc:
                tmp.unlink(missing_ok=True)
                failed += 1
                print(f"Failed {drug_id}: {exc}", file=sys.stderr)

    return downloaded, failed


def main() -> int:
    """CLI entry point for downloading label PDFs."""
    downloaded, failed = download_all()
    print(f"Done: {downloaded} downloaded, {failed} failed.")
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
