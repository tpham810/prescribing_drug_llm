"""Download FDA Prescribing Information PDFs listed in data/drugs.csv."""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

import httpx

DEFAULT_CSV = Path("data/drugs.csv")
DEFAULT_RAW_DIR = Path("data/raw")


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
) -> tuple[int, int]:
    """Download missing label PDFs into raw_dir.

    Returns (downloaded_count, failed_count).
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    downloaded = 0
    failed = 0
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for row in rows:
            drug_id = row["drug_id"].strip()
            url = row["pdf_url"].strip()
            expected_sha = row.get("sha256", "").strip()
            dest = raw_dir / f"{drug_id}.pdf"

            if dest.exists():
                if expected_sha and file_sha256(dest) != expected_sha:
                    print(f"SHA mismatch for existing {dest}; re-downloading", file=sys.stderr)
                else:
                    continue

            try:
                resp = client.get(url)
                resp.raise_for_status()
                if not resp.content.startswith(b"%PDF"):
                    raise ValueError(f"Response from {url} is not a PDF")
                tmp = dest.with_suffix(".pdf.tmp")
                tmp.write_bytes(resp.content)
                if expected_sha and file_sha256(tmp) != expected_sha:
                    tmp.unlink(missing_ok=True)
                    raise ValueError(f"SHA mismatch for {drug_id}")
                tmp.replace(dest)
                downloaded += 1
                print(f"Downloaded {drug_id} ({len(resp.content) // 1024} KB)")
            except Exception as exc:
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
