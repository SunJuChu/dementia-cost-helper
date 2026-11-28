"""긴병에 효자도 있다 — 치매 치료비 계산·지원 도우미 (Streamlit 앱)"""
import streamlit as st

import chatbot
from engine import (HOSPITAL_TYPES, INCOME_BANDS, SEVERITIES, Patient, calculate,
                    load_json, result_to_text)

st.set_page_config(page_title="긴병에 효자도 있다", page_icon="💙", layout="centered")

RULES = load_json("rules.json")
GU_LIST = list(RULES["치매치료관리비"]["구군별_소득기준"].keys())

STATUS_BADGE = {
    "적용 중": "🟢 적용 중",
    "신청하면 받을 수 있음": "🔵 신청하면 받을 수 있음",
    "확인 필요": "🟡 확인 필요",
    "해당 안 됨": "⚪ 해당 안 됨",
}


def won(n: int) -> str:
    return f"{n:,}원"


def get_secrets() -> dict:
    try:
        return {k: st.secrets[k] for k in ("BAZE_API_KEY", "BAZE_BASE_URL", "BAZE_MODEL") if k in st.secrets}
    except Exception:
        return {}


# ---------- 머리말 ----------
st.title("긴병에 효자도 있다")
st.caption("치매 치료비 계산·지원 도우미 · 대구 지역 · 참고용 추정")
st.info("어르신 조건을 입력하면 **1년 치매 치료비**(본인부담금)와 "
        "**받을 수 있는 공공 지원**을 알려 드려요. 실제 환자 정보는 입력하지 마세요.", icon="💙")

# ---------- 1. 입력 ----------
st.subheader("1. 어르신 정보")
with st.form("input"):
    c1, c2 = st.columns(2)
    age = c1.number_input("나이 (만)", min_value=40, max_value=110, value=78, step=1)
    gu = c2.selectbox("사시는 곳 (대구)", GU_LIST, index=GU_LIST.index("동구"))
    severity = c1.selectbox("치매 중증도", SEVERITIES, index=2,
                            help="병원에서 들은 단계를 고르세요. 모르면 '중등도'를 고르세요.")
    hospital = c2.selectbox("주로 다니는 병원", HOSPITAL_TYPES, index=1)
    income = st.selectbox("가구 소득 (기준 중위소득 대비)", INCOME_BANDS, index=0,
                          help="건강보험료로 판단해요. 모르면 '모름'을 고르세요.")
    sanjeong = st.checkbox("중증치매 산정특례에 이미 등록했어요")
    drug = st.checkbox("치매치료제(도네페질, 메만틴 등)를 먹고 있어요", value=True)
    nonc = st.checkbox("비급여 신약(예: 레켐비) 치료를 받거나 고민 중이에요")
    submitted = st.form_submit_button("계산하기", type="primary", use_container_width=True)

if submitted:
    st.session_state.patient = Patient(
        age=int(age), gu=gu, severity=severity, sanjeong_registered=sanjeong,
        income_band=income, hospital_type=hospital, takes_dementia_drug=drug,
        uses_noncovered_drug=nonc,
    )
    st.session_state.chat = []

patient = st.session_state.get("patient")

# ---------- 2. 결과 ----------
if patient:
    r = calculate(patient)
    st.subheader("2. 1년 치료비 (참고용 추정)")
    m1, m2 = st.columns(2)
    m1.metric("지원을 받지 않으면", won(r.yearly_before), help=f"월 {won(r.monthly_before)}")
    m2.metric("받을 수 있는 지원을 다 받으면", won(r.yearly_after),
              delta=f"-{won(r.yearly_before - r.yearly_after)}", delta_color="inverse",
              help=f"월 {won(r.monthly_after)}")

    for w in r.warnings:
        st.warning(w, icon="⚠️")

    st.subheader("3. 받을 수 있는 지원과 신청 방법")
    for pr in r.programs:
        title = f"{STATUS_BADGE[pr.status]} · {pr.name}"
        if pr.yearly_saving:
            title += f" · 1년 약 {won(pr.yearly_saving)} 절감"
        with st.expander(title, expanded=pr.status != "해당 안 됨"):
            for reason in pr.reasons:
                st.write(f"- {reason}")
            if pr.status != "해당 안 됨":
                if pr.how_to:
                    st.markdown("**신청 순서**")
                    for i, step in enumerate(pr.how_to, 1):
                        st.write(f"{i}. {step}")
                if pr.documents:
                    st.markdown("**챙길 서류**")
                    for doc in pr.documents:
                        st.checkbox(doc, key=f"{pr.name}-{doc}")
                for c in pr.cautions:
                    st.caption(f"⚠️ {c}")

    with st.expander("이 계산은 이렇게 했어요"):
        for a in r.assumptions:
            st.write(f"- {a}")
        st.write("- 출처: 정부24 「치매 치료관리비 지원」, 국민건강보험공단 산정특례 안내, 대구 중·동·서·남·북·수성구 보건소 안내")

    # ---------- 4. 챗봇 ----------
    st.subheader("4. 궁금한 점 물어보기")
    secrets = get_secrets()
    if not secrets:
        st.caption("공공기관 원문에서 질문과 관련된 부분을 찾아 근거로 보여 드려요. (AI 연결 전 미리보기)")
    else:
        st.caption("AI 생성 답변 · 검색된 공공기관 원문과 계산 결과만 근거로 답해요.")

    def show_sources(srcs):
        if not srcs:
            return
        with st.expander(f"근거로 쓴 공공기관 자료 {len(srcs)}건"):
            for sc in srcs:
                link = f"[{sc['title']}]({sc['url']})" if sc["url"] else sc["title"]
                st.markdown(f"[{sc['n']}] {link} · {sc['section']} · {sc['region']} · 확인일 {sc['checked']}")

    for msg in st.session_state.get("chat", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            show_sources(msg.get("sources"))

    st.caption("치매 치료비 지원(중증치매 산정특례 · 치매치료관리비)에 대해 답해요. 아래 질문을 눌러 보세요.")
    SUGGEST = ["치매치료관리비는 어디서 신청해요?", "산정특례는 언제 신청해야 해요?",
               "필요한 서류가 뭐예요?", "레켐비도 지원돼요?"]
    cols = st.columns(2)
    for i, sq in enumerate(SUGGEST):
        if cols[i % 2].button(sq, key=f"suggest-{i}", use_container_width=True):
            st.session_state.pending_q = sq

    q = st.chat_input("예: 치매치료관리비는 어디서 신청해요?") or st.session_state.pop("pending_q", None)
    if q:
        st.session_state.chat.append({"role": "user", "content": q})
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
            with st.spinner("공공기관 자료에서 근거를 찾고 있어요..."):
                reply, srcs = chatbot.answer(st.session_state.chat[:-1], q, result_to_text(patient, r), secrets, gu=patient.gu)
            st.markdown(reply)
            show_sources(srcs)
        st.session_state.chat.append({"role": "assistant", "content": reply, "sources": srcs})

# ---------- 바닥글 ----------
st.divider()
st.caption("이 앱은 수업 프로젝트 시연용이에요. 금액은 가상값을 쓴 참고용 추정이며, 진단·처방을 하지 않아요. "
           "최종 자격은 보건소(치매안심센터)·국민건강보험공단에서 확인하세요. "
           "문의: 치매상담콜센터 1899-9988 · 국민건강보험공단 1577-1000")
