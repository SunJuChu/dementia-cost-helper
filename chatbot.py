"""챗봇 (RAG): 질문과 관련된 공공기관 원문 조각을 찾아, 그 조각과 계산 결과만 근거로 답한다.

흐름: 질문 → retriever.search() → 근거 조각 3~4개 → 프롬프트 조립 → LLM → 답 + 출처 표시
LLM 연결 방식은 아직 확정 전이다. OpenAI 호환 형식(POST {BASE_URL}/chat/completions)으로 가정했고,
키가 없거나 연결에 실패하면 검색된 원문을 그대로 보여 준다(미리보기 모드).
"""
from __future__ import annotations

import requests

from retriever import Chunk, get_retriever

CLOSING = "최종 자격은 보건소(치매안심센터)·국민건강보험공단에서 확인하세요."

RULES = """너는 '긴병에 효자도 있다' 앱의 안내 도우미야. 치매 환자 보호자에게 치매 치료비 지원 제도를 쉬운 한국어로 설명해.

규칙:
1. 아래 [근거]와 [계산 결과]에 있는 내용만 근거로 답해. 근거에 없으면 "그 내용은 제 자료에 없어요"라고 말하고 치매상담콜센터(1899-9988)나 주소지 보건소를 안내해.
2. 금액과 자격은 [계산 결과]에 있는 숫자만 말해. 새로 계산하거나 추측하지 마.
3. 진단, 처방, 약 복용에 대한 의학적 판단은 하지 마. 민간보험 상품은 추천하거나 비교하지 마.
4. 3~6문장으로 짧고 친절하게 답하고, 문장 끝에 근거 번호를 [1]처럼 붙여.
5. 답 끝에 "최종 자격은 보건소(치매안심센터)·국민건강보험공단에서 확인하세요."를 붙여.

[앱 계산 방법 (단순화)]
외래 본인부담률 의원 30%·병원 40%·종합병원 50%·상급종합병원 60%, 약제비 30%. 산정특례 등록 시 10%(V810 연 60일 한도는 미반영).
치매치료관리비는 본인부담금에서 월 3만 원까지. 치료비 금액은 시연용 가상값이다.
"""


def build_messages(history: list[dict], question: str, calc_text: str, hits: list[tuple[Chunk, float]]) -> list[dict]:
    ctx = "\n\n".join(
        f"[{i}] {c.doc_title} > {c.section} (지역: {c.region}, 확인일: {c.checked})\n{c.text}"
        for i, (c, _) in enumerate(hits, 1)
    )
    system = f"{RULES}\n[근거]\n{ctx}\n\n[계산 결과]\n{calc_text}"
    msgs = [{"role": "system", "content": system}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
    msgs.append({"role": "user", "content": question})
    return msgs


def call_llm(messages: list[dict], api_key: str, base_url: str, model: str, timeout: int = 30) -> str:
    resp = requests.post(
        base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages, "temperature": 0.2},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def sources_of(hits: list[tuple[Chunk, float]]) -> list[dict]:
    return [{"n": i, "title": c.doc_title, "section": c.section, "url": c.url, "region": c.region, "checked": c.checked}
            for i, (c, _) in enumerate(hits, 1)]


def preview_answer(hits: list[tuple[Chunk, float]]) -> str:
    if not hits:
        return ("그 내용은 제 자료에서 찾지 못했어요. 치매상담콜센터(1899-9988)나 주소지 보건소 치매안심센터에 문의해 보세요.\n\n"
                + CLOSING)
    parts = [f"**[{i}] {c.section}** ({c.region})\n\n{c.text}" for i, (c, _) in enumerate(hits[:2], 1)]
    return "(AI 연결 전 미리보기: 질문과 가장 관련된 공공기관 원문을 보여 드려요.)\n\n" + "\n\n".join(parts) + f"\n\n{CLOSING}"


# 이 앱이 다루지 않는 질문: 검색하지 않고 맞는 곳을 안내한다
OUT_OF_SCOPE = [
    (("요양원", "요양병원", "장기요양", "요양등급", "등급", "간병", "돌봄", "주간보호", "방문요양"),
     "이 앱은 지금 **치매 치료비(진료비·약값) 지원**만 다뤄요. 장기요양·요양원·간병 같은 돌봄 비용은 아직 자료에 없어요. "
     "장기요양 등급과 비용은 국민건강보험공단(1577-1000)에 문의해 주세요. (돌봄 비용은 다음 단계에서 추가할 계획이에요.)"),
    (("보험금", "실비", "실손", "민간보험", "보험 청구", "보험사", "암보험", "치매보험"),
     "이 앱은 **공공 지원 제도**만 안내하고, 민간보험(실손·치매보험 등)은 다루지 않아요. 가입한 보험사에 문의해 주세요."),
    (("부작용", "복용법", "먹어야", "증상", "예방", "진단해", "약 먹", "용량", "처방해"),
     "이 앱은 의학적 판단(진단·처방·복약·증상)은 하지 않아요. 진료받는 의사나 약사와 상담해 주세요."),
    (("검사비", "검진", "검사 무료", "선별검사", "진단검사"),
     "치매 검사비 지원은 아직 이 앱 자료에 없어요. 주소지 치매안심센터나 치매상담콜센터(1899-9988)에 문의해 주세요."),
]
MIN_SCORE = 3.0   # 이보다 관련성이 낮으면 억지로 답하지 않는다


def out_of_scope(question: str) -> str | None:
    for words, msg in OUT_OF_SCOPE:
        if any(w in question for w in words):
            return msg + f"\n\n{CLOSING}"
    return None


def answer(history: list[dict], question: str, calc_text: str, secrets: dict, gu: str | None = None) -> tuple[str, list[dict]]:
    oos = out_of_scope(question)
    if oos:
        return oos, []
    hits = get_retriever().search(question, gu=gu, k=4)
    if not hits or hits[0][1] < MIN_SCORE:
        return preview_answer([]), []
    hits = [h for h in hits if h[1] >= MIN_SCORE * 0.5]
    sources = sources_of(hits)
    key, base, model = secrets.get("BAZE_API_KEY"), secrets.get("BAZE_BASE_URL"), secrets.get("BAZE_MODEL")
    if not (key and base and model):
        return preview_answer(hits), sources[:2]
    try:
        reply = call_llm(build_messages(history, question, calc_text, hits), key, base, model)
    except Exception as e:  # 연결 오류 시 미리보기로 대체
        return f"(AI 연결에 문제가 있어 원문 검색으로 대신 답해요: {type(e).__name__})\n\n" + preview_answer(hits), sources[:2]
    if CLOSING not in reply:
        reply += f"\n\n{CLOSING}"
    return reply, sources
