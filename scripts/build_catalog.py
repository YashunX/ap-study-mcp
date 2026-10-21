"""Build catalogs only after OCR sequence and official answers pass validation."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

from ap_study_mcp.core import verified_answers
from ap_study_mcp.indexing import heading_pages, inclusive_page_ranges


def build(record, answer, ocr, review, workspace):
    stem = record["file"].removesuffix("_ap_am_qs.pdf")
    match = re.fullmatch(r"(\d{4})([rh])(\d+)(a|h|o|tokubetsu)", stem)
    if not match:
        raise ValueError(f"Unknown filename: {stem}")
    year, era, era_year, term = match.groups()
    season = {"a": "autumn", "h": "spring", "o": "autumn", "tokubetsu": "special"}[term]
    label = {"a": "秋期", "h": "春期", "o": "10月", "tokubetsu": "特別"}[term]
    era_label = "令和" if era == "r" else "平成"
    year_label = "元" if era == "r" and int(era_year) == 1 else str(int(era_year))
    if ocr["source_sha256"] != record["sha256"]:
        raise ValueError("OCRと原本のハッシュが一致しません。")
    if review and review.get("questions_sha256") != record["sha256"]:
        raise ValueError("補正はレビュー時の原本にのみ適用できます。")
    if "answer_transcription" in review and review.get("answers_sha256") != answer["sha256"]:
        raise ValueError("解答の書き起こしと原本のハッシュが一致しません。")
    starts = heading_pages(ocr["pages"], review.get("page_overrides", {}))
    if len(ocr["pages"]) != record["pages"]:
        raise ValueError("OCRとPDFのページ数が一致しません。")
    for document in (record, answer):
        if hashlib.sha256((workspace / document["file"]).read_bytes()).hexdigest() != document["sha256"]:
            raise ValueError("収集時の原本と一致しません。")
    result = {
        "id": f"{year}-{season}-am", "year": int(year), "season": season, "section": "am",
        "title": f"{era_label}{year_label}年度 {label} 応用情報技術者試験 午前",
        "source_page": record["source_page"], "question_count": 80, "page_count": record["pages"],
        "question_pages": inclusive_page_ranges(starts, record["pages"]),
        "verification": {
            "method": "macOS Visionで問番号を検出。全80問の連番・重複・欠落を検査。OCR例外は原本画像と照合して補正。",
            "date": str(date.today()), "reviewed_page_overrides": review.get("page_overrides", {}),
            "page_range_policy": "開始ページから次問の開始ページまで含める。問80は冊子末尾まで含める。",
        },
        "documents": {kind: {key: item[key] for key in ("url", "sha256")}
                      for kind, item in (("questions", record), ("answers", answer))},
    }
    if "answer_transcription" in review:
        result["answer_transcription"] = review["answer_transcription"]
    verified_answers(result, workspace / answer["file"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="Review staging directory, not the live catalog")
    parser.add_argument("--reviews", type=Path, default=Path(__file__).with_name("catalog_reviews.json"))
    args = parser.parse_args()
    records = json.loads((args.workspace / "inventory.json").read_text())
    by_name = {record["file"]: record for record in records}
    reviews = json.loads(args.reviews.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        raise ValueError("古いカタログが混ざらないよう、空の出力先を指定してください。")
    failures = []
    for record in records:
        if not record["file"].endswith("_qs.pdf"):
            continue
        try:
            answer = by_name[record["file"].replace("_qs.pdf", "_ans.pdf")]
            ocr = json.loads((args.workspace / "ocr" / record["file"].replace(".pdf", ".json")).read_text())
            result = build(record, answer, ocr, reviews.get(record["file"], {}), args.workspace)
            (args.output / (result["id"] + ".json")).write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"PASS {result['id']}")
        except (ValueError, KeyError, OSError) as exc:
            failures.append(record["file"])
            print(f"FAIL {record['file']}: {exc}")
    if failures:
        raise SystemExit(f"未検証 {len(failures)} 回。生成物はステージングのみ。失敗回は公開しません。")


if __name__ == "__main__":
    main()
