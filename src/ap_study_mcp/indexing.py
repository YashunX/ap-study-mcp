"""Catalog authoring helpers. OCR is never needed by the running MCP server."""
from __future__ import annotations

import re
import unicodedata


def heading_pages(ocr_pages: list[dict], overrides: dict[str, list[int]] | None = None,
                  count: int = 80) -> dict[int, int]:
    """Reject gaps, duplicates and joined body digits; only reviewed overrides fix them."""
    overrides = overrides or {}
    sequence: list[tuple[int, int]] = []
    pages = [page["page"] for page in ocr_pages]
    if pages != list(range(1, len(pages) + 1)):
        raise ValueError("OCRページが欠落・重複・並べ替えされています。")
    if not set(overrides).issubset({str(page) for page in pages}):
        raise ValueError("存在しないページへの補正です。")
    for page in ocr_pages:
        page_number = page["page"]
        if str(page_number) in overrides:
            sequence.extend((number, page_number) for number in overrides[str(page_number)])
            continue
        for line in sorted(page["lines"], key=lambda line: -line["y"]):
            text = unicodedata.normalize("NFKC", line["text"])
            # Older papers introduce each subject area with 問1から問49までは….
            if re.search(r"[問間]\s*\d+\s*から", text):
                continue
            match = re.match(r"^[・.\s]*[問間]{1,2}\s*(\d+)", text)
            if match:
                sequence.append((int(match[1]), page_number))
    numbers = [number for number, _ in sequence]
    if numbers != list(range(1, count + 1)):
        raise ValueError(f"全{count}問の連番が一致しません。原本を確認してください: {sequence}")
    return dict(sequence)


def inclusive_page_ranges(starts: dict[int, int], page_count: int) -> dict[str, list[int]]:
    """Include the next heading's page so continuation text is never clipped off."""
    if list(starts) != list(range(1, len(starts) + 1)):
        raise ValueError("問番号が連番ではありません。")
    values = list(starts.values())
    if values != sorted(values) or any(not 1 <= page <= page_count for page in values):
        raise ValueError("問題の開始ページが不正です。")
    return {str(number): list(range(start, starts.get(number + 1, page_count) + 1))
            for number, start in starts.items()}
