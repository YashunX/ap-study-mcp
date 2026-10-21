import pytest

from ap_study_mcp.indexing import heading_pages, inclusive_page_ranges


def page(number, *texts):
    return {"page": number, "lines": [{"text": text, "y": 1 - i / 10} for i, text in enumerate(texts)]}


def test_heading_detection_skips_section_headers_and_reads_order():
    data = [page(1, "表紙"), page(2, "問1から問49までは…", "問１ 説明", "・問2 説明"),
            page(3, "問間3 説明")]
    assert heading_pages(data, count=3) == {1: 2, 2: 2, 3: 3}


@pytest.mark.parametrize("texts", [("問1", "問3"), ("問1", "問1"), ("問2", "問1"), ("問12進数", "問2")])
def test_missing_duplicate_reordered_or_joined_digits_fail_closed(texts):
    with pytest.raises(ValueError):
        heading_pages([page(1, *texts)], count=2)


def test_reviewed_page_override_and_missing_ocr_page():
    assert heading_pages([page(1, "問12進数", "問2")], {"1": [1, 2]}, count=2) == {1: 1, 2: 1}
    with pytest.raises(ValueError):
        heading_pages([page(2, "問1")], count=1)
    with pytest.raises(ValueError):
        heading_pages([page(1, "問1")], {"2": [1]}, count=1)


def test_continuation_page_is_included():
    assert inclusive_page_ranges({1: 3, 2: 5, 3: 5}, 7) == {
        "1": [3, 4, 5], "2": [5], "3": [5, 6, 7]}
    with pytest.raises(ValueError):
        inclusive_page_ranges({1: 5, 2: 3}, 6)
