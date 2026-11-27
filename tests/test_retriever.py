"""RAG 검색기 검증: 질문에 맞는 공공기관 원문 조각을 찾는가."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retriever import get_retriever  # noqa: E402

R = get_retriever()


def top(q, gu=None):
    return R.search(q, gu, 1)[0][0]


def test_sanjeong_30days():
    c = top("산정특례 30일 안에 신청해야 하나요?")
    assert "산정특례" in c.doc_title and "30일" in c.text


def test_my_district_first():
    c = top("치매치료관리비는 어디서 신청해요?", "북구")
    assert c.region == "북구"


def test_district_named_in_question_wins():
    c = top("수성구 소득 기준이 얼마예요?", "동구")
    assert c.region == "수성구"


def test_dalseo_not_confused_with_seogu():
    c = top("달서구는 기준이 어떻게 돼요?", "동구")
    assert "달서구" in c.region


def test_noncovered_drug():
    c = top("레켐비도 지원돼요?", "중구")
    assert "레켐비" in c.text


def test_bulk_purchase_example():
    c = top("90일치 약을 한꺼번에 샀어요", "남구")
    assert "90일분" in c.text


def test_every_chunk_has_source():
    assert all(c.doc_title and c.checked for c in R.chunks)
