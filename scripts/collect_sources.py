"""Fetch only linked IPA AP morning PDFs. Usage: python scripts/collect_sources.py work/catalog"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

import httpx
from pypdf import PdfReader

BASE = "https://www.ipa.go.jp/shiken/mondai-kaiotu/"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def links(html, base):
    parser = Links()
    parser.feed(html)
    return sorted({urljoin(base, href) for href in parser.links})


def fetch(client, url):
    if urlsplit(url).netloc != "www.ipa.go.jp" or urlsplit(url).scheme != "https":
        raise ValueError(f"IPA以外のURL: {url}")
    response = client.get(url)
    response.raise_for_status()
    return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    args.workspace.mkdir(parents=True, exist_ok=True)
    inventory = []
    with httpx.Client(timeout=60, follow_redirects=False) as client:
        years = [url for url in links(fetch(client, BASE).text, BASE)
                 if re.search(r"/20\d{2}[rh]\d+\.html$", url)]
        if not years:
            raise ValueError("年度ページを取得できませんでした。")
        for url in years:
            html = fetch(client, url).text
            (args.workspace / url.rsplit("/", 1)[1]).write_text(html, encoding="utf-8")
            for pdf_url in links(html, url):
                if not re.search(r"ap_am_(qs|ans)\.pdf$", pdf_url):
                    continue
                path = args.workspace / pdf_url.rsplit("/", 1)[1]
                if not path.exists():
                    data = fetch(client, pdf_url).content
                    if not data.startswith(b"%PDF-"):
                        raise ValueError(f"PDFではありません: {pdf_url}")
                    path.write_bytes(data)
                data = path.read_bytes()
                inventory.append({"file": path.name, "url": pdf_url, "source_page": url,
                                  "sha256": hashlib.sha256(data).hexdigest(),
                                  "pages": len(PdfReader(path).pages)})
            print(url, flush=True)
    (args.workspace / "inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
