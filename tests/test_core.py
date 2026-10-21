import hashlib
from pathlib import Path

import httpx
import pytest

from ap_study_mcp.core import catalog, download, normalize_year, parse_answers, resolve, validate_pdf


@pytest.mark.parametrize("value", ["2024", "令和6年", "令和６年度", "R6", "r6"])
def test_year_aliases(value):
    assert normalize_year(value) == 2024


@pytest.mark.parametrize("value", ["6", "元年", "R0", "平成32年", "../2024", "2024abc"])
def test_invalid_year(value):
    with pytest.raises(ValueError):
        normalize_year(value)


def test_unsupported_exam_never_falls_back():
    for args in [("2023", "秋期", "午前", 23), ("2024", "秋期", "午後", 1),
                 ("2024", "秋期", "午前", 81), ("2024", "秋期", "午前", 0)]:
        with pytest.raises(ValueError):
            resolve(*args)


def test_catalog_covers_all_questions():
    exam = resolve("R6", "秋期", "午前", 23)
    assert set(exam["question_pages"]) == {str(n) for n in range(1, 81)}
    assert exam["question_pages"]["1"] == [4]
    assert exam["question_pages"]["23"] == [13]
    assert exam["question_pages"]["30"] == [17]
    assert exam["question_pages"]["80"] == [38]
    assert all(1 <= page <= exam["page_count"] for pages in exam["question_pages"].values() for page in pages)


def test_download_checks_hash_and_uses_cache(tmp_path, monkeypatch):
    data = b"%PDF-test"
    spec = {"url": "https://www.ipa.go.jp/test.pdf", "sha256": hashlib.sha256(data).hexdigest()}
    calls = []

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def raise_for_status(self):
            pass
        def iter_bytes(self):
            calls.append(1)
            yield data

    monkeypatch.setattr(httpx, "stream", lambda *a, **kw: Response())
    path = download(spec, tmp_path)
    assert download(spec, tmp_path) == path
    assert len(calls) == 1
    path.write_bytes(b"%PDF-corrupt")
    with pytest.raises(ValueError, match="原本"):
        download(spec, tmp_path)
    path.unlink()
    with pytest.raises(ValueError):
        download({**spec, "sha256": "0" * 64}, tmp_path)
    assert not list(tmp_path.iterdir())


def test_reject_non_ipa_and_html(tmp_path):
    with pytest.raises(ValueError):
        download({"url": "https://example.com/test.pdf", "sha256": "0" * 64}, tmp_path)
    with pytest.raises(ValueError):
        validate_pdf(b"<html>error</html>", "0" * 64)


def test_answer_parser_rejects_incomplete_or_duplicate(monkeypatch):
    import ap_study_mcp.core as core
    class Page:
        def extract_text(self):
            return "問1 ア T\n問1 イ T"
    class Reader:
        pages = [Page()]
    monkeypatch.setattr(core, "PdfReader", lambda _: Reader())
    with pytest.raises(ValueError):
        parse_answers(Path("unused"), 2)


@pytest.mark.integration
def test_official_pdf_and_all_answers():
    from ap_study_mcp.core import question_data
    exam = catalog()[0]
    answers = parse_answers(download(exam["documents"]["answers"]), 80)
    assert len(answers) == 80
    assert [answers[n] for n in (1, 23, 30, 80)] == ["ウ", "ウ", "イ", "ウ"]
    metadata, images = question_data(exam, 23)
    assert metadata["pdf_pages"] == [13]
    assert "official_answer" not in metadata
    assert images[0].startswith(b"\x89PNG")
