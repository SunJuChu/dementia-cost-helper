"""검색기 (RAG 1단계): 공공기관 원문 조각을 한국어 키워드로 찾는다.

임베딩 API 없이 동작하도록 글자 2개 묶음(bigram) + BM25 점수를 쓴다.
2단계에서는 같은 조각을 Supabase pgvector에 넣어 벡터 검색으로 바꾼다.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DOCS_DIR = Path(__file__).parent / "data"   # data/ 와 data/docs/ 어디에 있어도 읽는다


@dataclass
class Chunk:
    doc_title: str
    section: str
    text: str
    url: str
    region: str      # "전국" 또는 구·군 이름(쉼표로 여러 개)
    program: str
    checked: str


def _parse(path: Path) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8")
    meta = {}
    body = raw
    if raw.startswith("---"):
        _, head, body = raw.split("---", 2)
        for line in head.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    chunks = []
    for part in re.split(r"\n(?=## )", body.strip()):
        part = part.strip()
        if not part:
            continue
        if part.startswith("## "):
            title, _, text = part.partition("\n")
            title = title[3:].strip()
        else:
            title, text = "", part
        chunks.append(Chunk(meta.get("title", path.stem), title, text.strip(), meta.get("url", ""),
                            meta.get("지역", "전국"), meta.get("제도", ""), meta.get("확인일", "")))
    return chunks


def tokenize(text: str) -> list[str]:
    text = text.lower()
    toks = []
    for word in re.findall(r"[가-힣]+|[a-z0-9]+", text):
        if re.match(r"[가-힣]", word):
            if len(word) == 1:
                toks.append(word)
            toks += [word[i:i + 2] for i in range(len(word) - 1)]
        else:
            toks.append(word)
    return toks


# 보호자가 쓰는 말 → 원문에 나오는 말 (질문 확장)
EXPAND = {
    "어디": "접수 문의 신청 보건소 치매안심센터",
    "서류": "구비서류 신청서 처방전 통장 사본",
    "준비": "구비서류 신청서 처방전",
    "얼마": "지원내용 월 3만원 본인부담 상한",
    "기준": "선정기준 소득기준 대상",
    "자격": "선정기준 대상 소득기준",
    "받을 수": "대상 선정기준 지원내용",
    "몇 년": "본인부담률과 기간 적용 기간 5년 연간 60일",
    "기간": "본인부담률과 기간 적용 기간 5년 연간 60일",
    "언제까지": "본인부담률과 기간 적용 기간",
    "언제부터": "적용 시작일 확진일 30일",
    "소급": "적용 시작일 확진일 30일",
}
NONCOVERED_WORDS = ("비급여", "신약", "레켐비", "레카네맙")


def expand(query: str) -> str:
    extra = [v for k, v in EXPAND.items() if k in query]
    return query + " " + " ".join(extra)


class Retriever:
    def __init__(self, docs_dir: Path = DOCS_DIR, k1: float = 1.4, b: float = 0.75):
        self.chunks: list[Chunk] = []
        for p in sorted(docs_dir.rglob("*.md")):
            self.chunks += _parse(p)
        self.k1, self.b = k1, b
        self.tfs = [Counter(tokenize(c.doc_title + " " + c.section + " " + c.text)) for c in self.chunks]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avg = sum(self.lens) / max(len(self.lens), 1)
        df = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.chunks)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def _bm25(self, q: list[str], i: int) -> float:
        tf, ln = self.tfs[i], self.lens[i]
        s = 0.0
        for t in q:
            if t in tf:
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * ln / self.avg))
        return s

    def search(self, query: str, gu: str | None = None, k: int = 4) -> list[tuple[Chunk, float]]:
        q = tokenize(expand(query))
        # 질문에 구 이름이 있으면 그 구를 우선한다
        names = sorted(["중구", "동구", "서구", "남구", "북구", "수성구", "달서구", "달성군", "군위군"], key=len, reverse=True)
        asked_gu = None
        for g in names:
            if g in query:
                asked_gu = g
                break
        target = asked_gu or gu
        scored = []
        for i, c in enumerate(self.chunks):
            s = self._bm25(q, i)
            if s <= 0:
                continue
            if c.program == "비급여" and not any(w in query for w in NONCOVERED_WORDS):
                s *= 0.3
            if c.region != "전국" and target:
                regions = [x.strip() for x in c.region.split(",")]
                s *= 1.6 if target in regions else 0.35   # 내 구는 올리고, 다른 구는 내린다
            scored.append((c, s))
        scored.sort(key=lambda x: -x[1])
        return scored[:k]


_default: Retriever | None = None


def get_retriever() -> Retriever:
    global _default
    if _default is None:
        _default = Retriever()
    return _default
