"""규칙 엔진: 자격 판단과 치료비 계산.

AI는 여기에 관여하지 않는다. 모든 판단과 금액은 data/rules.json, data/costs.json 으로만 정한다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

INCOME_BANDS = ["120% 이하", "120% 초과 ~ 140% 이하", "140% 초과", "모름"]
SEVERITIES = ["경증", "중등도", "중증"]
HOSPITAL_TYPES = ["의원", "병원", "종합병원", "상급종합병원"]


def load_json(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Patient:
    age: int
    gu: str
    severity: str
    sanjeong_registered: bool
    income_band: str
    hospital_type: str
    takes_dementia_drug: bool
    uses_noncovered_drug: bool = False


@dataclass
class ProgramResult:
    name: str
    status: str            # "적용 중" | "신청하면 받을 수 있음" | "해당 안 됨" | "확인 필요"
    yearly_saving: int
    reasons: list[str] = field(default_factory=list)
    how_to: list[str] = field(default_factory=list)
    documents: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)


@dataclass
class Result:
    yearly_before: int            # 지원을 하나도 받지 않을 때 1년 본인부담금
    yearly_after: int             # 받을 수 있는 지원을 다 받을 때 1년 본인부담금
    monthly_before: int
    monthly_after: int
    programs: list[ProgramResult]
    warnings: list[str]
    assumptions: list[str]


def _income_within(band: str, limit_percent: int | None) -> bool | None:
    """소득 구간이 기준 이하인지. 판단할 수 없으면 None."""
    if band == "모름":
        return None
    if band == "120% 이하":
        return True
    if band == "140% 초과":
        return False
    # 120% 초과 ~ 140% 이하
    if limit_percent is None:
        return None
    return limit_percent >= 140


def calculate(p: Patient, rules: dict | None = None, costs: dict | None = None) -> Result:
    rules = rules or load_json("rules.json")
    costs = costs or load_json("costs.json")

    base = costs["중증도별_월_급여총액"][p.severity]
    outpatient_total = base["외래_진료비"]
    drug_total = base["약제비"] if p.takes_dementia_drug else 0

    out_rate = rules["외래_본인부담률"][p.hospital_type]
    drug_rate = rules["약국_약제비_본인부담률"]["값"]
    sj = rules["산정특례_중증치매"]
    tm = rules["치매치료관리비"]

    # 1) 지원 전: 일반 본인부담률
    monthly_before = round(outpatient_total * out_rate + drug_total * drug_rate)

    programs: list[ProgramResult] = []

    # 2) 산정특례
    sj_eligible = p.severity in sj["대상_중증도"]
    if sj_eligible:
        monthly_sj = round((outpatient_total + drug_total) * sj["본인부담률"])
        saving = (monthly_before - monthly_sj) * 12
        status = "적용 중" if p.sanjeong_registered else "신청하면 받을 수 있음"
        reasons = [f"중증도가 '{p.severity}'라서 중증치매 산정특례 대상일 수 있어요."]
        if not p.sanjeong_registered:
            reasons.append("아직 등록하지 않았다면, 등록 후부터 본인부담률이 10%로 줄어요.")
        programs.append(ProgramResult(
            name="중증치매 산정특례", status=status, yearly_saving=saving,
            reasons=reasons, how_to=sj["신청방법"], cautions=sj["주의"],
        ))
        monthly_after_sj = monthly_sj
    else:
        programs.append(ProgramResult(
            name="중증치매 산정특례", status="해당 안 됨", yearly_saving=0,
            reasons=[f"중증도가 '{p.severity}'예요. 산정특례는 중증치매가 대상이에요."],
        ))
        monthly_after_sj = monthly_before

    # 3) 치매치료관리비 (산정특례 적용 후 남은 본인부담금에서 월 상한까지)
    gu_rule = tm["구군별_소득기준"][p.gu]
    limit = gu_rule["기준_퍼센트"]
    reasons = []
    fail = False
    unknown = False

    if p.age < tm["최소_나이"]:
        fail = True
        reasons.append(f"만 {tm['최소_나이']}세 미만이에요. 초로기 치매라면 예외로 선정될 수 있으니 보건소에 문의하세요.")
    if not p.takes_dementia_drug:
        fail = True
        reasons.append("치매치료제를 복용해야 지원 대상이에요.")
    within = _income_within(p.income_band, limit)
    if within is None and limit is None:
        unknown = True
        reasons.append(f"{p.gu}의 소득 기준은 아직 확인하지 못했어요. 대구에서 확인된 6개 구는 120%, 정부 권고는 140%예요.")
    elif within is None:
        unknown = True
        reasons.append(f"소득 구간을 모르면 판단할 수 없어요. {p.gu} 기준은 중위소득 {limit}% 이하예요.")
    elif within is False:
        fail = True
        lim_txt = f"{limit}%" if limit else "확인 전(정부 권고 140%)"
        reasons.append(f"{p.gu} 기준은 중위소득 {lim_txt} 이하인데, 입력한 소득 구간은 '{p.income_band}'예요.")
    else:
        reasons.append(f"{p.gu} 기준(중위소득 {limit}% 이하)을 충족해요.")
    if gu_rule["확인상태"] == "확인 필요" and within is not None:
        reasons.append(f"{p.gu}의 실제 기준은 아직 확인하지 못했어요. 보건소에 확인하세요.")

    monthly_tm = min(tm["월_상한"], monthly_after_sj)
    if fail:
        tm_status, tm_saving = "해당 안 됨", 0
    elif unknown:
        tm_status, tm_saving = "확인 필요", monthly_tm * 12
    else:
        tm_status, tm_saving = "신청하면 받을 수 있음", monthly_tm * 12

    programs.append(ProgramResult(
        name="치매치료관리비 지원", status=tm_status, yearly_saving=tm_saving,
        reasons=reasons, how_to=tm["신청방법"], documents=tm["필요서류"], cautions=tm["주의"],
    ))

    applied_tm = monthly_tm if tm_status == "신청하면 받을 수 있음" else 0
    monthly_after = monthly_after_sj - applied_tm

    warnings = []
    if p.uses_noncovered_drug:
        warnings.append("레켐비(레카네맙): " + costs["비급여_예시"]["레켐비(레카네맙)"])
    if tm_status == "확인 필요":
        warnings.append("치매치료관리비는 판단할 수 없어서 '지원 후' 금액에 넣지 않았어요. 보건소(치매안심센터)에서 확인하세요.")

    assumptions = [
        "치료비 금액은 시연용 가상값이에요. 실제 진료비와 다를 수 있어요.",
        f"외래 본인부담률 {int(out_rate*100)}%({p.hospital_type}), 약제비 본인부담률 {int(drug_rate*100)}%로 계산했어요.",
        "매달 진료일에 치매약을 처방받는다고 가정했어요.",
        "65세 이상 의원 정액제, 본인부담상한제, 입원비는 반영하지 않았어요.",
        "산정특례는 1년 내내 10%로 계산했어요. V810(연 60일 한도)이면 실제 절감액이 더 작을 수 있어요.",
    ]

    return Result(
        yearly_before=monthly_before * 12,
        yearly_after=monthly_after * 12,
        monthly_before=monthly_before,
        monthly_after=monthly_after,
        programs=programs,
        warnings=warnings,
        assumptions=assumptions,
    )


def result_to_text(p: Patient, r: Result) -> str:
    """챗봇에 넘길 계산 결과 요약."""
    lines = [
        f"[입력] 나이 {p.age}세, 대구 {p.gu}, 중증도 {p.severity}, 산정특례 등록 {'예' if p.sanjeong_registered else '아니오'}, "
        f"소득 {p.income_band}, 다니는 병원 {p.hospital_type}, 치매약 복용 {'예' if p.takes_dementia_drug else '아니오'}, "
        f"비급여 신약 {'예' if p.uses_noncovered_drug else '아니오'}",
        f"[결과] 지원 전 1년 본인부담 {r.yearly_before:,}원 / 지원 다 받으면 {r.yearly_after:,}원",
    ]
    for pr in r.programs:
        lines.append(f"- {pr.name}: {pr.status}, 1년 절감 {pr.yearly_saving:,}원. 이유: {' '.join(pr.reasons)}")
    for w in r.warnings:
        lines.append(f"[주의] {w}")
    return "\n".join(lines)
