"""정책브리핑 보도자료 수집·서술 카드·재색인(P4-S7, AC-9·25) — 공공누리 제1유형만.

정본: sdd/01_planning/04_data/source_assessment.md(판정), services/common/sources.py(admit — 기본 거부).
- 페이지 구조(실측): 제목 div.view_title > h1 · 발행일 div.info > span(YYYY.MM.DD) · 본문 div.view_cont · 공공누리 표시.
  실제 페이지의 본문은 문서 뷰어 iframe 이라 운영 수집에서는 본문을 한 번 더 받아야 한다
  (웹크롤링에이전트 crawler/detail.py·attachments.py 방식 이식 — 남은 일). 이 모듈은 본문 HTML 을 받은 뒤부터 맡는다.
- 문서마다 공공누리 유형을 판독하고 admit("korea_kr_press") 로 판정한다. 거부는 사유와 함께 감사 이벤트로 남긴다.
- 문의처 줄은 빼고, 남은 본문의 PII(전화·이메일·주민번호)는 가린다(GR-03 규칙 재사용).
- 서술 카드(PPT 34장): 문장 단위로 300~500자, 앞뒤 1문장 겹침, 제목·발행일·출처·공공누리 표시 포함.
- 변경 감지: 본문 해시가 같으면 다시 만들지 않고, 바뀌면 그 문서의 카드만 바꾼다. 확인 주기 24 h(AC-25).
카드 문장의 숫자는 설명용이다. 답변 숫자로 쓰지 않는다(ADR-104).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

from services.common import sources
from services.guard.guard import mask_pii
from services.rag.cards import Card

SOURCE_ID = "korea_kr_press"
LICENSE = "KOGL-1(출처표시)"
CHUNK_MIN, CHUNK_MAX = 300, 500
RECHECK = dt.timedelta(hours=24)
_SENT = re.compile(r"(?<=[.!?。])\s+")


class _PageParser(HTMLParser):
    """제목(view_title h1)·발행일(info span)·본문(view_cont 단락)을 뽑는 작은 파서. script·style 은 버린다."""

    def __init__(self) -> None:
        """상태 초기화."""
        super().__init__()
        self.title, self.date, self.paras = "", "", []
        self._stack: list[str] = []
        self._in_h1 = self._in_info_span = self._skip = False
        self._cont_depth = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        """구역 진입을 추적한다."""
        cls = dict(attrs).get("class", "") or ""
        if tag in ("script", "style"):
            self._skip = True
        if self._cont_depth:
            self._cont_depth += tag == "div"
        elif tag == "div" and "view_cont" in cls.split():
            self._cont_depth = 1
        if tag == "h1" and "view_title" in self._stack:
            self._in_h1 = True
        if tag == "span" and "info" in self._stack and not self.date:
            self._in_info_span = True
        self._stack.append(cls if tag == "div" else tag)

    def handle_endtag(self, tag):
        """구역 이탈·단락 마감."""
        if tag in ("script", "style"):
            self._skip = False
        if tag == "h1":
            self._in_h1 = False
        if tag == "span":
            self._in_info_span = False
        if tag == "p" and self._cont_depth and self._buf:
            self.paras.append(" ".join("".join(self._buf).split()))
            self._buf = []
        if tag == "div" and self._cont_depth:
            self._cont_depth -= 1
        if self._stack:
            self._stack.pop()

    def handle_data(self, data):
        """구역별 글자를 모은다."""
        if self._skip:
            return
        if self._in_h1:
            self.title += data
        elif self._in_info_span:
            self.date += data
        elif self._cont_depth:
            self._buf.append(data)


@dataclass
class PressDoc:
    """보도자료 1건."""

    doc_id: str
    url: str
    title: str
    published: str
    body: str
    kogl_type: int | None


def parse_press_html(html: str, url: str) -> PressDoc:
    """보도자료 HTML 을 PressDoc 으로 바꾼다(공공누리 유형 판독 포함)."""
    p = _PageParser()
    p.feed(html)
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", p.date)
    published = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    doc_id = (parse_qs(urlparse(url).query).get("newsId") or [url])[0]
    return PressDoc(doc_id, url, " ".join(p.title.split()), published, "\n".join(p.paras),
                    sources.detect_kogl_type(html))


def split_sentences(text: str) -> list[str]:
    """문장으로 나눈다(마침표·물음표·느낌표 뒤 공백 기준)."""
    out: list[str] = []
    for para in text.split("\n"):
        out += [s.strip() for s in _SENT.split(para) if s.strip()]
    return out


def chunk_sentences(sentences: list[str]) -> list[str]:
    """문장을 300~500자 덩어리로 묶는다. 다음 덩어리는 앞 덩어리의 마지막 문장으로 시작한다(1문장 겹침)."""
    chunks, i, n = [], 0, len(sentences)
    while i < n:
        j, size = i, 0
        while j < n and (size < CHUNK_MIN or size + 1 + len(sentences[j]) <= CHUNK_MAX):
            if size and size + 1 + len(sentences[j]) > CHUNK_MAX:
                break
            size += (1 if size else 0) + len(sentences[j])
            j += 1
        if j == i:                                   # 한 문장이 500자를 넘으면 잘라 넣는다
            chunks.append(sentences[i][:CHUNK_MAX])
            i += 1
            continue
        chunks.append(" ".join(sentences[i:j]))
        if j >= n:
            break
        i = j - 1 if j - 1 > i else j               # 1문장 겹침(진행이 멈추지 않게)
    return chunks


def build_cards(doc: PressDoc, fetched: dt.date) -> list[Card]:
    """문의처 줄 제거 → PII 마스킹 → 300~500자 덩어리 → 서술 카드."""
    body, _ = mask_pii("\n".join(l for l in doc.body.split("\n") if not l.strip().startswith(("문의", "담당"))))
    cards = []
    for n, chunk in enumerate(chunk_sentences(split_sentences(body)), start=1):
        text = f"{doc.title} ({doc.published}) {chunk} 출처: 정책브리핑(www.korea.kr), 공공누리 제1유형"
        cards.append(Card(card_id=f"press:{doc.doc_id}:{n}", text=text, source=SOURCE_ID, doc_type="press",
                          region_code="00", period=doc.published[:7].replace("-", ""),
                          fetched_at=fetched.isoformat(), license=LICENSE,
                          extra={"doc_id": doc.doc_id, "title": doc.title, "published": doc.published,
                                 "url": doc.url, "chunk": chunk, "kogl_type": doc.kogl_type}))
    return cards


@dataclass
class PressSyncReport:
    """동기화 결과(문서 ID 목록)."""

    indexed: list[str] = field(default_factory=list)
    reindexed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)


class PressIndex:
    """보도자료 카드 저장소: 해시로 변경을 감지하고, 거부는 감사 이벤트로 남긴다."""

    def __init__(self) -> None:
        """빈 색인."""
        self.docs: dict[str, dict] = {}
        self.audit: list[dict] = []

    def sync(self, pages: list[tuple[str, str]], now: dt.datetime) -> PressSyncReport:
        """(URL, HTML) 목록을 반영한다. 새 문서는 색인, 바뀐 문서는 재색인, 같은 문서는 확인 시각만 갱신."""
        report = PressSyncReport()
        for url, html in pages:
            doc = parse_press_html(html, url)
            decision = sources.admit(SOURCE_ID, url=url, kogl_type=doc.kogl_type)
            if not decision.allowed:
                report.rejected.append((doc.doc_id, decision.reason))
                self.audit.append({"at": now.isoformat(), "doc_id": doc.doc_id, "url": url, "reason": decision.reason})
                self.docs.pop(doc.doc_id, None)                 # 유형이 바뀌어 거부되면 기존 카드도 내린다
                continue
            digest = hashlib.sha256(f"{doc.title}\n{doc.published}\n{doc.body}".encode("utf-8")).hexdigest()
            old = self.docs.get(doc.doc_id)
            if old and old["hash"] == digest:
                old["checked_at"] = now
                report.unchanged.append(doc.doc_id)
                continue
            self.docs[doc.doc_id] = {"hash": digest, "cards": build_cards(doc, now.date()),
                                     "indexed_at": now, "checked_at": now}
            (report.reindexed if old else report.indexed).append(doc.doc_id)
        return report

    def cards(self) -> list[Card]:
        """현재 색인된 모든 서술 카드(문서 ID 순)."""
        return [c for doc_id in sorted(self.docs) for c in self.docs[doc_id]["cards"]]

    def staleness(self, now: dt.datetime) -> dt.timedelta:
        """가장 오래 확인하지 않은 문서의 경과 시간 — 일 1회 동기화면 24 h 이하(AC-25)."""
        return max((now - d["checked_at"] for d in self.docs.values()), default=dt.timedelta(0))

    def overdue(self, now: dt.datetime) -> list[str]:
        """24 h 넘게 확인하지 않은 문서 ID(재수집 대상)."""
        return sorted(k for k, d in self.docs.items() if now - d["checked_at"] > RECHECK)


def load_fixture_pages(folder, base: str = "https://www.korea.kr/briefing/pressReleaseView.do?newsId=") -> list[tuple[str, str]]:
    """시험용 가상 보도자료 픽스처를 (URL, HTML) 목록으로 읽는다(로컬 시연용, README 의 newsId 순서)."""
    from pathlib import Path
    names = ["press_kogl1_jeonse.html", "press_kogl1_dsr.html", "press_kogl4_sample.html", "press_nomark_sample.html"]
    return [(f"{base}{900000001 + i}", (Path(folder) / n).read_text(encoding="utf-8")) for i, n in enumerate(names)
            if (Path(folder) / n).is_file()]
