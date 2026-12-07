#!/usr/bin/env python3
"""네이버 블로그(bbs1113) 새 글을 시공 사례 목록에 자동으로 추가한다.

- RSS에서 글 목록을 읽는다.
- cases.html 목록에 없는 글만 맨 위에 추가한다 (이미 있는 글은 건드리지 않음).
- 첫 화면(index.html)의 '최근 시공 사례' 8개를 cases.html 목록 위 8개로 맞춘다.
- 건수 표시(N건)와 sitemap.xml 날짜를 고친다.
- 새 글이 없으면 아무 파일도 바꾸지 않는다.
"""
import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

BLOG_ID = "bbs1113"
RSS_URL = f"https://rss.blog.naver.com/{BLOG_ID}.xml"
ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
HOME_COUNT = 8  # 첫 화면에 보여 줄 글 수

# 제목에 들어 있는 말로 분류한다 (위에서부터 먼저 맞는 것)
RULES = [
    ("변기·소변기", r"변기"),
    ("수도꼭지", r"수도꼭지|수전|샤워기|싱크대\s*꼭지"),
    ("배관·맨홀공사", r"배관\s*공사|하수도\s*공사|배관\s*파손|하수배관"),
    ("하수구막힘·고압세척", r"막힘|막혀|막혔|고압세척|역류|하수구|뚫"),
    ("세면대", r"세면대"),
    ("온수기", r"온수기|보일러"),
    ("누수·배관", r"누수|물\s*새|계량기"),
    ("배관·맨홀공사", r"배관|맨홀|오수관|우수관|정화조"),
    ("문·창호", r"창문|창호|도어|방화문|현관문|\b문\b"),
    ("배관·맨홀공사", r"공사|원상복구|철거|설치"),
]


def classify(title, rss_cat):
    for name, pat in RULES:
        if re.search(pat, title):
            return name
    return (rss_cat or "설비 수리").strip()


def fetch_rss():
    req = urllib.request.Request(RSS_URL, headers={"User-Agent": "Mozilla/5.0 (bokdoen.github.io updater)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse_items(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        m = re.search(r"/(\d{9,})", link) or re.search(r"logNo=(\d+)", link)
        if not m:
            continue
        title = re.sub(r"\s+", " ", (it.findtext("title") or "").strip())
        cat = (it.findtext("category") or "").strip()
        try:
            d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
        except Exception:
            d = datetime.now(KST)
        if title:
            items.append({"id": m.group(1), "title": title, "cat": cat, "date": d})
    return items


def li(item):
    d = item["date"]
    return (
        f'<li><a href="https://blog.naver.com/{BLOG_ID}/{item["id"]}" target="_blank" rel="noopener">'
        f'<span class="cat">{html.escape(classify(item["title"], item["cat"]))}</span>'
        f'<span class="tt">{html.escape(item["title"])}</span>'
        f'<time datetime="{d:%Y-%m-%d}">{d:%Y.%m.%d}</time></a></li>'
    )


UL_RE = re.compile(r'(<ul class="cases">)(.*?)(</ul>)', re.S)
LI_RE = re.compile(r"<li>.*?</li>", re.S)


def main():
    items = parse_items(fetch_rss())
    print(f"RSS 글 {len(items)}개 읽음")
    cases_p = ROOT / "cases.html"
    cases = cases_p.read_text(encoding="utf-8")
    # 목록에 있는 글 + 자세히 보는 사례 페이지(cases/)로 따로 만든 글은 건너뜀
    have = set(re.findall(rf"blog\.naver\.com/{BLOG_ID}/(\d+)", cases))
    for f in (ROOT / "cases").glob("*.html"):
        have |= set(re.findall(rf"blog\.naver\.com/{BLOG_ID}/(\d+)", f.read_text(encoding="utf-8")))
    new = sorted([i for i in items if i["id"] not in have], key=lambda i: i["date"], reverse=True)
    if not new:
        print("새 글 없음 — 바꾼 파일 없음")
        return 0
    for i in new:
        print("추가:", i["date"].strftime("%Y.%m.%d"), i["title"])

    # 1) 시공 사례 페이지: 목록 맨 위에 추가
    m = UL_RE.search(cases)
    if not m:
        sys.exit("cases.html에서 목록을 찾지 못함")
    # 새 글과 기존 글을 합쳐 날짜 최신순으로 정렬
    allli = [li(i) for i in new] + LI_RE.findall(m.group(2))
    allli.sort(key=lambda x: re.search(r'datetime="([\d-]+)"', x).group(1), reverse=True)
    body = "\n".join(allli)
    cases = cases[: m.start()] + m.group(1) + body + m.group(3) + cases[m.end():]
    cases, n1 = re.subn(r"실제 작업 현장 (\d+)건", lambda x: f"실제 작업 현장 {int(x.group(1)) + len(new)}건", cases)
    cases_p.write_text(cases, encoding="utf-8")
    total = int(re.search(r"실제 작업 현장 (\d+)건", cases).group(1)) if n1 else None

    # 2) 첫 화면: 최근 글 8개를 시공 사례 목록 위 8개로 맞춤
    top = LI_RE.findall(UL_RE.search(cases).group(2))[:HOME_COUNT]
    index_p = ROOT / "index.html"
    index = index_p.read_text(encoding="utf-8")
    mi = UL_RE.search(index)
    if mi:
        index = index[: mi.start()] + mi.group(1) + "\n".join(top) + mi.group(3) + index[mi.end():]
    if total:
        index = re.sub(r"시공 사례 \d+건 전체 보기", f"시공 사례 {total}건 전체 보기", index)
    index_p.write_text(index, encoding="utf-8")

    # 3) 사이트맵 날짜
    sm_p = ROOT / "sitemap.xml"
    if sm_p.exists():
        today = datetime.now(KST).strftime("%Y-%m-%d")
        sm = sm_p.read_text(encoding="utf-8")
        for loc in ("https://bokdoen.github.io/", "https://bokdoen.github.io/cases.html"):
            sm = re.sub(rf"(<loc>{re.escape(loc)}</loc><lastmod>)[^<]*", rf"\g<1>{today}", sm)
        sm_p.write_text(sm, encoding="utf-8")
    print(f"새 글 {len(new)}개 추가 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
