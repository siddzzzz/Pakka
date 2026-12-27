from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any, Dict

from backend.config import get_sarvam_client
from backend.services.errors import BUFFER_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry


def _extract_text_from_results(results: Any) -> str:
    if results is None:
        return ""
    if isinstance(results, str):
        return results.strip()
    if hasattr(results, "model_dump"):
        data = results.model_dump()
    elif isinstance(results, dict):
        data = results
    else:
        data = {"text": str(results)}

    chunks: list[str] = []
    for key in ("markdown", "content", "text"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            chunks.append(val.strip())

    pages = data.get("pages") or data.get("documents") or data.get("results") or []
    if isinstance(pages, list):
        for p in pages:
            if isinstance(p, dict):
                for key in ("markdown", "content", "text"):
                    if isinstance(p.get(key), str) and p[key].strip():
                        chunks.append(p[key].strip())
    return "\n\n".join(chunks).strip()


def parse_document_bytes(
    file_bytes: bytes,
    filename: str = "notice.pdf",
    language_code: str = "en-IN",
) -> Dict[str, Any]:
    """
    Parse PDF/image notices using Sarvam Document AI (Sarvam Vision).
    Supports plain .txt/.md directly for fast zero-credit testing.
    """
    ext = Path(filename or "notice.pdf").suffix.lower()
    if ext in {".txt", ".md"}:
        text = file_bytes.decode("utf-8", errors="ignore").strip()
        log_telemetry("document_ai", "plaintext-fastpath", "parse_txt", 1, "ok", filename)
        return {"text": text, "engine": "document_ai", "job_id": None}

    buf = io.BytesIO(file_bytes)
    buf.name = filename or "notice.pdf"
    t0 = time.perf_counter()

    try:
        client = get_sarvam_client()
        job = client.doc_ai.parse(
            file=[(buf.name, buf)],
            language=language_code,
            output_format="md",
            content_type="mixed",
        )
        job_id = getattr(job, "job_id", None) or getattr(job, "id", None)
        if not job_id:
            raise RuntimeError(f"Document AI returned no job_id: {job}")

        # Poll briefly (max ~35s)
        status = ""
        for _ in range(18):
            st = client.doc_ai.get_status(job_id)
            status = (getattr(st, "status", None) or getattr(st, "state", None) or "").lower()
            if status in ("completed", "succeeded", "done", "success"):
                break
            if status in ("failed", "error"):
                raise RuntimeError(f"Document AI job {job_id} failed: {st}")
            time.sleep(2.0)

        results = client.doc_ai.get_results(job_id, format="md")
        text = _extract_text_from_results(results)
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("document_ai", "sarvam-vision", "parse", latency, "ok", f"{filename} ({len(text)} chars)")
        return {"text": text, "engine": "document_ai", "job_id": job_id}
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("document_ai", "sarvam-vision", "parse", latency, "error", str(exc))
        raise
    finally:
        try:
            buf.seek(0)
            buf.truncate(0)
            buf.close()
        except BUFFER_ERRORS:
            pass
        del buf
