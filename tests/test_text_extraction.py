from pathlib import Path
from unittest.mock import MagicMock, patch

import pymupdf
import pytest

from app.services.text_extraction import DocumentReadError, extract_text, run_ocr

PAGE_TEXT = "Repair estimate for vehicle KA01AB1234, total Rs 45,000"


def make_pdf(path: Path, page_texts: list[str]) -> Path:
    pdf = pymupdf.open()
    for text in page_texts:
        page = pdf.new_page()
        if text:
            page.insert_text((72, 72), text)
    pdf.save(path)
    pdf.close()
    return path


def test_text_pdf_uses_text_layer(tmp_path: Path) -> None:
    ocr = MagicMock()
    result = extract_text(make_pdf(tmp_path / "estimate.pdf", [PAGE_TEXT]), ocr=ocr)

    assert result.method == "pdf_text"
    assert PAGE_TEXT in result.text
    ocr.assert_not_called()


def test_scanned_pdf_falls_back_to_ocr(tmp_path: Path) -> None:
    ocr = MagicMock(return_value="OCR text from scanned page")
    result = extract_text(make_pdf(tmp_path / "scan.pdf", [""]), ocr=ocr)

    assert result.method == "ocr"
    assert result.text == "OCR text from scanned page"
    assert isinstance(ocr.call_args.args[0], bytes)


def test_mixed_pdf_combines_text_layer_and_ocr(tmp_path: Path) -> None:
    ocr = MagicMock(return_value="scanned page text")
    result = extract_text(make_pdf(tmp_path / "mixed.pdf", [PAGE_TEXT, ""]), ocr=ocr)

    assert result.method == "pdf_text+ocr"
    assert PAGE_TEXT in result.text and "scanned page text" in result.text


@pytest.mark.parametrize("suffix", [".png", ".jpg", ".JPEG"])
def test_image_uses_ocr(tmp_path: Path, suffix: str) -> None:
    image = tmp_path / f"bill{suffix}"
    image.write_bytes(b"image-bytes")
    ocr = MagicMock(return_value="Hospital bill total 12,000")

    result = extract_text(image, ocr=ocr)

    assert result.method == "ocr"
    assert result.text == "Hospital bill total 12,000"
    ocr.assert_called_once_with(b"image-bytes")


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DocumentReadError, match="File not found"):
        extract_text(tmp_path / "missing.pdf")


def test_unsupported_file_type(tmp_path: Path) -> None:
    document = tmp_path / "notes.docx"
    document.write_bytes(b"data")

    with pytest.raises(DocumentReadError, match="Unsupported file type '.docx'"):
        extract_text(document)


@pytest.mark.parametrize("content", [b"not a real pdf", b""])
def test_corrupt_pdf(tmp_path: Path, content: bytes) -> None:
    document = tmp_path / "broken.pdf"
    document.write_bytes(content)

    with pytest.raises(DocumentReadError, match="corrupt"):
        extract_text(document, ocr=MagicMock(return_value=""))


def test_no_text_extracted(tmp_path: Path) -> None:
    with pytest.raises(DocumentReadError, match="No text could be extracted"):
        extract_text(make_pdf(tmp_path / "blank.pdf", [""]), ocr=MagicMock(return_value="  "))


def test_ocr_failure_is_reported(tmp_path: Path) -> None:
    image = tmp_path / "photo.png"
    image.write_bytes(b"garbage")
    ocr = MagicMock(side_effect=DocumentReadError("OCR failed."))

    with pytest.raises(DocumentReadError, match="OCR failed"):
        extract_text(image, ocr=ocr)


def test_run_ocr_joins_lines() -> None:
    engine = MagicMock(return_value=([[None, "line one", 0.9], [None, "line two", 0.8]], None))
    with patch("app.services.text_extraction.get_ocr_engine", return_value=engine):
        assert run_ocr(b"image") == "line one\nline two"


def test_run_ocr_with_no_text_returns_empty() -> None:
    engine = MagicMock(return_value=(None, None))
    with patch("app.services.text_extraction.get_ocr_engine", return_value=engine):
        assert run_ocr(b"image") == ""


def test_run_ocr_engine_error() -> None:
    engine = MagicMock(side_effect=ValueError("cannot decode image"))
    with patch("app.services.text_extraction.get_ocr_engine", return_value=engine):
        with pytest.raises(DocumentReadError, match="OCR failed"):
            run_ocr(b"garbage")
