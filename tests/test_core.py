import hashlib
from pathlib import Path

import httpx
import pytest

from ap_study_mcp.core import catalog, download, normalize_year, parse_answers, parse_answer_text, resolve, validate_pdf, verified_answers


@pytest.mark.parametrize("value", ["2024", "令和6年", "令和６年度", "R6", "r6"])
def test_year_aliases(value):
    assert normalize_year(value) == 2024


@pytest.mark.parametrize("value", ["6", "元年", "R0", "平成32年", "../2024", "2024abc"])
def test_invalid_year(value):
    with pytest.raises(ValueError):
        normalize_year(value)


def test_unsupported_exam_never_falls_back():
    for args in [("2026", "秋期", "午前", 23), ("2024", "秋期", "午後", 1),
                 ("2020", "春期", "午前", 1), ("2011", "春期", "午前", 1),
                 ("2024", "秋期", "午前", 81), ("2024", "秋期", "午前", 0)]:
        with pytest.raises(ValueError):
            resolve(*args)


def test_catalog_covers_all_questions():
    exam = resolve("R6", "秋期", "午前", 23)
    assert set(exam["question_pages"]) == {str(n) for n in range(1, 81)}
    assert exam["question_pages"]["1"] == [4]
    assert exam["question_pages"]["23"] == [13]
    assert exam["question_pages"]["30"] == [17, 18]
    assert exam["question_pages"]["80"] == [38, 39, 40]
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


def test_old_answer_tables_without_category_and_split_digits():
    text = "問番号 正解 " + " ".join(f"問 {' '.join(str(n))} イ" for n in range(1, 81))
    answers = parse_answer_text(text, 80)
    assert answers[21] == "イ" and len(answers) == 80


def test_multiple_answers_are_not_silently_truncated():
    with pytest.raises(ValueError):
        parse_answer_text("問1 ア、イ", 1)


def test_reviewed_transcription_is_tied_to_source_and_validated(tmp_path, monkeypatch):
    import ap_study_mcp.core as core
    data = b"%PDF-image-only-fixture"
    path = tmp_path / "answers.pdf"
    path.write_bytes(data)
    class Page:
        def extract_text(self):
            return ""
    class Reader:
        pages = [Page()]
    monkeypatch.setattr(core, "PdfReader", lambda _: Reader())
    exam = {"question_count": 2, "documents": {"answers": {"sha256": hashlib.sha256(data).hexdigest()}},
            "answer_transcription": {"answers": ["ア", "ウ"], "verification": "reviewed"}}
    assert verified_answers(exam, path) == {1: "ア", 2: "ウ"}
    exam["answer_transcription"]["answers"] = ["ア"]
    with pytest.raises(ValueError):
        verified_answers(exam, path)
    exam["answer_transcription"]["answers"] = ["ア", "ウ"]
    path.write_bytes(b"%PDF-changed")
    with pytest.raises(ValueError):
        verified_answers(exam, path)


def test_special_and_october_exam_aliases():
    assert resolve("平成23年", "特別", "午前", 1)["id"] == "2011-special-am"
    assert resolve("令和2年", "10月", "午前", 1)["id"] == "2020-autumn-am"
    assert "平成31" in resolve("H31", "春期", "午前", 1)["title"]
    assert "令和元" in resolve("令和元年", "秋期", "午前", 1)["title"]


def test_all_published_morning_sessions_are_present():
    expected = {f"{y}-{season}-am" for y in range(2009, 2026) for season in ("spring", "autumn")}
    expected.remove("2020-spring-am")
    expected.remove("2011-spring-am")
    expected.add("2011-special-am")
    exams = catalog()
    assert {exam["id"] for exam in exams} == expected
    assert len(exams) == 33
    for exam in exams:
        assert set(exam["question_pages"]) == {str(n) for n in range(1, 81)}
        for n in range(1, 81):
            pages = exam["question_pages"][str(n)]
            assert pages == list(range(pages[0], pages[-1] + 1))
            assert 1 <= pages[0] <= pages[-1] <= exam["page_count"]
            if n < 80:
                assert pages[-1] == exam["question_pages"][str(n + 1)][0]
        for document in exam["documents"].values():
            assert document["url"].startswith("https://www.ipa.go.jp/")
            assert len(document["sha256"]) == 64


@pytest.mark.integration
def test_official_pdf_and_all_answers():
    from ap_study_mcp.core import question_data
    exam = resolve("2024", "秋期", "午前", 23)
    answers = parse_answers(download(exam["documents"]["answers"]), 80)
    assert len(answers) == 80
    assert [answers[n] for n in (1, 23, 30, 80)] == ["ウ", "ウ", "イ", "ウ"]
    metadata, images = question_data(exam, 23)
    assert metadata["pdf_pages"] == [13]
    assert "official_answer" not in metadata
    assert images[0].startswith(b"\x89PNG")


@pytest.mark.integration
@pytest.mark.parametrize("exam", catalog(), ids=lambda exam: exam["id"])
def test_every_exam_real_pdf_and_answer(exam):
    from ap_study_mcp.core import render_pages
    answers = verified_answers(exam, download(exam["documents"]["answers"]))
    assert set(answers) == set(range(1, 81))
    path = download(exam["documents"]["questions"])
    # Exercise source rendering for the beginning, middle and end of every exam.
    for question in (1, 23, 80):
        pages = exam["question_pages"][str(question)]
        images = render_pages(path, pages, exam["page_count"])
        assert len(images) == len(pages)
        assert all(image.startswith(b"\x89PNG") for image in images)
