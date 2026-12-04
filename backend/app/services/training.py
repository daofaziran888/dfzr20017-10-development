"""授徒记录领域服务：传承人授徒登记，受传承人级别名额限制。

登记授徒时若关联了场所试选记录/报到名单（补办课位归班凭证），服务端必须
校验学员确实在按原场、原开课周期出具的报到名单中且席位已确认；校验失败则
抛出领域错误，原试选申请留待重选，且任何环节都不得改到同名的其他场所。
"""
from __future__ import annotations

from typing import Any

from app.errors import DomainError
from app.services.base import BaseModuleService
from app.services.venue_trial import venue_trial_service
from app.store import store
from app.business import (
    get_inheritor_names, get_training_quota, count_master_trainings,
)


class TrainingService(BaseModuleService):
    MODULE = "training"
    ENTITY = "授徒台账"
    OPERATION_TERM = "登记授徒"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "师傅姓名", "徒弟姓名", "传授技艺", "学习周期",
        "试选记录编号", "报到名单编号",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["师傅姓名", "徒弟姓名", "传授技艺"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记授徒": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _apply_roster_association(self, values: dict[str, Any]) -> dict[str, Any]:
        """校验名单关联并把归班凭证盖章到登记值；失败时保留原申请待重选。"""
        context, error = venue_trial_service.validate_training_association(values)
        if error is not None:
            trial_ref = str(values.get("试选记录编号") or values.get("trial_no") or "")
            venue_trial_service.mark_pending_reselect(trial_ref, error)
            raise DomainError(error)
        if context is not None:
            values = dict(values)
            values["试选记录编号"] = context["stamp"]["试选记录编号"]
            values["报到名单编号"] = context["stamp"]["报到名单编号"]
            values["备注说明"] = (
                str(values.get("备注说明", "") or "") + context["note"]
            ).strip()
        return values

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        # 服务端关联报到名单校验实际归班；失败直接以 ok=false 回执，不产生授徒台账
        values = self._apply_roster_association(values)
        return super().create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        master = values.get("师傅姓名", "")
        # 校验师傅是否是已确认传承人
        if master and master not in get_inheritor_names():
            values["备注说明"] = (values.get("备注说明", "") +
                                   f"[提醒：「{master}」未在传承人名录中找到]").strip()

        # 检查授徒名额
        quota = get_training_quota(master)
        used = count_master_trainings(master)
        if quota > 0 and used >= quota:
            values["备注说明"] = (values.get("备注说明", "") +
                                   f"[注意：传承人「{master}」授徒名额已满({quota}人)，当前已登记{used}人]").strip()

        return super()._create_entry(values)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "登记授徒":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                # 登记授徒动作是服务端正式归班校验点：带名单凭证时必须复核
                if entry.get("试选记录编号") or entry.get("报到名单编号"):
                    self._apply_roster_association(dict(entry))

                master = entry.get("师傅姓名", "")
                quota = get_training_quota(master)
                used = count_master_trainings(master)
                # 不统计当前记录自身
                current_record = entry if entry.get("status") == "已确认" else None
                if quota > 0 and used >= quota:
                    # 超名额允许登记但标记
                    if entry:
                        entry["备注说明"] = (entry.get("备注说明", "") +
                                             f"[超名额登记：限额{quota}人]").strip()
        return super()._run_action(entry_id, action)
