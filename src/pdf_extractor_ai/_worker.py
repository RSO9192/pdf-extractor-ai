"""Run native PDF extraction in a fresh interpreter, one job at a time."""

import gc
import logging
import os
import pickle
import signal
import sys
import traceback
from subprocess import PIPE, Popen, TimeoutExpired
from typing import Any

from pdf_extractor_ai.extractor import _convert_pdf, _Job, build_converter
from pdf_extractor_ai.scanned import is_scanned_pdf

logger = logging.getLogger(__name__)


class PdfWorkerError(RuntimeError):
    """A PDF conversion worker exited without returning a result."""


class ConversionWorker:
    def __init__(self) -> None:
        self._process: Popen[bytes] | None = None

    def extract(self, job: _Job) -> Any:
        try:
            return self._request(job, use_pdfium=False)
        except PdfWorkerError as primary_error:
            logger.warning("%s; retrying with PDFium in a fresh worker", primary_error)
            try:
                return self._request(job, use_pdfium=True)
            except Exception as fallback_error:
                raise fallback_error from primary_error

    def _request(self, job: _Job, *, use_pdfium: bool) -> Any:
        process = self._process
        if process is not None and process.poll() is not None:
            self.close()
            process = None
        if process is None:
            process = self._process = Popen(
                [sys.executable, "-m", "pdf_extractor_ai._worker"],
                stdin=PIPE,
                stdout=PIPE,
            )
        assert process.stdin is not None and process.stdout is not None
        try:
            pickle.dump(
                (job, use_pdfium), process.stdin, protocol=pickle.HIGHEST_PROTOCOL
            )
            process.stdin.flush()
            succeeded, result = pickle.load(process.stdout)
        except (EOFError, OSError, pickle.UnpicklingError) as exc:
            exit_code = self.close()
            backend = "PDFium" if use_pdfium else "Docling"
            status = f"exit code {exit_code}"
            if exit_code is not None and exit_code < 0:
                try:
                    status = signal.Signals(-exit_code).name
                except ValueError:
                    status = f"signal {-exit_code}"
            raise PdfWorkerError(
                f"{backend} worker exited while extracting {job.name!r} ({status})"
            ) from exc
        if not succeeded:
            raise result
        return result

    def close(self) -> int | None:
        process, self._process = self._process, None
        if process is None:
            return None
        assert process.stdin is not None and process.stdout is not None
        process.stdout.close()
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            return process.wait(timeout=5)
        except TimeoutExpired:
            process.kill()
            return process.wait()


def _extract(
    job: _Job, converters: dict[tuple[bool, bool, bool], Any], *, use_pdfium: bool
) -> Any:
    job.ocr_tables = is_scanned_pdf(job.pdf_bytes, max_pages=job.max_pages)
    if job.ocr_tables and not job.do_ocr:
        logger.info(
            "Detected scanned PDF %s; enabling full-page OCR for tables", job.name
        )
        job.do_ocr = True
    key = (job.do_ocr, job.ocr_tables, use_pdfium)
    converter = converters.get(key)
    if converter is None:
        converter = build_converter(
            job.do_ocr, ocr_tables=job.ocr_tables, use_pdfium=use_pdfium
        )
        converters[key] = converter
    return _convert_pdf(converter, job, use_pdfium=use_pdfium)


def main() -> None:
    # Keep native diagnostics off the response stream, including writes to fd 1.
    with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as responses:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        converters: dict[tuple[bool, bool, bool], Any] = {}
        while True:
            try:
                job, use_pdfium = pickle.load(sys.stdin.buffer)
            except EOFError:
                return
            try:
                payload = pickle.dumps(
                    (True, _extract(job, converters, use_pdfium=use_pdfium)),
                    protocol=pickle.HIGHEST_PROTOCOL,
                )
            except Exception as exc:  # noqa: BLE001 - forward job errors to the caller
                trace = traceback.format_exc()
                exc.add_note(trace)
                try:
                    payload = pickle.dumps(
                        (False, exc), protocol=pickle.HIGHEST_PROTOCOL
                    )
                    # Some exception constructors cannot rebuild from their args.
                    pickle.loads(payload)
                except Exception:  # noqa: BLE001 - the exception may fail to pickle
                    error = RuntimeError(f"{type(exc).__name__}: {exc}")
                    error.add_note(trace)
                    payload = pickle.dumps(
                        (False, error), protocol=pickle.HIGHEST_PROTOCOL
                    )
            responses.write(payload)
            responses.flush()
            del job, payload
            gc.collect()


if __name__ == "__main__":
    main()
