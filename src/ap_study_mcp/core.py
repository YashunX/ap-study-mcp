from __future__ import annotations

import hashlib
from importlib.resources import files
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
import unicodedata
from urllib.parse import urlsplit

import httpx
from pypdf import PdfReader
import pypdfium2 as pdfium

# PDFium is not thread safe; FastMCP may run synchronous tools on worker threads.
PDF_LOCK = RLock()
MAX_PDF_BYTES = 30 * 1024 * 1024


def normalize_year(value: str) -> int:
    text = unicodedata.normalize("NFKC", str(value)).strip()
    match = re.fullmatch(r"(令和|平成|[RrHh])?\s*(元|\d+)(?:年度|年)?", text)
    if not match:
        raise ValueError("年度は2024、令和6年、R6などで指定してください。")
    era, number = match.groups()
    if number == "元" and not era:
        raise ValueError("元年には元号が必要です。")
    year = 1 if number == "元" else int(number)
    if era:
        if year < 1 or (era in ("平成", "H", "h") and year > 31):
            raise ValueError("元号の年数が不正です。")
        year += 2018 if era in ("令和", "R", "r") else 1988
    if not 2009 <= year <= 2100:
        raise ValueError("西暦4桁または元号付き年度を指定してください。")
    return year


def catalog() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(
        files("ap_study_mcp").joinpath("catalog").iterdir(), key=lambda p: p.name
    ) if p.name.endswith(".json")]


def resolve(year: str, season: str, section: str, question: int) -> dict:
    year_number = normalize_year(year)
    season = {"秋": "autumn", "秋期": "autumn", "春": "spring", "春期": "spring",
              "特別": "special", "特別試験": "special", "10月": "autumn"}.get(season, season)
    section = {"午前": "am", "午後": "pm"}.get(section, section)
    if season not in ("spring", "autumn", "special") or section not in ("am", "pm"):
        raise ValueError("期は春期/秋期/特別、区分は午前/午後で指定してください。")
    for exam in catalog():
        if (exam["year"], exam["season"], exam["section"]) == (year_number, season, section):
            if type(question) is not int or not 1 <= question <= exam["question_count"]:
                raise ValueError(f"問番号は1〜{exam['question_count']}です。")
            return exam
    raise ValueError("未対応の試験回です。list_examsで対応範囲を確認してください。別年度で代用しないでください。")


def cache_dir() -> Path:
    override = os.environ.get("AP_STUDY_CACHE_DIR")
    if override:
        return Path(override).expanduser().resolve()
    base = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    return base / "ap-study-mcp"


def validate_pdf(data: bytes, expected_hash: str) -> None:
    if not data.startswith(b"%PDF-"):
        raise ValueError("取得したファイルがPDFではありません。")
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError("PDFが検証済み原本と異なります。カタログの再検証が必要です。")


def download(document: dict, root: Path | None = None) -> Path:
    url = document["url"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "www.ipa.go.jp":
        raise ValueError("IPA公式HTTPS URLのみ取得できます。")
    root = cache_dir() if root is None else root
    root.mkdir(parents=True, exist_ok=True)
    target = root / (document["sha256"] + ".pdf")
    if target.exists():
        validate_pdf(target.read_bytes(), document["sha256"])
        return target
    try:
        with httpx.stream("GET", url, timeout=30, follow_redirects=False,
                          headers={"User-Agent": "ap-study-mcp/0.1 (personal study)"}) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > MAX_PDF_BYTES:
                    raise ValueError("PDFが取得サイズの上限を超えました。")
    except httpx.HTTPError as exc:
        raise ValueError("IPAのPDFを取得できませんでした。接続状況を確認して再試行してください。") from exc
    validate_pdf(data, document["sha256"])
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def render_pages(path: Path, pages: list[int], expected_pages: int) -> list[bytes]:
    result = []
    with PDF_LOCK, pdfium.PdfDocument(path) as document:
        if len(document) != expected_pages:
            raise ValueError("PDFのページ数がカタログと一致しません。")
        for number in pages:
            if not 1 <= number <= len(document):
                raise ValueError("カタログのページ番号が不正です。")
            page = document[number - 1]
            bitmap = page.render(scale=2.0)
            try:
                buffer = BytesIO()
                bitmap.to_pil().save(buffer, format="PNG")
                result.append(buffer.getvalue())
            finally:
                bitmap.close()
                page.close()
    return result


def parse_answer_text(text: str, count: int) -> dict[int, str]:
    text = unicodedata.normalize("NFKC", text)
    # Older answer tables lack the T/M/S column and can split digits: 問2 1 ウ.
    pairs = re.findall(r"問\s*(\d(?:\s*\d)*)\s*([アイウエ])(?=\s*(?:[TMS](?:\s|$)|問|$))", text)
    answers = {int(re.sub(r"\s", "", number)): answer for number, answer in pairs}
    if len(pairs) != count or set(answers) != set(range(1, count + 1)):
        raise ValueError("公式解答の全問を一意に抽出できませんでした。推測せず原本を確認してください。")
    return answers


def parse_answers(path: Path, count: int) -> dict[int, str]:
    return parse_answer_text("\n".join(p.extract_text() for p in PdfReader(path).pages), count)


def verified_answers(exam: dict, path: Path) -> dict[int, str]:
    """Use a reviewed transcription only for explicitly catalogued image-only PDFs."""
    if "answer_transcription" not in exam:
        return parse_answers(path, exam["question_count"])
    validate_pdf(path.read_bytes(), exam["documents"]["answers"]["sha256"])
    if any(p.extract_text().strip() for p in PdfReader(path).pages):
        raise ValueError("解答の書き起こしは画像のみの検証済みPDFに限ります。")
    transcription = exam["answer_transcription"]
    values = transcription["answers"]
    if len(values) != exam["question_count"] or any(a not in ("ア", "イ", "ウ", "エ") for a in values):
        raise ValueError("公式解答の書き起こしに欠落または不正な値があります。")
    if not transcription.get("verification"):
        raise ValueError("公式解答の書き起こしに検証記録がありません。")
    return dict(enumerate(values, start=1))


def question_data(exam: dict, question: int) -> tuple[dict, list[bytes]]:
    pages = exam["question_pages"][str(question)]
    path = download(exam["documents"]["questions"])
    return {
        "exam_id": exam["id"], "question": question,
        "source": f"出典：IPA {exam['title']} 問{question}",
        "pdf_url": exam["documents"]["questions"]["url"],
        "pdf_pages": pages,
        "note": "原本のページ画像です。同じページの他の問を含む場合があります。指定された問番号だけを参照してください。文字が判別できない場合は推測しないでください。正答は含めていません。",
    }, render_pages(path, pages, exam["page_count"])


def answer_data(exam: dict, question: int) -> dict:
    path = download(exam["documents"]["answers"])
    answers = verified_answers(exam, path)
    return {"exam_id": exam["id"], "question": question, "official_answer": answers[question],
            "source": f"出典：IPA {exam['title']} 解答例 問{question}",
            "pdf_url": exam["documents"]["answers"]["url"],
            "note": "これは公式の正答です。チャットで生成する解説はIPA公式解説ではありません。"}
