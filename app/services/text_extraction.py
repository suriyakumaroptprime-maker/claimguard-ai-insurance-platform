"""Text extraction for claim documents: PDF text layer with OCR fallback."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pymupdf
from rapidocr_onnxruntime import RapidOCR

PDF_SUFFIX = ".pdf"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
MIN_PAGE_TEXT_CHARS = 20  # below this, a PDF page is treated as scanned
OCR_RENDER_DPI = 300

OcrFunction = Callable[[bytes], str]


class DocumentReadError(Exception):
    """Document is missing, corrupt, unsupported, or has no readable text."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    method: str  # "pdf_text", "ocr" or "pdf_text+ocr"


@cache
def get_ocr_engine() -> RapidOCR:
    return RapidOCR()


def run_ocr(image: bytes) -> str:
    try:
        lines, _ = get_ocr_engine()(image)
    except Exception as error:  # RapidOCR raises varied errors for unreadable images
        raise DocumentReadError("OCR failed.") from error
    return "\n".join(line[1] for line in lines or [])


def extract_text(path: Path, ocr: OcrFunction = run_ocr) -> ExtractedText:
    if not path.is_file():
        raise DocumentReadError("File not found.")

    suffix = path.suffix.lower()
    if suffix == PDF_SUFFIX:
        result = extract_pdf_text(path, ocr)
    elif suffix in IMAGE_SUFFIXES:
        result = ExtractedText(text=ocr(path.read_bytes()), method="ocr")
    else:
        raise DocumentReadError(f"Unsupported file type '{suffix}'.")

    if not result.text.strip():
        raise DocumentReadError("No text could be extracted.")
    return result


def extract_pdf_text(path: Path, ocr: OcrFunction) -> ExtractedText:
    page_texts: list[str] = []
    used_text_layer = False
    used_ocr = False

    try:
        with pymupdf.open(path) as pdf:
            for page in pdf:
                text = page.get_text().strip()
                if len(text) >= MIN_PAGE_TEXT_CHARS:
                    used_text_layer = True
                else:
                    text = ocr(page.get_pixmap(dpi=OCR_RENDER_DPI).tobytes("png"))
                    used_ocr = True
                page_texts.append(text)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise DocumentReadError("PDF is corrupt or unreadable.") from error

    return ExtractedText(
        text="\n\n".join(page_texts),
        method=extraction_method(used_text_layer, used_ocr),
    )


def extraction_method(used_text_layer: bool, used_ocr: bool) -> str:
    if used_text_layer and used_ocr:
        return "pdf_text+ocr"
    return "ocr" if used_ocr else "pdf_text"
