"""Unit tests for FDA label PDF downloader security and integrity checks."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from prescribing_drug_llm.download import download_all


def _write_csv(csv_path: Path, rows: list[tuple[str, str, str]]) -> None:
    lines = ["drug_id,pdf_url,sha256"]
    for drug_id, url, sha in rows:
        lines.append(f"{drug_id},{url},{sha}")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_download_rejects_non_https_and_disallowed_hosts(tmp_path: Path) -> None:
    """Non-HTTPS URLs and non-DailyMed hosts are rejected before any request."""
    csv_path = tmp_path / "drugs.csv"
    raw_dir = tmp_path / "raw"
    _write_csv(
        csv_path,
        [
            ("drug_http", "http://dailymed.nlm.nih.gov/a.pdf", ""),
            ("drug_evil", "https://evil.example.com/a.pdf", ""),
        ],
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected network request to {request.url}")

    with httpx.Client(transport=httpx.MockTransport(_handler), follow_redirects=True) as client:
        downloaded, failed = download_all(csv_path=csv_path, raw_dir=raw_dir, client=client)

    assert (downloaded, failed) == (0, 2)
    assert list(raw_dir.glob("*")) == []


def test_download_rejects_redirect_to_disallowed_host(tmp_path: Path) -> None:
    """Redirects to non-allowlisted hosts are rejected."""
    csv_path = tmp_path / "drugs.csv"
    raw_dir = tmp_path / "raw"
    _write_csv(csv_path, [("apixaban", "https://dailymed.nlm.nih.gov/ok", "")])

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "dailymed.nlm.nih.gov":
            return httpx.Response(302, headers={"Location": "https://evil.example.com/p.pdf"})
        return httpx.Response(200, content=b"%PDF-1.7 evil")

    with httpx.Client(transport=httpx.MockTransport(_handler), follow_redirects=True) as client:
        downloaded, failed = download_all(csv_path=csv_path, raw_dir=raw_dir, client=client)

    assert (downloaded, failed) == (0, 1)
    assert not (raw_dir / "apixaban.pdf").exists()


def test_download_rejects_oversized_response(tmp_path: Path) -> None:
    """Responses exceeding max_bytes are rejected and leave no temp or final file."""
    csv_path = tmp_path / "drugs.csv"
    raw_dir = tmp_path / "raw"
    _write_csv(
        csv_path,
        [("apixaban", "https://dailymed.nlm.nih.gov/dailymed/getFile.cfm?setid=1&type=pdf", "")],
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-" + b"x" * 100)

    with httpx.Client(transport=httpx.MockTransport(_handler), follow_redirects=True) as client:
        downloaded, failed = download_all(
            csv_path=csv_path,
            raw_dir=raw_dir,
            max_bytes=16,
            client=client,
        )

    assert (downloaded, failed) == (0, 1)
    assert list(raw_dir.glob("*")) == []


def test_download_rejects_path_traversal_drug_id(tmp_path: Path) -> None:
    """Invalid drug_id values like '../escape' are rejected without writing outside raw_dir."""
    csv_path = tmp_path / "drugs.csv"
    raw_dir = tmp_path / "raw"
    _write_csv(
        csv_path,
        [("../escape", "https://dailymed.nlm.nih.gov/dailymed/getFile.cfm?setid=1&type=pdf", "")],
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-1.7 ok")

    with httpx.Client(transport=httpx.MockTransport(_handler), follow_redirects=True) as client:
        downloaded, failed = download_all(csv_path=csv_path, raw_dir=raw_dir, client=client)

    assert (downloaded, failed) == (0, 1)
    assert not (tmp_path / "escape.pdf").exists()


def test_download_accepts_valid_dailymed_pdf_with_matching_sha(tmp_path: Path) -> None:
    """Valid HTTPS DailyMed PDF with matching SHA-256 is written atomically."""
    content = b"%PDF-1.7 valid label"
    sha = hashlib.sha256(content).hexdigest()
    csv_path = tmp_path / "drugs.csv"
    raw_dir = tmp_path / "raw"
    _write_csv(
        csv_path,
        [("apixaban", "https://dailymed.nlm.nih.gov/dailymed/getFile.cfm?setid=1&type=pdf", sha)],
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=content)

    with httpx.Client(transport=httpx.MockTransport(_handler), follow_redirects=True) as client:
        downloaded, failed = download_all(csv_path=csv_path, raw_dir=raw_dir, client=client)

    assert (downloaded, failed) == (1, 0)
    assert (raw_dir / "apixaban.pdf").read_bytes() == content
