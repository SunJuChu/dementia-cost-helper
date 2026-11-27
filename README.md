# 긴병에 효자도 있다 — 치매 치료비 계산·지원 도우미

대구 지역 치매 환자 보호자가 1년 치매 치료비(본인부담금)와 받을 수 있는 공공 지원을 확인하는 Streamlit 앱입니다.
금액은 시연용 가상값을 쓴 참고용 추정이며, 계산과 자격 판단은 규칙표로만 합니다. AI(챗봇)는 결과를 설명만 합니다.

## 파일 구성
| 파일 | 하는 일 |
|---|---|
| `app.py` | 화면 (입력 → 결과 → 신청 체크리스트 → 챗봇) |
| `engine.py` | 규칙 엔진 (자격 판단, 금액 계산) |
| `chatbot.py` | 챗봇 (RAG: 근거 조각 + 계산 결과로 답, 키가 없으면 원문 미리보기) |
| `retriever.py` | RAG 검색기 (한국어 2글자 묶음 + BM25, 내 구 우선, 질문 확장) |
| `data/rules.json` | 지원 제도 규칙표 (구·군별 소득 기준 등) ← 기준이 바뀌면 여기만 고치기 |
| `data/costs.json` | 가상 치료비 기준표 |
| `data/docs/*.md` | RAG 원문 (정부24, 생활법령, 건보공단, 대구 6개 구 보건소 등, 출처·확인일 포함) |
| `tests/` | 시나리오 계산 검증 + 검색기 검증 (15개) |

## 내 컴퓨터에서 실행하기
```bash
pip install -r requirements.txt
streamlit run app.py
```
검증 실행: `pip install pytest` 후 `python -m pytest -q`

## 배포하기 (Streamlit Community Cloud)
1. GitHub에 새 저장소를 만들고 이 폴더 전체를 올립니다. (`.streamlit/secrets.toml` 은 올리지 않습니다)
2. https://share.streamlit.io 에 GitHub 계정으로 로그인합니다.
3. **Create app** → 저장소 선택 → Main file path에 `app.py` → **Deploy**.
4. 앱 설정(⋮ → Settings) → **Secrets** 에 `.streamlit/secrets.toml.example` 내용을 붙여 넣고 실제 값을 채웁니다.

## 챗봇 연결 (BAZE API)
지금은 OpenAI 호환 형식(`POST {BAZE_BASE_URL}/chat/completions`)으로 가정했습니다.
수업 자료의 예시 코드와 형식이 다르면 `chatbot.py` 의 `call_llm()` 함수만 고치면 됩니다.
키가 없거나 연결에 실패하면 자료 검색 미리보기로 답합니다.

## 아직 확인할 것
- 대구 달서구·달성군·군위군의 치매치료관리비 소득 기준 (미확인 → 앱에서 '확인 필요')
- 확인된 6개 구(중·동·서·남·북·수성) 120% 기준이 최신인지 전화 확인
- 가상 치료비 값을 실제 통계에 가깝게 바꿀지

## 2차 계획
- Supabase에 질문·계산 기록 저장 (개인정보 없이 조건과 결과만)
- 규칙표를 Supabase 표로 옮겨서 코드 수정 없이 기준 변경
