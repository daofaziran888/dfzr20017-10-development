"""场所试选领域服务。

核心约定（对应任务中的业务规则）：
1. 一条可检索的课程选项 = 课程名称 × 传习场所 × 开课周期，稳定身份是 offering_code，
   同名课程在甲场/乙场、秋班/春班各自独立，绝不按课程名合并或替换。
2. 公众试选只允许「场所已确认 + 本期 + 公开报名开放」的选项；停收办结后拒绝公众报名。
3. 试选记录始终快照原始 offering_code；翻页、重新查询、有效性核对都锚定原选项。
4. 补办课位在跨模块 sqlite 事务内原子分配，席位计数只增不减，查询不释放席位，
   一个席位最多分配给一名学员。
5. 报到名单按场所试选记录核对「能到原场」的学员后出具，供授徒登记服务端校验实际归班。
"""
from __future__ import annotations

from typing import Any

from app.errors import DomainError
from app.store import store

VENUE_MODULE = "trial_venue"
OFFERING_MODULE = "trial_offering"
TRIAL_MODULE = "venue_trial"
APPLICATION_MODULE = "makeup_application"
ROSTER_MODULE = "checkin_roster"

VENUE_CONFIRMED = "已确认"
PUBLIC_OPEN = "开放"
PUBLIC_CLOSED = "停收"

TRIAL_CREATED = "已试选"
TRIAL_SUBMITTED = "已提交归班"
TRIAL_CONFIRMED = "归班已确认"
TRIAL_FAILED = "归班校验失败"
TRIAL_RESELECT = "待重选"
TRIAL_CANCELLED = "已取消"

APP_APPLIED = "已申请"
APP_VERIFIED = "已核实"
APP_ADMITTED = "已录取"
APP_REJECTED = "未录取"

ROSTER_DRAFT = "编制中"
ROSTER_ISSUED = "已出具"
ROSTER_CHECKED = "已报到"


def now_text() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d %H:%M")


