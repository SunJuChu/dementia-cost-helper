"""시나리오 5개(+1) 손계산 검증. 실행: python -m pytest -q

가상 월 급여총액: 경증 외래 4만·약 6만 / 중등도 6만·8만 / 중증 8만·10만
본인부담률: 의원 30, 병원 40, 종합 50, 상급 60 / 약 30 / 산정특례 10 / 관리비 월 3만 한도
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Patient, calculate  # noqa: E402


def status(r, name):
    return next(p for p in r.programs if p.name == name).status


def test_s1_donggu_severe_unregistered_low_income():
    # 지원 전: 80,000×0.4 + 100,000×0.3 = 62,000/월 → 744,000/년
    # 산정특례: 180,000×0.1 = 18,000/월, 관리비 min(30,000, 18,000) = 18,000 → 0원
    r = calculate(Patient(78, "동구", "중증", False, "120% 이하", "병원", True))
    assert r.yearly_before == 744_000
    assert r.yearly_after == 0
    assert status(r, "중증치매 산정특례") == "신청하면 받을 수 있음"
    assert status(r, "치매치료관리비 지원") == "신청하면 받을 수 있음"


def test_s2_seogu_income_120_140_not_eligible():
    # 서구 기준 120% → 120~140% 구간은 관리비 해당 안 됨. 산정특례만: 18,000×12 = 216,000
    r = calculate(Patient(78, "서구", "중증", False, "120% 초과 ~ 140% 이하", "병원", True))
    assert r.yearly_before == 744_000
    assert r.yearly_after == 216_000
    assert status(r, "치매치료관리비 지원") == "해당 안 됨"


def test_s3_dalseogu_threshold_unknown():
    # 달서구는 기준 미확인 → 120~140% 구간은 '확인 필요', 지원 후 금액에 넣지 않음 (산정특례만 반영)
    r = calculate(Patient(78, "달서구", "중증", False, "120% 초과 ~ 140% 이하", "병원", True))
    assert r.yearly_after == 216_000
    assert status(r, "치매치료관리비 지원") == "확인 필요"


def test_s3b_suseonggu_is_120():
    # 수성구도 120% (홈페이지 확인) → 120~140% 구간은 해당 안 됨
    r = calculate(Patient(78, "수성구", "중증", False, "120% 초과 ~ 140% 이하", "병원", True))
    assert status(r, "치매치료관리비 지원") == "해당 안 됨"


def test_s4_junggu_mild_clinic():
    # 지원 전: 40,000×0.3 + 60,000×0.3 = 30,000/월 → 360,000/년. 관리비 3만 → 0원
    r = calculate(Patient(72, "중구", "경증", False, "120% 이하", "의원", True))
    assert r.yearly_before == 360_000
    assert r.yearly_after == 0
    assert status(r, "중증치매 산정특례") == "해당 안 됨"


def test_s5_dalseogu_moderate_high_income():
    # 지원 전: 60,000×0.5 + 80,000×0.3 = 54,000/월 → 648,000/년. 지원 없음
    r = calculate(Patient(65, "달서구", "중등도", False, "140% 초과", "종합병원", True))
    assert r.yearly_before == 648_000
    assert r.yearly_after == 648_000


def test_s6_unknown_income_and_noncovered_warning():
    # 소득 모름 → 관리비 '확인 필요', 지원 후 금액에 넣지 않음. 신약 경고 표시
    r = calculate(Patient(80, "북구", "중등도", False, "모름", "상급종합병원", True, True))
    assert r.yearly_before == (36_000 + 24_000) * 12
    assert r.yearly_after == r.yearly_before
    assert status(r, "치매치료관리비 지원") == "확인 필요"
    assert any("레켐비" in w for w in r.warnings)


def test_under_60_not_eligible():
    r = calculate(Patient(55, "동구", "경증", False, "120% 이하", "의원", True))
    assert status(r, "치매치료관리비 지원") == "해당 안 됨"
