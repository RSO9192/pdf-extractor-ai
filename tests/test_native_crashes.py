"""Verify PDF extraction survives fatal signals from native code."""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from pdf_extractor_ai import PdfExtractor, _worker
from pdf_extractor_ai._worker import PdfWorkerError
from tests.test_extractor import _pdf


@pytest.mark.skipif(sys.platform == "win32", reason="Uses POSIX signals")
def test_fatal_signals_retry_and_leave_extractor_usable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def spawn(args: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        assert args == [sys.executable, "-m", "pdf_extractor_ai._worker"]
        return subprocess.Popen(
            [
                sys.executable,
                "-c",
                """
import os
import resource
import signal
from types import SimpleNamespace

from docling_core.types.doc.document import DoclingDocument
from pdf_extractor_ai import _worker

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

def build_converter(do_ocr, *, use_pdfium, ocr_tables):
    def convert(source, *, page_range):
        if not use_pdfium and source.name in {"recover.pdf", "crash.pdf"}:
            os.kill(os.getpid(), signal.SIGSEGV)
        if use_pdfium and source.name == "crash.pdf":
            os.kill(os.getpid(), signal.SIGILL)
        return SimpleNamespace(document=DoclingDocument(name=source.name))
    return SimpleNamespace(convert=convert)

_worker.build_converter = build_converter
_worker.main()
""",
            ],
            **kwargs,
        )

    monkeypatch.setattr(_worker, "Popen", spawn)
    data = _pdf(1)
    with PdfExtractor() as extractor:
        assert extractor.extract(data, name="recover.pdf").name == "recover.pdf"
        with pytest.raises(PdfWorkerError, match=r"PDFium.*crash.pdf.*SIGILL") as error:
            extractor.extract(data, name="crash.pdf")
        assert "SIGSEGV" in str(error.value.__cause__)
        with pytest.raises(ValueError, match="no pages"):
            extractor.extract(b"", name="empty.pdf")
        assert extractor.extract(data, name="healthy.pdf").name == "healthy.pdf"


@pytest.mark.slow
def test_sig_fail_pdf_does_not_kill_extractor() -> None:
    pdf = Path(__file__).parent / "test_data" / "sig-fail.pdf"
    # Keep pytest alive even if the extractor regresses and takes down its caller.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from pathlib import Path
from pdf_extractor_ai import PdfExtractor

if sys.platform != "win32":
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

data = Path(sys.argv[1]).read_bytes()
with PdfExtractor() as extractor:
    document = extractor.extract(data, do_ocr=False, max_pages=28, name="sig-fail.pdf")
    assert sorted(document.pages) == list(range(1, 29))
    assert any(item.text for item in document.texts)
    assert list(extractor.extract(data, max_pages=1).pages) == [1]
""",
            str(pdf),
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, (result.returncode, result.stderr)