def pick(values: dict[str, Any], *keys: str) -> str:
    """按候选键顺序取第一个非空字符串。"""
    for key in keys:
        value = values.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class VenueTrialService:
    # ---- 基础读取 -------------------------------------------------

    def venues(self) -> list[dict[str, Any]]:
        return store.rows(VENUE_MODULE)

    def offerings(self) -> list[dict[str, Any]]:
        return store.rows(OFFERING_MODULE)

    def trials(self) -> list[dict[str, Any]]:
        return store.rows(TRIAL_MODULE)

    def applications(self) -> list[dict[str, Any]]:
        return store.rows(APPLICATION_MODULE)

    def rosters(self) -> list[dict[str, Any]]:
        return store.rows(ROSTER_MODULE)

    def get_venue(self, key: str) -> dict[str, Any] | None:
        for row in self.venues():
            if str(row.get("id")) == str(key) or row.get("venue_code") == key or row.get("场所名称") == key:
                return row
        return None

    def create_venue(self, values: dict[str, Any]) -> dict[str, Any]:
        """登记试选视角的传习场所；默认即为已确认，可显式传 status 构造未确认场景。"""
        name = pick(values, "场所名称", "venue_name", "venue")
        if not name:
            raise DomainError("缺少场所名称，无法登记传习场所")
        with store.edit(VENUE_MODULE):
            rows = store.rows(VENUE_MODULE)
            code = pick(values, "venue_code", "场所编号")
            existing = next(
                (
                    v
                    for v in rows
                    if v.get("场所名称") == name or (code and v.get("venue_code") == code)
                ),
                None,
            )
            if existing is not None:
                return existing
            new_id = max((as_int(v.get("id")) for v in rows), default=0) + 1
            code = code or f"V-{new_id:02d}"
            status = pick(values, "status", "确认状态") or VENUE_CONFIRMED
            row = {
                "id": new_id,
                "venue_code": code,
                "场所名称": name,
                "场所全称": pick(values, "场所全称") or name,
                "别名": pick(values, "别名"),
                "依托单位": pick(values, "依托单位"),
                "所在地区": pick(values, "所在地区"),
                "status": status,
                "确认状态": status,
                "负责人": pick(values, "负责人"),
                "备注说明": pick(values, "备注说明", "备注"),
            }
            rows.append(row)
            return row

    def find_offering(self, key: Any) -> dict[str, Any] | None:
        """按稳定编号 / id / 身份键解析开班条目；不接受只按课程名解析。"""
        if key is None or str(key).strip() == "":
            return None
        key = str(key).strip()
        for row in self.offerings():
            if (
                row.get("offering_code") == key
                or str(row.get("id")) == key
                or f"{row.get('课程名称','')}@{row.get('场所名称','')}#{row.get('周期','')}" == key
            ):
                return row
        return None

    def find_offerings_by_identity(
        self, *, course: str = "", venue: str = "", cycle: str = ""
    ) -> list[dict[str, Any]]:
        """按 课程+场所+周期 三元组匹配（场所支持名称/全称/别名/编号）。"""
        result = []
        for row in self.offerings():
            if course and course.casefold() not in str(row.get("课程名称", "")).casefold():
                continue
            if cycle:
                cycle_blob = f"{row.get('周期','')}{row.get('学习周期','')}{row.get('开课周期','')}"
                if cycle.casefold() not in cycle_blob.casefold():
                    continue
            if venue:
                venue_blob = "".join(
                    str(row.get(k, ""))
                    for k in ("场所名称", "场所全称", "别名", "venue_code")
                )
                if venue.casefold() not in venue_blob.casefold():
                    continue
            result.append(row)
        return result

    def get_trial(self, key: Any) -> dict[str, Any] | None:
        if key is None:
            return None
        key = str(key).strip()
        return next(
            (
                row
                for row in self.trials()
                if row.get("trial_no") == key or str(row.get("id")) == key
            ),
            None,
        )

    def get_application(self, key: Any) -> dict[str, Any] | None:
        if key is None:
            return None
        key = str(key).strip()
        return next(
            (
                row
                for row in self.applications()
                if row.get("apply_no") == key or str(row.get("id")) == key
            ),
            None,
        )

    def get_roster(self, key: Any) -> dict[str, Any] | None:
        if key is None:
            return None
        key = str(key).strip()
        return next(
            (
                row
                for row in self.rosters()
                if row.get("roster_no") == key or str(row.get("id")) == key
            ),
            None,
        )

    # ---- 检索 DTO 与筛选 -----------------------------------------

    def offering_dto(self, row: dict[str, Any]) -> dict[str, Any]:
        venue = next(
            (
                v
                for v in self.venues()
                if v.get("venue_code") == row.get("venue_code") or v.get("id") == row.get("venue_id")
            ),
            None,
        )
        venue_confirmed = bool(venue and venue.get("status") == VENUE_CONFIRMED)
        current = bool(row.get("本期"))
        public_open = row.get("公开报名状态") == PUBLIC_OPEN and not bool(row.get("停收已办结"))
        makeup_total = as_int(row.get("补办课位总数"))
        makeup_used = as_int(row.get("补办已分配"))
        makeup_remaining = max(0, makeup_total - makeup_used)
        selectable = venue_confirmed and current and public_open

        reasons: list[str] = []
        if not venue_confirmed:
            reasons.append(f"场所「{row.get('场所名称', '')}」尚未确认，不能试选")
        if not current:
            reasons.append(
                f"「{row.get('周期', '')}」是{row.get('期次', '其他期')}的别期名额，"
                "不能作为本期可约"
            )
        if current and not public_open:
            reasons.append(
                f"「{row.get('场所名称', '')}」{row.get('周期', '')}本期公开停收已办结，"
                "公众报名不再开放"
            )

        dto = dict(row)
        dto.update(
            {
                "venue_confirmed": venue_confirmed,
                "current_period": current,
                "public_open": public_open,
                "makeup_total": makeup_total,
                "makeup_allocated": makeup_used,
                "makeup_remaining": makeup_remaining,
                "selectable": selectable,
                "可试选": selectable,
                "block_reason": "；".join(reasons),
                "identity_key": (
                    f"{row.get('课程名称', '')}@{row.get('场所名称', '')}#"
                    f"{row.get('周期', '')}"
                ),
            }
        )
        return dto

    def search_offerings(
        self,
        *,
        course: str = "",
        cycle: str = "",
        period: str = "",
        venue: str = "",
        venue_code: str = "",
        current_only: bool = True,
        selectable_only: bool = False,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(self.offerings())

        if course:
            rows = [r for r in rows if course.casefold() in str(r.get("课程名称", "")).casefold()]
        if cycle:
            rows = [
                r
                for r in rows
                if cycle.casefold()
                in f"{r.get('周期', '')}{r.get('学习周期', '')}{r.get('开课周期', '')}".casefold()
            ]
        if period:
            rows = [
                r
                for r in rows
                if period.casefold()
                in f"{r.get('期次', '')}{r.get('period_code', '')}{r.get('开课周期', '')}".casefold()
            ]
        if venue_code:
            rows = [r for r in rows if r.get("venue_code") == venue_code]
        if venue:
            rows = [
                r
                for r in rows
                if venue.casefold()
                in "".join(
                    str(r.get(k, ""))
                    for k in ("场所名称", "场所全称", "别名", "venue_code")
                ).casefold()
            ]

        dtos = [self.offering_dto(r) for r in rows]
        if current_only:
            dtos = [d for d in dtos if d["current_period"]]
        if selectable_only:
            dtos = [d for d in dtos if d["selectable"]]

        dtos.sort(
            key=lambda d: (
                str(d.get("课程名称", "")),
                str(d.get("venue_code", "")),
                str(d.get("period_code", "")),
                as_int(d.get("id")),
            )
        )
        total = len(dtos)
        start = (max(1, page) - 1) * size
        return dtos[start : start + size], total

    def list_trials(
        self, *, filters: dict[str, str] | None = None, page: int = 1, size: int = 20
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(self.trials())
        filters = filters or {}
        alias = {
            "徒弟姓名": ("徒弟姓名", "apprentice", "徒弟"),
            "师傅姓名": ("师傅姓名", "master", "师傅"),
            "课程名称": ("课程名称", "course"),
            "场所名称": ("场所名称", "venue"),
            "周期": ("周期", "cycle", "学习周期"),
            "offering_code": ("offering_code",),
            "trial_status": ("trial_status", "status"),
            "trial_no": ("trial_no",),
        }
        for key, expected in filters.items():
            expected = (expected or "").strip()
            if not expected:
                continue
            candidates = alias.get(key, (key,))
            rows = [
                r
                for r in rows
                if any(
                    expected.casefold() in str(r.get(field, "")).casefold()
                    for field in candidates
                )
            ]
        rows.sort(key=lambda r: as_int(r.get("id")), reverse=True)
        total = len(rows)
        start = (max(1, page) - 1) * size
        return rows[start : start + size], total

    def list_applications(
        self, *, offering_code: str = "", page: int = 1, size: int = 200
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(self.applications())
        if offering_code:
            rows = [r for r in rows if r.get("offering_code") == offering_code]
        rows.sort(key=lambda r: as_int(r.get("id")))
        total = len(rows)
        start = (max(1, page) - 1) * size
        return rows[start : start + size], total

    def list_rosters(self) -> list[dict[str, Any]]:
        return sorted(self.rosters(), key=lambda r: as_int(r.get("id")))

    # ---- 课程开班条目登记 / 停收 ----------------------------------

    def create_offering(self, values: dict[str, Any]) -> dict[str, Any]:
        course = pick(values, "课程名称", "course")
        if not course:
            raise DomainError("缺少课程名称，无法登记课程开班条目")
        venue_key = pick(values, "venue_code", "场所编号") or pick(
            values, "场所名称", "venue", "场所"
        )
        venue = self.get_venue(venue_key) if venue_key else None
        if venue is None:
            raise DomainError("课程必须挂在已登记的传习场所（trial_venue）下")
        cycle = pick(values, "周期", "cycle", "学习周期") or "秋班"
        period = pick(values, "期次", "period") or f"{cycle}期"
        current_raw = str(values.get("本期", "true")).strip().lower()
        current = current_raw not in ("false", "0", "否", "no")

        with store.edit(OFFERING_MODULE):
            rows = store.rows(OFFERING_MODULE)
            new_id = max((as_int(r.get("id")) for r in rows), default=0) + 1
            code = pick(values, "offering_code") or (
                f"OFR-{venue.get('venue_code', 'V')}-{new_id:04d}"
            )
            if any(r.get("offering_code") == code for r in rows):
                raise DomainError(f"开班编号「{code}」已存在")
            row = {
                "id": new_id,
                "offering_code": code,
                "课程名称": course,
                "venue_id": venue.get("id"),
                "venue_code": venue.get("venue_code", ""),
                "场所名称": venue.get("场所名称", ""),
                "场所全称": venue.get("场所全称", ""),
                "周期": cycle,
                "学习周期": cycle,
                "开课周期": pick(values, "开课周期") or period,
                "期次": period,
                "period_code": pick(values, "period_code"),
                "本期": current,
                "开课日期": pick(values, "开课日期"),
                "结课日期": pick(values, "结课日期"),
                "课程状态": "开班中",
                "公开报名状态": pick(values, "公开报名状态") or PUBLIC_OPEN,
                "停收已办结": False,
                "停收时间": "",
                "公开名额": as_int(values.get("公开名额"), 20),
                "公开已约": as_int(values.get("公开已约"), 0),
                "补办课位总数": as_int(values.get("补办课位总数"), 0),
                "补办已分配": 0,
                "课位性质": pick(values, "课位性质") or "公开报名",
                "备注说明": pick(values, "备注说明", "备注"),
            }
            rows.append(row)
            return row

    def close_public_enrollment(self, key: str) -> dict[str, Any]:
        """办结某课程选项的本期公开停收；之后公众试选/报名一律拒绝。"""
        with store.edit(OFFERING_MODULE):
            row = self.find_offering(key)
            if row is None:
                raise DomainError(f"课程开班选项「{key}」不存在")
            row["公开报名状态"] = PUBLIC_CLOSED
            row["停收已办结"] = True
            row["停收时间"] = now_text()
            row["课程状态"] = "已办结公开停收"
            return row

    # ---- 公众试选登记 ---------------------------------------------

    def create_trial(self, values: dict[str, Any]) -> dict[str, Any]:
        apprentice = pick(values, "徒弟姓名", "apprentice", "徒弟", "学员姓名")
        master = pick(values, "师傅姓名", "master", "master_name", "师傅")
        if not apprentice:
            raise DomainError("缺少徒弟姓名，无法登记场所试选记录")

        offering_key = pick(
            values, "offering_code", "offering_id", "offering", "开班编号", "选项编号", "试选选项"
        )
        course = pick(values, "课程名称", "course", "课程")
        venue = pick(values, "场所名称", "venue", "venue_name", "场所", "传习所")
        cycle = pick(values, "周期", "cycle", "学习周期", "开课周期", "班期")

        offering = self._resolve_for_selection(offering_key, course, venue, cycle)
        dto = self.offering_dto(offering)
        if not dto["selectable"]:
            # 服务端硬性闸门：停收/未确认场所/别期名额都不能发起公众试选
            raise DomainError(dto["block_reason"] or "该课程选项当前不可试选")

        with store.edit(TRIAL_MODULE):
            rows = store.rows(TRIAL_MODULE)
            existing = next(
                (
                    r
                    for r in rows
                    if r.get("徒弟姓名") == apprentice
                    and r.get("offering_code") == offering["offering_code"]
                    and r.get("trial_status") != TRIAL_CANCELLED
                ),
                None,
            )
            if existing is not None:
                return existing

            new_id = max((as_int(r.get("id")) for r in rows), default=0) + 1
            trial = {
                "id": new_id,
                "trial_no": f"SX-2026-{new_id:04d}",
                "课程名称": offering.get("课程名称", ""),
                "offering_id": offering.get("id"),
                "offering_code": offering["offering_code"],
                "venue_id": offering.get("venue_id"),
                "venue_code": offering.get("venue_code", ""),
                "场所名称": offering.get("场所名称", ""),
                "场所全称": offering.get("场所全称", ""),
                "周期": offering.get("周期", ""),
                "学习周期": offering.get("周期", ""),
                "开课周期": offering.get("开课周期", ""),
                "期次": offering.get("期次", ""),
                "period_code": offering.get("period_code", ""),
                "师傅姓名": master,
                "徒弟姓名": apprentice,
                "trial_status": TRIAL_CREATED,
                "status": TRIAL_CREATED,
                "pending": True,
                "abnormal": False,
                "归班状态": "待提交",
                "归班校验状态": "待校验",
                "来源渠道": "师傅登记授徒时试选",
                "可到原场": str(values.get("可到原场", "true")).lower() not in ("false", "0", "否"),
                "到场确认": "未确认",
                "补办资格": "",
                "补办资格依据": "",
                "报到名单编号": "",
                "创建时间": now_text(),
                "提交归班时间": "",
                "备注说明": pick(values, "备注说明", "备注", "remark"),
            }
            rows.append(trial)
            return trial

    def _resolve_for_selection(
        self, offering_key: str, course: str, venue: str, cycle: str
    ) -> dict[str, Any]:
        if offering_key:
            offering = self.find_offering(offering_key)
            if offering is None:
                raise DomainError(f"找不到稳定编号为「{offering_key}」的课程开班选项")
            return offering
        if course and venue and cycle:
            matches = self.find_offerings_by_identity(course=course, venue=venue, cycle=cycle)
            if not matches:
                raise DomainError(
                    f"未找到「{course}」在「{venue}」「{cycle}」的开班选项，请先检索确认"
                )
            if len(matches) > 1:
                codes = "、".join(m.get("offering_code", "") for m in matches)
                raise DomainError(
                    "同名课程在多个场所/周期存在，请用稳定的开班编号 offering_code 选定，"
                    f"不能只按课程名选择（候选：{codes}）"
                )
            return matches[0]
        raise DomainError("请指定课程选项：提供 offering_code，或同时提供课程名称、场所、开课周期")

    def submit_trial(self, trial_key: str) -> dict[str, Any]:
        with store.edit(TRIAL_MODULE):
            trial = self.get_trial(trial_key)
            if trial is None:
                raise DomainError(f"场所试选记录「{trial_key}」不存在")
            if trial.get("trial_status") == TRIAL_CANCELLED:
                raise DomainError("已取消的试选记录不能提交归班")
            trial["trial_status"] = TRIAL_SUBMITTED
            trial["status"] = TRIAL_SUBMITTED
            trial["归班状态"] = "已提交"
            trial["提交归班时间"] = now_text()
            return trial

    def cancel_trial(self, trial_key: str) -> dict[str, Any]:
        with store.edit(TRIAL_MODULE):
            trial = self.get_trial(trial_key)
            if trial is None:
                raise DomainError(f"场所试选记录「{trial_key}」不存在")
            if trial.get("报到名单编号"):
                raise DomainError("该试选已进入报到名单/归班确认，不能取消；席位按名单锁定")
            trial["trial_status"] = TRIAL_CANCELLED
            trial["status"] = TRIAL_CANCELLED
            return trial

    # ---- 原选项有效性核对（锚定原 offering_code） ------------------

    def check_trial_validity(self, trial_key: str) -> dict[str, Any]:
        trial = self.get_trial(trial_key)
        if trial is None:
            raise DomainError(f"场所试选记录「{trial_key}」不存在")

        # 关键：永远用试选记录快照里的稳定编号找回原选项，不按课程名重新匹配
        offering = self.find_offering(trial.get("offering_code"))
        dto = self.offering_dto(offering) if offering else None

        same_name_alternatives: list[dict[str, Any]] = []
        if offering:
            for other in self.find_offerings_by_identity(
                course=trial.get("课程名称", ""), cycle=trial.get("周期", "")
            ):
                if other.get("offering_code") != offering.get("offering_code"):
                    same_name_alternatives.append(self.offering_dto(other))

        reasons: list[str] = []
        if dto is None:
            reasons.append("原开班选项已被删除或编号失效")
        else:
            if not dto["venue_confirmed"]:
                reasons.append(f"原场所「{trial.get('场所名称')}」已不是已确认状态")
            if not dto["current_period"]:
                reasons.append("原选项已不属于本期开课周期")
            if not dto["public_open"] and dto["makeup_remaining"] <= 0 and not trial.get("报到名单编号"):
                reasons.append("原场所本期公开停收且补办课位已无剩余")

        already_roster = bool(trial.get("报到名单编号"))
        identity_matches = bool(
            offering
            and offering.get("venue_code") == trial.get("venue_code")
            and offering.get("周期") == trial.get("周期")
            and offering.get("课程名称") == trial.get("课程名称")
        )
        makeup_available = bool(dto and (dto["makeup_remaining"] > 0 or already_roster))
        valid = bool(
            dto
            and identity_matches
            and dto["venue_confirmed"]
            and dto["current_period"]
            and (dto["public_open"] or makeup_available or trial.get("trial_status") == TRIAL_CONFIRMED)
        )
        if valid:
            if dto and not dto["public_open"]:
                message = (
                    f"原选项仍可核对：{trial.get('场所名称')}·{trial.get('周期')}公开已停收，"
                    "但可凭原场试选记录走保护单位补办课位"
                )
            else:
                message = f"原选项仍有效：{trial.get('课程名称')}在{trial.get('场所名称')}的{trial.get('周期')}仍为本期已确认开放选项"
        else:
            message = "原选项已失效或不可继续办理，请凭原试选记录重新核对，不能换成同名场所结果"

        return {
            "trial_no": trial.get("trial_no"),
            "valid": valid,
            "identity_matches": identity_matches,
            "message": message,
            "reasons": reasons,
            "original_option": {
                "offering_code": trial.get("offering_code"),
                "课程名称": trial.get("课程名称"),
                "venue_code": trial.get("venue_code"),
                "场所名称": trial.get("场所名称"),
                "周期": trial.get("周期"),
                "期次": trial.get("期次"),
                "徒弟姓名": trial.get("徒弟姓名"),
                "trial_status": trial.get("trial_status"),
                "报到名单编号": trial.get("报到名单编号", ""),
            },
            "current_offering": dto,
            "same_name_alternatives": same_name_alternatives,
        }

    # ---- 补办资格核对（按原场 + 开课周期） ------------------------

    def resolve_offering_for_makeup(
        self,
        *,
        offering_code: str = "",
        trial_no: str = "",
        course: str = "",
        venue: str = "",
        cycle: str = "",
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """返回 (offering, trial)。给了 trial_no 时一律以试选记录的原场原周期为准。"""
        trial = self.get_trial(trial_no) if trial_no else None
        if trial is not None:
            return self.find_offering(trial.get("offering_code")), trial
        if offering_code:
            return self.find_offering(offering_code), None
        matches = self.find_offerings_by_identity(course=course, venue=venue, cycle=cycle)
        if len(matches) == 1:
            return matches[0], None
        if len(matches) > 1:
            raise DomainError("同名课程存在多个场所/周期，请提供 offering_code 或 trial_no 精确核对")
        return None, None

    def makeup_candidates(
        self,
        *,
        offering_code: str = "",
        trial_no: str = "",
        course: str = "",
        venue: str = "",
        cycle: str = "",
        apprentice: str = "",
    ) -> dict[str, Any]:
        offering, anchor_trial = self.resolve_offering_for_makeup(
            offering_code=offering_code, trial_no=trial_no, course=course, venue=venue, cycle=cycle
        )
        if offering is None:
            raise DomainError("未找到对应的本期课程开班条目，无法核对补办课位")
        code = offering["offering_code"]
        dto = self.offering_dto(offering)

        trial_candidates: list[dict[str, Any]] = []
        for t in self.trials():
            if t.get("offering_code") != code:
                continue
            if t.get("trial_status") == TRIAL_CANCELLED:
                continue
            if apprentice and apprentice != t.get("徒弟姓名"):
                continue
            eligible = t.get("trial_status") in (
                TRIAL_CREATED,
                TRIAL_SUBMITTED,
                TRIAL_CONFIRMED,
            ) and bool(t.get("可到原场", True))
            trial_candidates.append(
                {
                    "ref_type": "trial",
                    "ref_no": t.get("trial_no"),
                    "name": t.get("徒弟姓名"),
                    "master": t.get("师傅姓名"),
                    "eligible": eligible,
                    "资格": t.get("补办资格", "") or ("符合" if eligible else "不符合"),
                    "资格依据": t.get("补办资格依据", "")
                    or "按原场和开课周期核对到有效场所试选记录",
                    "able_to_attend_original_venue": bool(t.get("可到原场", True)),
                    "trial_status": t.get("trial_status"),
                    "roster_no": t.get("报到名单编号", ""),
                    "venue": t.get("场所名称"),
                    "cycle": t.get("周期"),
                }
            )

        application_candidates: list[dict[str, Any]] = []
        for a in self.applications():
            if a.get("offering_code") != code:
                continue
            if apprentice and apprentice != a.get("申请人姓名"):
                continue
            application_candidates.append(
                {
                    "ref_type": "application",
                    "ref_no": a.get("apply_no"),
                    "name": a.get("申请人姓名"),
                    "identity": a.get("身份", ""),
                    "evidence_type": a.get("凭证类型", ""),
                    "evidence_no": a.get("召回单号") or a.get("凭证编号", ""),
                    "eligible": a.get("申请状态") != APP_REJECTED,
                    "able_to_attend_original_venue": bool(a.get("可到原场", True)),
                    "application_status": a.get("申请状态"),
                }
            )

        return {
            "offering": dto,
            "seat": {
                "makeup_total": dto["makeup_total"],
                "makeup_allocated": dto["makeup_allocated"],
                "makeup_remaining": dto["makeup_remaining"],
            },
            "trial_candidates": trial_candidates,
            "application_candidates": application_candidates,
            "anchor_trial_no": anchor_trial.get("trial_no") if anchor_trial else "",
            "message": self._makeup_summary(dto, trial_candidates, application_candidates),
        }

    @staticmethod
    def _makeup_summary(dto, trials, apps) -> str:
        if dto["makeup_total"] <= 0:
            return "该开班条目没有保护单位补办课位"
        if dto["makeup_remaining"] <= 0:
            return f"补办席已分配（{dto['makeup_allocated']}/{dto['makeup_total']}），席位已确认，不可重复分配"
        names = "、".join(
            c["name"] for c in [*trials, *apps] if c.get("eligible")
        ) or "无符合条件学员"
        return f"原场{dto.get('场所名称')}·{dto.get('周期')}剩余补办席 {dto['makeup_remaining']} 席；可核对学员：{names}"

    def apply_makeup(self, values: dict[str, Any]) -> dict[str, Any]:
        applicant = pick(values, "申请人姓名", "applicant", "name", "徒弟姓名")
        if not applicant:
            raise DomainError("缺少补办申请人姓名")
        offering_code = pick(values, "offering_code", "offering_id", "offering")
        trial_no = pick(values, "trial_no", "试选记录编号")
        course = pick(values, "课程名称", "course")
        venue = pick(values, "场所名称", "venue")
        cycle = pick(values, "周期", "cycle")
        offering, trial = self.resolve_offering_for_makeup(
            offering_code=offering_code,
            trial_no=trial_no,
            course=course,
            venue=venue,
            cycle=cycle,
        )
        if offering is None:
            raise DomainError("补办申请必须对应一条精确的原场+开课周期开班条目")
        code = offering["offering_code"]

        evidence_type = pick(values, "凭证类型", "evidence_type") or (
            "场所试选记录" if trial else "补办申请"
        )
        evidence_no = pick(values, "凭证编号", "召回单号", "evidence_no") or (
            trial.get("trial_no", "") if trial else ""
        )
        identity = pick(values, "身份", "identity") or (
            "师傅登记学员" if trial else "申请人"
        )
        if evidence_type == "召回单" and not evidence_no:
            raise DomainError("持召回单申请必须填写召回单号")
        if trial is not None:
            if trial.get("offering_code") != code:
                raise DomainError("试选记录与所选开班条目不是同一原场/周期，不能串用")
            if trial.get("徒弟姓名") and trial["徒弟姓名"] != applicant:
                raise DomainError(
                    f"试选记录学员为「{trial['徒弟姓名']}」，与申请人「{applicant}」不一致"
                )

        with store.edit(APPLICATION_MODULE):
            rows = store.rows(APPLICATION_MODULE)
            existing = next(
                (
                    r
                    for r in rows
                    if r.get("offering_code") == code
                    and r.get("申请人姓名") == applicant
                    and r.get("申请状态") in (APP_APPLIED, APP_VERIFIED, APP_ADMITTED)
                ),
                None,
            )
            if existing is not None:
                return existing
            new_id = max((as_int(r.get("id")) for r in rows), default=0) + 1
            app_row = {
                "id": new_id,
                "apply_no": f"BM-2026-{new_id:04d}",
                "offering_code": code,
                "offering_id": offering.get("id"),
                "课程名称": offering.get("课程名称", ""),
                "venue_code": offering.get("venue_code", ""),
                "场所名称": offering.get("场所名称", ""),
                "周期": offering.get("周期", ""),
                "期次": offering.get("期次", ""),
                "申请人姓名": applicant,
                "身份": identity,
                "凭证类型": evidence_type,
                "凭证编号": evidence_no,
                "召回单号": evidence_no if evidence_type == "召回单" else "",
                "申请类型": "保护单位补办课位",
                "可到原场": str(values.get("可到原场", "true")).lower() not in ("false", "0", "否"),
                "申请状态": APP_APPLIED,
                "status": APP_APPLIED,
                "pending": True,
                "abnormal": False,
                "申请时间": now_text(),
                "报到名单编号": "",
                "备注说明": pick(values, "备注说明", "remark"),
            }
            rows.append(app_row)
            return app_row

    # ---- 报到名单与席位原子分配 -----------------------------------

    @staticmethod
    def _seat_holder(rosters: list[dict[str, Any]], code: str) -> str:
        for roster in rosters:
            if roster.get("offering_code") != code:
                continue
            for member in roster.get("members", []):
                if member.get("allocated") and member.get("归班确认") == "已确认":
                    return member.get("name", "?")
        return "其他学员"

    def _collect_candidates(
        self,
        trials: list[dict[str, Any]],
        apps: list[dict[str, Any]],
        code: str,
        attendance: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        attendance_map: dict[str, bool] = {}
        for item in attendance or []:
            if not isinstance(item, dict):
                continue
            able = item.get("able", item.get("可到原场", True))
            able = able not in (False, "false", "0", "否", "False")
            for ref_key in ("ref", "ref_no", "trial_no", "apply_no", "ref_no"):
                ref = item.get(ref_key)
                if ref:
                    attendance_map[str(ref)] = bool(able)
            if item.get("name"):
                attendance_map[f"name:{item['name']}"] = bool(able)

        def is_able(ref_no: str, name: str, default: Any) -> bool:
            able = bool(default)
            if f"name:{name}" in attendance_map:
                able = attendance_map[f"name:{name}"]
            if ref_no in attendance_map:
                able = attendance_map[ref_no]
            return able

        candidates: list[dict[str, Any]] = []
        seen: set[str] = set()
        for t in trials:
            if t.get("offering_code") != code or t.get("trial_status") == TRIAL_CANCELLED:
                continue
            name = str(t.get("徒弟姓名", ""))
            if not name or name in seen:
                continue
            if not is_able(t.get("trial_no", ""), name, t.get("可到原场", True)):
                continue
            seen.add(name)
            candidates.append(
                {
                    "ref_type": "trial",
                    "ref_no": t.get("trial_no", ""),
                    "record_id": t.get("id"),
                    "name": name,
                    "master": t.get("师傅姓名", ""),
                    "evidence_type": "场所试选记录",
                    "evidence_no": t.get("trial_no", ""),
                    "source_status": t.get("trial_status", ""),
                }
            )
        for a in apps:
            if a.get("offering_code") != code or a.get("申请状态") == APP_REJECTED:
                continue
            name = str(a.get("申请人姓名", ""))
            if not name:
                continue
            if name in seen:
                # 同一学员同时有试选记录和补办申请，合并到试选候选并保留凭证
                for c in candidates:
                    if c["name"] == name:
                        c.setdefault("extra_refs", []).append(
                            {
                                "ref_type": "application",
                                "ref_no": a.get("apply_no", ""),
                                "evidence_type": a.get("凭证类型", ""),
                                "evidence_no": a.get("召回单号") or a.get("凭证编号", ""),
                            }
                        )
                continue
            if not is_able(a.get("apply_no", ""), name, a.get("可到原场", True)):
                continue
            seen.add(name)
            candidates.append(
                {
                    "ref_type": "application",
                    "ref_no": a.get("apply_no", ""),
                    "record_id": a.get("id"),
                    "name": name,
                    "master": "",
                    "evidence_type": a.get("凭证类型", "补办申请"),
                    "evidence_no": a.get("召回单号") or a.get("凭证编号", ""),
                    "source_status": a.get("申请状态", ""),
                }
            )
        return candidates

    @staticmethod
    def _find_candidate(candidates: list[dict[str, Any]], admit_ref: str) -> dict[str, Any] | None:
        ref = str(admit_ref).strip()
        return next(
            (
                c
                for c in candidates
                if c["ref_no"] == ref
                or c["name"] == ref
                or str(c.get("record_id")) == ref
            ),
            None,
        )

    def _build_members(
        self, candidates: list[dict[str, Any]], admitted: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
        members = []
        for c in candidates:
            is_admitted = admitted is not None and c["name"] == admitted["name"]
            members.append(
                {
                    "ref_type": c["ref_type"],
                    "ref_no": c["ref_no"],
                    "name": c["name"],
                    "师傅姓名": c.get("master", ""),
                    "凭证类型": c.get("evidence_type", ""),
                    "凭证编号": c.get("evidence_no", ""),
                    "可到原场": True,
                    "到场确认": "传习所已核对能到原场",
                    "allocated": is_admitted,
                    "席位": "保护单位补办课位" if is_admitted else "",
                    "归班确认": "已确认" if is_admitted else "待确认",
                    "报到状态": "已列入报到名单" if is_admitted else "待确认归班",
                }
            )
        return members

    def _apply_allocation_mutations(
        self,
        db: Any,
        *,
        code: str,
        offerings: list[dict[str, Any]],
        offering: dict[str, Any],
        trials: list[dict[str, Any]],
        apps: list[dict[str, Any]],
        rosters: list[dict[str, Any]],
        roster: dict[str, Any],
        admitted: dict[str, Any],
    ) -> None:
        """在已开启的事务内把唯一席位原子落到 admitted 学员及关联记录上。"""
        total = as_int(offering.get("补办课位总数"))
        used = as_int(offering.get("补办已分配"))
        if used >= total:
            holder = self._seat_holder(rosters, code)
            raise DomainError(
                f"该席保护单位补办课位已确认给「{holder}」，一席不能分给两人；"
                "重复查询或重复办理不会释放已确认席位"
            )
        offering["补办已分配"] = used + 1
        store.save_blob(db, OFFERING_MODULE, offerings)

        roster["status"] = ROSTER_ISSUED
        roster["admitted_name"] = admitted["name"]
        roster["seat_allocated_after"] = used + 1
        for member in roster.get("members", []):
            if member.get("name") == admitted["name"]:
                member["allocated"] = True
                member["归班确认"] = "已确认"
                member["报到状态"] = "已列入报到名单"
                member["席位"] = "保护单位补办课位"

        for t in trials:
            if t.get("offering_code") != code:
                continue
            if t.get("trial_no") == admitted["ref_no"] or (
                admitted["ref_type"] == "trial" and t.get("id") == admitted.get("record_id")
            ) or t.get("徒弟姓名") == admitted["name"] and admitted["ref_type"] == "trial":
                t["trial_status"] = TRIAL_CONFIRMED
                t["status"] = TRIAL_CONFIRMED
                t["归班状态"] = "已确认"
                t["归班校验状态"] = "报到名单已确认"
                t["报到名单编号"] = roster["roster_no"]
                t["备注说明"] = (
                    str(t.get("备注说明", ""))
                    + f" [补办归班已确认：{roster['roster_no']}，原场{offering.get('场所名称')}·{offering.get('周期')}]"
                ).strip()
        store.save_blob(db, TRIAL_MODULE, trials)

        for a in apps:
            if a.get("offering_code") != code:
                continue
            if a.get("apply_no") == admitted["ref_no"] or (
                admitted["ref_type"] == "application" and a.get("id") == admitted.get("record_id")
            ) or a.get("申请人姓名") == admitted["name"]:
                a["申请状态"] = APP_ADMITTED
                a["status"] = APP_ADMITTED
                a["报到名单编号"] = roster["roster_no"]
            elif a.get("申请状态") in (APP_APPLIED, APP_VERIFIED):
                a["申请状态"] = APP_REJECTED
                a["status"] = APP_REJECTED
                a["备注说明"] = (
                    str(a.get("备注说明", "")) + f" [同一补办席已确认给「{admitted['name']}」]"
                ).strip()
        store.save_blob(db, APPLICATION_MODULE, apps)
        store.save_blob(db, ROSTER_MODULE, rosters)

    @staticmethod
    def _replace(rows: list[dict[str, Any]], updated: dict[str, Any]) -> list[dict[str, Any]]:
        for i, row in enumerate(rows):
            if row.get("id") == updated.get("id"):
                rows[i] = updated
                break
        return rows

    def generate_roster(
        self,
        *,
        offering_code: str = "",
        trial_no: str = "",
        course: str = "",
        venue: str = "",
        cycle: str = "",
        operator: str = "传习所",
        attendance: list[dict[str, Any]] | None = None,
        admit_ref: str = "",
        remark: str = "",
    ) -> dict[str, Any]:
        """传习所办理本期补办课位：核对能到原场的试选学员，出具报到名单。

        传 admit_ref 时在同一事务内原子确认唯一席位；不传则出具待确认名单。
        """
        with store.transaction() as db:
            offerings = store.load_blob(db, OFFERING_MODULE)
            trials = store.load_blob(db, TRIAL_MODULE)
            apps = store.load_blob(db, APPLICATION_MODULE)
            rosters = store.load_blob(db, ROSTER_MODULE)

            offering = self._resolve_offering_in(
                offerings,
                offering_code=offering_code,
                trial_no=trial_no,
                course=course,
                venue=venue,
                cycle=cycle,
                trials=trials,
            )
            if offering is None:
                raise DomainError("未找到对应的本期课程开班条目，无法办理补办课位")
            code = offering["offering_code"]
            if as_int(offering.get("补办课位总数")) <= 0:
                raise DomainError(f"「{offering.get('场所名称')}·{offering.get('周期')}」没有保护单位补办课位")
            if admit_ref and as_int(offering.get("补办已分配")) >= as_int(
                offering.get("补办课位总数")
            ):
                holder = self._seat_holder(rosters, code)
                raise DomainError(
                    f"该席保护单位补办课位已确认给「{holder}」，一席不能分给两人；"
                    "重复查询或重复办理不会释放已确认席位"
                )

            candidates = self._collect_candidates(trials, apps, code, attendance)
            if not candidates:
                raise DomainError("没有按场所试选记录核对到能到原场的学员，无法出具报到名单")

            admitted = self._find_candidate(candidates, admit_ref) if admit_ref else None
            if admit_ref and admitted is None:
                raise DomainError(
                    f"指定补办学员「{admit_ref}」不在按原场核对的可到名单中，不能确认归班"
                )
            if admitted is not None and as_int(offering.get("补办已分配")) >= as_int(
                offering.get("补办课位总数")
            ):
                holder = self._seat_holder(rosters, code)
                raise DomainError(
                    f"该补办席已确认给「{holder}」，一席不能分给两人；重复办理不会释放席位"
                )

            roster_id = max((as_int(r.get("id")) for r in rosters), default=0) + 1
            roster_no = f"RD-2026-{roster_id:04d}"
            roster = {
                "id": roster_id,
                "roster_no": roster_no,
                "roster_type": "保护单位补办课位报到名单",
                "offering_code": code,
                "offering_id": offering.get("id"),
                "课程名称": offering.get("课程名称", ""),
                "venue_code": offering.get("venue_code", ""),
                "场所名称": offering.get("场所名称", ""),
                "场所全称": offering.get("场所全称", ""),
                "周期": offering.get("周期", ""),
                "期次": offering.get("期次", ""),
                "operator": operator,
                "status": ROSTER_ISSUED if admitted else ROSTER_DRAFT,
                "出具时间": now_text(),
                "seat_total": as_int(offering.get("补办课位总数")),
                "seat_allocated_after": as_int(offering.get("补办已分配")),
                "members": self._build_members(candidates, admitted),
                "candidate_count": len(candidates),
                "admitted_name": admitted["name"] if admitted else "",
                "remark": remark,
                "备注说明": "按场所试选记录核对原场与开课周期，确认能到原场的学员后出具报到名单。",
            }
            rosters.append(roster)
            store.save_blob(db, ROSTER_MODULE, rosters)

            if admitted is not None:
                self._apply_allocation_mutations(
                    db,
                    code=code,
                    offerings=offerings,
                    offering=offering,
                    trials=trials,
                    apps=apps,
                    rosters=rosters,
                    roster=roster,
                    admitted=admitted,
                )
            return roster

    def confirm_roster(self, roster_key: str, admit_ref: str, operator: str = "传习所") -> dict[str, Any]:
        """对已出具的待确认名单执行唯一席位确认（原子）。"""
        if not admit_ref:
            raise DomainError("请指定要确认补办归班的学员（admit_ref）")
        with store.transaction() as db:
            rosters = store.load_blob(db, ROSTER_MODULE)
            roster = next(
                (
                    r
                    for r in rosters
                    if r.get("roster_no") == roster_key or str(r.get("id")) == str(roster_key)
                ),
                None,
            )
            if roster is None:
                raise DomainError(f"报到名单「{roster_key}」不存在")
            if any(m.get("allocated") and m.get("归班确认") == "已确认" for m in roster.get("members", [])):
                holder = self._seat_holder(rosters, roster["offering_code"])
                raise DomainError(
                    f"名单「{roster.get('roster_no')}」已确认「{holder}」归班，不能重复分配"
                )

            offerings = store.load_blob(db, OFFERING_MODULE)
            offering = next(
                (o for o in offerings if o.get("offering_code") == roster.get("offering_code")),
                None,
            )
            if offering is None:
                raise DomainError("名单对应的开班条目不存在")
            if as_int(offering.get("补办已分配")) >= as_int(offering.get("补办课位总数")):
                holder = self._seat_holder(rosters, roster["offering_code"])
                raise DomainError(f"补办席已确认给「{holder}」，一席不能分给两人")

            candidates = [
                {
                    "ref_type": m.get("ref_type", "trial"),
                    "ref_no": m.get("ref_no", ""),
                    "record_id": None,
                    "name": m.get("name", ""),
                    "master": m.get("师傅姓名", ""),
                    "evidence_type": m.get("凭证类型", ""),
                    "evidence_no": m.get("凭证编号", ""),
                }
                for m in roster.get("members", [])
            ]
            admitted = self._find_candidate(candidates, admit_ref)
            if admitted is None:
                raise DomainError(f"学员「{admit_ref}」不在该报到名单中")

            trials = store.load_blob(db, TRIAL_MODULE)
            apps = store.load_blob(db, APPLICATION_MODULE)
            self._apply_allocation_mutations(
                db,
                code=roster["offering_code"],
                offerings=offerings,
                offering=offering,
                trials=trials,
                apps=apps,
                rosters=rosters,
                roster=roster,
                admitted=admitted,
            )
            roster["operator"] = operator
            roster["确认时间"] = now_text()
            return roster

    def _resolve_offering_in(
        self,
        offerings: list[dict[str, Any]],
        *,
        offering_code: str,
        trial_no: str,
        course: str,
        venue: str,
        cycle: str,
        trials: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if trial_no:
            trial = next(
                (t for t in trials if t.get("trial_no") == trial_no or str(t.get("id")) == trial_no),
                None,
            )
            if trial is None:
                raise DomainError(f"场所试选记录「{trial_no}」不存在")
            return next(
                (o for o in offerings if o.get("offering_code") == trial.get("offering_code")),
                None,
            )
        if offering_code:
            key = str(offering_code).strip()
            return next(
                (
                    o
                    for o in offerings
                    if o.get("offering_code") == key or str(o.get("id")) == key
                ),
                None,
            )
        matches = [
            o
            for o in offerings
            if (not course or course.casefold() in str(o.get("课程名称", "")).casefold())
            and (
                not cycle
                or cycle.casefold()
                in f"{o.get('周期','')}{o.get('学习周期','')}{o.get('开课周期','')}".casefold()
            )
            and (
                not venue
                or venue.casefold()
                in "".join(str(o.get(k, "")) for k in ("场所名称", "场所全称", "别名", "venue_code")).casefold()
            )
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise DomainError("同名课程存在多个场所/周期，请提供 offering_code 或 trial_no 精确办理")
        return None

    # ---- 授徒工作台服务端关联名单校验 ------------------------------

    def validate_training_association(
        self, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str | None]:
        """授徒登记时校验试选记录与报到名单，确认实际归班到原场原周期。

        返回 (context, error)；无任何名单关联时返回 (None, None)，保持原有登记流程。
        """
        trial_ref = pick(values, "试选记录编号", "trial_no", "trial_id", "试选编号")
        roster_ref = pick(values, "报到名单编号", "roster_no", "roster_id", "名单编号")
        if not trial_ref and not roster_ref:
            return None, None

        apprentice = pick(values, "徒弟姓名", "apprentice")
        trial = self.get_trial(trial_ref) if trial_ref else None
        roster = self.get_roster(roster_ref) if roster_ref else None

        if trial_ref and trial is None:
            return None, f"关联的场所试选记录「{trial_ref}」不存在，无法校验实际归班"
        if roster_ref and roster is None:
            return None, f"关联的报到名单「{roster_ref}」不存在，请先在传习所办理本期补办课位并出具名单"

        if trial is None and roster is not None:
            member = next(
                (m for m in roster.get("members", []) if m.get("name") == apprentice),
                None,
            )
            if member and member.get("ref_type") == "trial":
                trial = self.get_trial(member.get("ref_no"))

        if trial is None:
            return None, "授徒登记必须关联一条按原场与开课周期绑定的场所试选记录"

        if apprentice and trial.get("徒弟姓名") and apprentice != trial["徒弟姓名"]:
            return None, (
                f"授徒徒弟「{apprentice}」与试选记录学员「{trial.get('徒弟姓名')}」不一致，"
                "不能凭该名单登记"
            )

        if roster is None:
            linked_no = trial.get("报到名单编号", "")
            if linked_no:
                roster = self.get_roster(linked_no)
            if roster is None:
                for candidate in reversed(self.list_rosters()):
                    if candidate.get("offering_code") != trial.get("offering_code"):
                        continue
                    if any(
                        m.get("name") == trial.get("徒弟姓名")
                        and m.get("归班确认") == "已确认"
                        for m in candidate.get("members", [])
                    ):
                        roster = candidate
                        break

        if roster is None:
            return None, (
                f"学员「{trial.get('徒弟姓名')}」尚未进入按原场出具的报到名单；"
                "校验失败，原申请留待重选，不能改到同名场所"
            )

        if roster.get("offering_code") != trial.get("offering_code"):
            return None, (
                "报到名单与试选记录绑定的开班条目不一致；"
                "同名课程在其他传习所的结果不能替代原场归班"
            )

        member = next(
            (m for m in roster.get("members", []) if m.get("name") == trial.get("徒弟姓名")),
            None,
        )
        if member is None or not member.get("allocated") or member.get("归班确认") != "已确认":
            return None, (
                f"报到名单「{roster.get('roster_no')}」中没有「{trial.get('徒弟姓名')}」"
                "已确认的补办归班席位；校验失败，原申请留待重选，不能改到同名场所"
            )

        venue_input = pick(values, "归班场所", "场所名称", "venue")
        cycle_input = pick(values, "学习周期", "周期", "开课周期")
        if venue_input and venue_input not in (
            trial.get("场所名称", ""),
            trial.get("场所全称", ""),
            trial.get("venue_code", ""),
            roster.get("场所名称", ""),
        ):
            return None, (
                f"登记场所「{venue_input}」与试选原场「{trial.get('场所名称')}"
                f"（{trial.get('venue_code')}）」不一致；同名课程在其他传习所的结果不能替代原场"
            )
        if cycle_input and cycle_input not in (
            trial.get("周期", ""),
            trial.get("学习周期", ""),
        ) and cycle_input not in str(trial.get("开课周期", "")):
            return None, (
                f"学习周期「{cycle_input}」与试选开课周期「{trial.get('周期')}」不一致；"
                "不能按同名课程改到别的开课周期"
            )
        course_input = pick(values, "传授技艺", "课程名称")
        trial_course = str(trial.get("课程名称", ""))
        if course_input and trial_course and not (
            course_input in trial_course or trial_course in course_input
        ):
            return None, f"传授技艺「{course_input}」与试选课程「{trial_course}」不一致"

        context = {
            "trial": trial,
            "roster": roster,
            "stamp": {
                "试选记录编号": trial.get("trial_no", ""),
                "报到名单编号": roster.get("roster_no", ""),
            },
            "note": (
                f"[归班校验通过：试选{trial.get('trial_no')}→名单{roster.get('roster_no')}，"
                f"{trial.get('徒弟姓名')}在{trial.get('场所名称')}·{trial.get('周期')}实际归班]"
            ),
        }
        return context, None

    def mark_pending_reselect(self, trial_ref: str, message: str) -> None:
        """校验失败后把原试选/申请置为待重选；不改动任何场所绑定。"""
        if not trial_ref:
            return
        try:
            with store.edit(TRIAL_MODULE):
                trial = self.get_trial(trial_ref)
                if trial is None:
                    return
                if trial.get("trial_status") == TRIAL_CONFIRMED and trial.get("报到名单编号"):
                    # 已确认归班的记录不被失败的登记尝试改写
                    return
                trial["trial_status"] = TRIAL_RESELECT
                trial["status"] = TRIAL_RESELECT
                trial["归班校验状态"] = "校验失败-待重选"
                trial["备注说明"] = (
                    str(trial.get("备注说明", ""))
                    + f" [授徒归班校验失败：{message}；原申请保留待重选，不可改到同名场所]"
                ).strip()
        except Exception:  # 标记是辅助动作，不能掩盖原始校验错误
            pass


venue_trial_service = VenueTrialService()
