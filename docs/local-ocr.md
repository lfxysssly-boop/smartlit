# Offline OCR for image-only PDFs

The default local parser (MarkItDown) reads text PDFs. Detection of a scanned
document does not run OCR automatically. An image-only PDF without usable text
is treated as a parsing failure, not fed to AI extraction as an empty paper.

To opt in, set `mineru.backend: markitdown` and `mineru.enable_ocr: true` in
the trusted configuration, or start the local service with
`SMARTLIT_MINERU_OCR=true`. Set `TESSDATA_PREFIX` to a directory containing
the trained-data files installed with Tesseract. Set
`SMARTLIT_OCR_LANGUAGE=eng` for English, or
`SMARTLIT_OCR_LANGUAGE=chi_sim+eng` if both language packs are installed.
Without an explicit language override, the configured parser's `ch` becomes
`chi_sim+eng` and `en` becomes `eng`. No model or data pack is downloaded
by SmartLit. Verify your language files before processing.

The opt-in uses the installed PyMuPDF/Tesseract OCR for PDF pages that have
raster content but no text layer. It does not treat blank pages as a source
of text. The original PDF is not edited. Results record `ocr_pages` and mark
the recognized text as `text_source: ocr`; those page numbers point to the
original physical PDF, even when the working copy was cropped or cleaned.
This is not layout reconstruction, recognition of a page with some existing
text and additional embedded images, or proof of accuracy on papers with
complex columns, equations, or poor scans.

For offline verification, point `SMARTLIT_TEST_OCR_TESSDATA` at your local
`eng.traineddata` directory and run:

```sh
python -m pytest --disable-socket --allow-unix-socket -q tests/test_local_pdf_ocr.py
```

The full positive case stops at a deterministic AI extraction response:
the synthetic image content, OCR, HTTP processing, original physical page
numbers, and Obsidian note are real; no language model or cloud parser is
called. With no test language-pack directory, that case will skip, while the
test for honest no-OCR failure and the missing-language test still run.
