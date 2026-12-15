# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.6] - 2026-12-15

### Changed

- Upgrade locked dependencies, including Docling 2.159.0, docling-core 2.110.0, docling-parse 7.29.1, and RapidOCR 3.10.1. The model-download repos, revisions, and RapidOCR ONNX files are unchanged.

## [0.3.5] - 2026-12-03

### Fixed

- Run default PDF extraction in a reusable child process so native parser crashes such as `SIGBUS`, `SIGILL`, and `SIGSEGV` cannot terminate the caller. If the child crashes, retry the PDF with PDFium in a fresh process. If that process also crashes, raise a Python `RuntimeError` that identifies the signal or exit status. Custom converter factories run in the caller's process.
- Add regression coverage for the World Bank PDF that crashes Docling with OCR disabled, plus signal tests that verify the extractor can handle later requests after a worker crash.

## [0.3.4] - 2026-11-24

### Added

- `pdf_extractor_download_models` is installed with the package. It downloads the Docling and RapidOCR weights a container needs before `HF_HUB_OFFLINE` is set. The README records the pinned model revisions and says to update `src/pdf_extractor_ai/download_models.py` when the Docling version changes.

## [0.3.3] - 2026-11-24

### Added

- `scripts/download_models.py` downloads the Docling and RapidOCR weights a container needs before `HF_HUB_OFFLINE` is set. The README records the pinned model revisions and says to update that script when the Docling version changes.

## [0.3.2] - 2026-11-11

### Fixed

- Require `docling>=2.150.0` and `docling-parse>=7.25.0`. docling-parse 7.25.0 ships an updated Blend2D and no longer segfaults while parsing some PDFs (for example the scanned Kenya report in [#4](https://github.com/RSO9192/pdf-extractor-ai/issues/4)). A slow regression test covers that document.

## [0.3.1] - 2026-10-28

### Fixed

- The picture filter builds Docling's figure classifier through Docling's public engine API instead of private attributes of its classifier stage, so a Docling update cannot quietly switch filtering off.
- A custom `PictureClassifier` that returns the wrong number of labels no longer fails the document; its pictures are sent unfiltered, like any other classifier failure.
- When the classifier fails, the one-time warning now says plainly that the picture filter is off and every picture (including icons, photos and logos) is sent to the vision model.

## [0.3.0] - 2026-10-28

### Changed

- `summarize_images` no longer sends pictures that carry no information to the vision model. Pictures smaller than 10,000 pixels are skipped, and the rest are classified with Docling's document figure classifier (`DocumentFigureClassifier-v2.5`); a picture labelled `icon`, `photograph`, `logo`, `bar_code`, `qr_code`, `signature` or `stamp` with confidence 0.6 or higher is skipped. Skipped pictures stay in place as `<!-- image -->`, and a section whose pictures are all skipped makes no call. If the classifier fails, pictures are sent unfiltered. Measured: on a photo-heavy NGO report, vision calls fell from 19 to 5 and cost by 77%; on 128 hand-labelled pictures from a statistics booklet, 63% were skipped and 5 of 33 data-bearing pictures were lost (small stat callouts and one photo-style pie chart); a chart-heavy FAO report was nearly unchanged (25 to 24 calls). Classification takes about 13 ms per picture after a one-off model load of about 7 s per process. Pass `picture_filter=None` to send every picture.

### Added

- `PictureFilter` (configurable `min_pixels`, `skip_classes`, `min_confidence`, `classifier`) and `DEFAULT_PICTURE_FILTER`.

## [0.2.3] - 2026-10-27

### Fixed

- Serialize markdown tables compactly: no alignment padding, cell whitespace runs collapsed, and dot leaders (`.....`) collapsed to ` … `. Docling padded every cell to the widest entry in its column, so a table-of-contents page read as a wide table blew the KNBS Economic Survey 2016 (first 50 pages) up to 23.7 million characters; it now converts to about 450,000. Non-table text is unchanged.

## [0.2.2] - 2026-10-22

### Fixed

- Flatten rich table cell refs when assembling multi-page documents so Docling no longer rejects scanned annexes with `Document hierarchy is inconsistent`.
- Detect image-backed PDFs and auto-enable full-page OCR so table and body text use the page image instead of a corrupt searchable overlay (for example `ACCIÓN` no longer becomes `ACC16N`).

### Changed

- Born-digital tables use `do_cell_matching=False`; scanned OCR paths keep matching and prefer OCR cells over PDF word cells.
- Optional slow annex regression test is skipped by default (`pytest -m slow`); pre-commit excludes `slow` tests.

## [0.2.1] - 2026-10-07

### Fixed

- Retry failed Docling conversion chunks with the PDFium backend, preserving page order and the existing extraction pipeline. Recoverable PDF rendering failures no longer abort the entire document; failures in both backends still raise an error.
- Add regression coverage for recovering only the failed page and surfacing unrecoverable conversion errors.

## [0.2.0] - 2026-10-06

Performance and memory release. Public `PdfExtractor`, `DoclingDocument`, page references, and non-mutating `summarize_images()` contracts stay compatible.

### Changed

- Lazy non-OCR converter construction with `initialize_pipeline(InputFormat.PDF)` on the worker’s first PDF; reuse across later jobs. Explicit OCR remains supported and is never initialized automatically.
- Default to one native conversion worker and CPU acceleration. Reuse the source stream across sequential conversion calls instead of opening a fresh full-PDF stream per page.
- Bounded page chunks (default one page) with bounded Docling stage queues, preserving physical page numbers, `max_pages`, reading order, tables, captions, and cross-page headings.
- Render each page once for figure crops; release native bitmaps and PIL images explicitly. Disable duplicate Docling picture raster generation, with an on-demand crop fallback.
- Bounded producer/consumer pipeline for visual summaries; release encoded payloads after use. Large sections are batched (ordered batches sharing section context).
- Collect garbage at document boundaries instead of after every page once resources are cleaned up.
- Markdown section slicing splits lines once, tracks chunk lengths incrementally, and indexes picture bounds by page.

### Added

- Internal web-scout text-only path that skips raster generation when visuals are unused and produces Markdown plus layout metadata incrementally.
- PDF admission limits before download, streamed downloads under the admitted budget, fewer byte copies, and skip of cancelled queued conversions.
- Efficiency regression tests, a local PDF benchmark script, and a performance report under `docs/`.

### Performance

- Full API warm conversion improved about 36% on the measured fixture; text-only warm path about 57% versus the prior image-bearing baseline. See [docs/performance.md](docs/performance.md).

## [0.1.0] - 2026-10-01

Initial package release.

### Added

- Newspaper-order reflow into one hierarchical `DoclingDocument` (page, then left-to-right column, then top to bottom), with headings as the tree and cross-page sections inserted after later pages are read.
- `PdfExtractor` worker pool over PDF bytes, per-call `do_ocr` (default off), and optional `max_pages`.
- Optional `summarize_images` with a caller-supplied vision model, grouped by parent heading.
- `to_markdown` with page banners, plus helpers for document title, page slices, low-text checks, and layout spans.
- Unit tests for reflow, extraction, summaries, and markdown; optional Gemini integration test when `GEMINI_API_KEY` is set.

[0.3.5]: https://github.com/RSO9192/pdf-extractor-ai/compare/v0.3.4...v0.3.5
[0.2.2]: https://github.com/RSO9192/pdf-extractor-ai/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/RSO9192/pdf-extractor-ai/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/RSO9192/pdf-extractor-ai/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/RSO9192/pdf-extractor-ai/releases/tag/v0.1.0
