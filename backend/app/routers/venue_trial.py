"""场所试选接口：课程/场所/周期检索、试选记录、补办课位、报到名单与有效性核对。

路由同时提供两套等价入口：
- 语义化子资源：/api/venue_trial/offerings、/trials、/makeup、/rosters；
- 与通用资源一致的集合/动作入口：GET|POST /api/venue_trial、
  GET|POST /api/venue_trial/{key}、POST /api/venue_trial/{key}/actions。
所有业务判断都在 app.services.venue_trial 中，路由只做参数搬运与回执包装。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.errors import DomainError
from app.schemas import EntryPayload
from app.services.venue_trial import venue_trial_service as svc
from app.store import store

router = APIRouter(tags=["场所试选"])


# ---- 请求模型 ---------------------------------------------------------------

class TrialCreateRequest(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    offering_code: str | None = None
    offering_id: int | str | None = None
    master: str | None = None
    apprentice: str | None = None
    course: str | None = None
    cycle: str | None = None
    venue: str | None = None
    remark: str | None = None

    def merged(self) -> dict[str, Any]:
        data = dict(self.values or {})
        flat = {
            "offering_code": self.offering_code,
            "offering_id": self.offering_id,
            "师傅姓名": self.master,
            "徒弟姓名": self.apprentice,
            "课程名称": self.course,
            "周期": self.cycle,
            "场所名称": self.venue,
            "备注说明": self.remark,
        }
        for key, value in flat.items():
            if value is not None and str(value).strip() != "":
                data.setdefault(key, value)
        return data


class MakeupApplyRequest(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    offering_code: str | None = None
    trial_no: str | None = None
    course: str | None = None
    venue: str | None = None
    cycle: str | None = None
    applicant: str | None = None
    applicant_name: str | None = None
    identity: str | None = None
    evidence_type: str | None = None
    evidence_no: str | None = None
    recall_no: str | None = None
    able: bool | None = None
    remark: str | None = None

    def merged(self) -> dict[str, Any]:
        data = dict(self.values or {})
        flat = {
            "offering_code": self.offering_code,
            "trial_no": self.trial_no,
            "课程名称": self.course,
            "场所名称": self.venue,
            "周期": self.cycle,
            "申请人姓名": self.applicant or self.applicant_name,
            "身份": self.identity,
            "凭证类型": self.evidence_type,
            "凭证编号": self.evidence_no or self.recall_no,
            "召回单号": self.recall_no,
            "可到原场": self.able,
            "备注说明": self.remark,
        }
        for key, value in flat.items():
            if value is not None and str(value).strip() != "":
                data.setdefault(key, value)
        return data


class RosterRequest(BaseModel):
    offering_code: str | None = None
    offering_id: int | str | None = None
    trial_no: str | None = None
    course: str | None = None
    venue: str | None = None
    cycle: str | None = None
    operator: str | None = "传习所"
    attendance: list[dict[str, Any]] | None = None
    admit_ref: str | None = None
    remark: str | None = None


class RosterActionRequest(BaseModel):
    action: str = "确认补办归班"
    admit_ref: str | None = None
    remark: str | None = None


class TrialActionRequest(BaseModel):
    action: str
    remark: str | None = None


# ---- 工具 -------------------------------------------------------------------

def _q(request: Request, *names: str) -> str:
    for name in names:
        value = request.query_params.get(name)
        if value is not None and value.strip():
            return value.strip()
    return ""


def _bool_param(value: str, default: bool) -> bool:
    if value == "":
        return default
    return value.strip().lower() not in ("false", "0", "否", "no")


def _page_params(request: Request) -> tuple[int, int]:
    page = max(1, int(_q(request, "page") or "1"))
    size = min(200, max(1, int(_q(request, "size") or "20")))
    return page, size


def _ok(message: str, entry: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "message": message}
    if entry is not None:
        payload["entry"] = entry
    payload.update(extra)
    return payload


# ---- 场所档案 ---------------------------------------------------------------

@router.get("/api/venue_trial/venues")
def list_venues() -> dict[str, Any]:
    rows = store.rows("trial_venue")
    return {"items": rows, "total": len(rows)}


@router.post("/api/venue_trial/venues")
def create_venue(payload: EntryPayload) -> dict[str, Any]:
    row = svc.create_venue(payload.values)
    return _ok(f"传习场所已登记：{row['场所名称']}（{row['venue_code']}）", row)


# ---- 课程选项检索（按课程 + 学习周期筛选，场所/周期区分同名课程） -------------

@router.get("/api/venue_trial/offerings")
def search_offerings(request: Request) -> dict[str, Any]:
    page, size = _page_params(request)
    items, total = svc.search_offerings(
        course=_q(request, "course", "课程名称", "课程", "keyword"),
        cycle=_q(request, "cycle", "周期", "学习周期", "开课周期", "班期"),
        period=_q(request, "period", "期次"),
        venue=_q(request, "venue", "场所名称", "场所", "传习所"),
        venue_code=_q(request, "venue_code", "场所编号"),
        current_only=_bool_param(_q(request, "current_only", "本期"), True),
        selectable_only=_bool_param(_q(request, "selectable_only", "可约", "bookable"), False),
        page=page,
        size=size,
    )
    return {"items": items, "total": total, "page": page, "size": size}


@router.get("/api/venue_trial/offerings/{key}/validity")
def offering_validity(key: str) -> dict[str, Any]:
    row = svc.find_offering(key)
    if row is None:
        raise DomainError(f"课程开班选项「{key}」不存在")
    dto = svc.offering_dto(row)
    return {
        "offering_code": dto.get("offering_code"),
        "valid": dto["selectable"] or (dto["current_period"] and dto["venue_confirmed"]),
        "selectable": dto["selectable"],
        "block_reason": dto["block_reason"],
        "offering": dto,
    }


@router.get("/api/venue_trial/offerings/{key}")
def get_offering(key: str) -> dict[str, Any]:
    row = svc.find_offering(key)
    if row is None:
        raise DomainError(f"课程开班选项「{key}」不存在")
    return svc.offering_dto(row)


@router.post("/api/venue_trial/offerings")
def create_offering(payload: EntryPayload) -> dict[str, Any]:
    row = svc.create_offering(payload.values)
    return _ok(f"课程开班条目已登记：{row['offering_code']}", row)


@router.post("/api/venue_trial/offerings/{key}/actions")
def offering_action(key: str, payload: TrialActionRequest) -> dict[str, Any]:
    action = payload.action.strip()
    if action in ("办结公开停收", "停收", "关闭公开报名", "stop-public"):
        row = svc.close_public_enrollment(key)
        return _ok(
            f"「{row.get('场所名称')}·{row.get('周期')}」本期公开停收已办结，公众报名关闭",
            svc.offering_dto(row),
        )
    raise DomainError(f"动作「{action}」不属于课程开班条目可执行范围")


# ---- 场所试选记录（语义化子资源） -------------------------------------------

@router.get("/api/venue_trial/trials")
def list_trials_semantic(request: Request) -> dict[str, Any]:
    page, size = _page_params(request)
    filters = {
        key: value
        for key, value in {
            "徒弟姓名": _q(request, "apprentice", "徒弟姓名", "徒弟"),
            "师傅姓名": _q(request, "master", "师傅姓名", "师傅"),
            "课程名称": _q(request, "course", "课程名称"),
            "场所名称": _q(request, "venue", "场所名称"),
            "周期": _q(request, "cycle", "周期", "学习周期"),
            "offering_code": _q(request, "offering_code"),
            "trial_status": _q(request, "status", "trial_status"),
            "trial_no": _q(request, "trial_no"),
        }.items()
        if value
    }
    items, total = svc.list_trials(filters=filters, page=page, size=size)
    return {"items": items, "total": total, "page": page, "size": size}


@router.get("/api/venue_trial/trials/{key}/validity")
def trial_validity(key: str) -> dict[str, Any]:
    return svc.check_trial_validity(key)


@router.get("/api/venue_trial/trials/{key}")
def get_trial_semantic(key: str) -> dict[str, Any]:
    trial = svc.get_trial(key)
    if trial is None:
        raise DomainError(f"场所试选记录「{key}」不存在")
    return trial


@router.post("/api/venue_trial/trials/{key}/actions")
def trial_action_semantic(key: str, payload: TrialActionRequest) -> dict[str, Any]:
    action = payload.action.strip()
    if action in ("提交归班", "submit", "提交"):
        trial = svc.submit_trial(key)
        return _ok(f"试选记录 {trial['trial_no']} 已提交归班", trial)
    if action in ("取消试选", "取消", "cancel"):
        trial = svc.cancel_trial(key)
        return _ok(f"试选记录 {trial['trial_no']} 已取消", trial)
    raise DomainError(f"动作「{action}」不属于场所试选记录可执行范围")


# ---- 补办课位：资格核对 / 申请 / 报到名单 -----------------------------------

@router.get("/api/venue_trial/makeup/candidates")
def makeup_candidates(request: Request) -> dict[str, Any]:
    return svc.makeup_candidates(
        offering_code=_q(request, "offering_code"),
        trial_no=_q(request, "trial_no", "试选记录编号"),
        course=_q(request, "course", "课程名称"),
        venue=_q(request, "venue", "场所名称"),
        cycle=_q(request, "cycle", "周期"),
        apprentice=_q(request, "apprentice", "徒弟姓名", "申请人姓名"),
    )


@router.get("/api/venue_trial/makeup/applications")
def list_makeup_applications(request: Request) -> dict[str, Any]:
    page, size = _page_params(request)
    items, total = svc.list_applications(
        offering_code=_q(request, "offering_code"), page=page, size=size
    )
    return {"items": items, "total": total, "page": page, "size": size}


@router.post("/api/venue_trial/makeup/applications")
def create_makeup_application(payload: MakeupApplyRequest) -> dict[str, Any]:
    app_row = svc.apply_makeup(payload.merged())
    return _ok(f"补办课位申请已受理：{app_row['apply_no']}", app_row)


@router.post("/api/venue_trial/makeup/roster")
def create_roster(payload: RosterRequest) -> dict[str, Any]:
    roster = svc.generate_roster(
        offering_code=payload.offering_code or "",
        trial_no=payload.trial_no or "",
        course=payload.course or "",
        venue=payload.venue or "",
        cycle=payload.cycle or "",
        operator=payload.operator or "传习所",
        attendance=payload.attendance,
        admit_ref=payload.admit_ref or "",
        remark=payload.remark or "",
    )
    message = (
        f"报到名单 {roster['roster_no']} 已出具，已确认「{roster['admitted_name']}」归班"
        if roster.get("admitted_name")
        else f"报到名单 {roster['roster_no']} 已编制，待确认补办归班学员"
    )
    return _ok(message, roster, roster=roster)


@router.get("/api/venue_trial/rosters")
def list_rosters() -> dict[str, Any]:
    items = svc.list_rosters()
    return {"items": items, "total": len(items)}


@router.get("/api/venue_trial/rosters/{key}")
def get_roster(key: str) -> dict[str, Any]:
    roster = svc.get_roster(key)
    if roster is None:
        raise DomainError(f"报到名单「{key}」不存在")
    return roster


@router.post("/api/venue_trial/rosters/{key}/actions")
def roster_action(key: str, payload: RosterActionRequest) -> dict[str, Any]:
    action = payload.action.strip()
    if action in ("确认补办归班", "确认归班", "确认", "confirm"):
        roster = svc.confirm_roster(
            key, payload.admit_ref or "", operator="传习所"
        )
        return _ok(f"报到名单 {roster['roster_no']} 已确认补办归班", roster, roster=roster)
    if action in ("出具报到名单", "出具", "issue"):
        roster = svc.get_roster(key)
        if roster is None:
            raise DomainError(f"报到名单「{key}」不存在")
        roster["status"] = "已出具"
        return _ok(f"报到名单 {roster['roster_no']} 已出具", roster, roster=roster)
    raise DomainError(f"动作「{action}」不属于报到名单可执行范围")


# ---- 通用资源风格入口（/api/venue_trial） -----------------------------------

@router.get("/api/venue_trial")
def list_venue_trials_generic(request: Request) -> dict[str, Any]:
    return list_trials_semantic(request)


@router.post("/api/venue_trial")
def create_venue_trial_generic(payload: TrialCreateRequest) -> dict[str, Any]:
    trial = svc.create_trial(payload.merged())
    return _ok(f"场所试选记录已登记：{trial['trial_no']}", trial)


@router.get("/api/venue_trial/{key}")
def get_venue_trial_generic(key: str) -> dict[str, Any]:
    trial = svc.get_trial(key)
    if trial is None:
        # 也允许用开班编号直接查选项，方便前端按稳定键回查
        offering = svc.find_offering(key)
        if offering is not None:
            return svc.offering_dto(offering)
        raise DomainError(f"场所试选记录「{key}」不存在")
    return trial


@router.post("/api/venue_trial/{key}/actions")
def venue_trial_action_generic(key: str, payload: TrialActionRequest) -> dict[str, Any]:
    return trial_action_semantic(key, payload)
