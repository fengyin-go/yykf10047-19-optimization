"""观测记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

观测复核员必须把一条具体的仪器校准登记（按校准记录 id 绑定，而非同名设备）
同步到观测记录后，才能执行「记录确认」签审。关联被撤回/删除时依据失效，
前端与签审接口都会拒绝静默改挂同名的另一台仪器。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, now_text
from app.store import store


class ObservationService(BaseModuleService):
    MODULE = "observation"
    ENTITY = "观测记录"
    OPERATION_TERM = "记录确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["观测时间", "观测指标", "测量数值", "仪器编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["观测时间", "观测指标", "测量数值"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    # 关联到仪器校准登记后写在观测行上的快照字段。
    LINK_FIELDS = [
        "校准记录ID",
        "校准仪器编号",
        "校准仪器名称",
        "校准日期",
        "校准结果",
        "校准关联时间",
        "校准关联范围",
    ]

    def after_create(self, entry):
        inst_id = str(entry.get("仪器编号", "") or "").strip()
        if not inst_id:
            return
        matched = None
        for row in store.rows("instrument"):
            # 新数据用仪器编号（设备身份）匹配；兼容旧数据把名称写进仪器编号的情况。
            if row.get("仪器编号") == inst_id or row.get("仪器名称") == inst_id:
                matched = row
                break
        if matched is None:
            return
        if str(matched.get("校准日期", "")) < str(entry.get("观测时间", "")):
            entry["abnormal"] = True
            dr = store.rows("deviation")
            did = max((int(r.get("id", 0)) for r in dr), default=0) + 1
            dr.append({"id": did, "偏差描述": f"仪器{inst_id}校准过期后仍在使用",
                "发现时间": entry.get("观测时间"), "影响评估": "数据可信度下降",
                "纠正措施": "重新校准后复测", "负责人": entry.get("负责人", ""),
                "附注": "", "status": "草稿", "pending": True, "abnormal": False})

    # ------------------------------------------------------------------ 关联

    def link_calibration(
        self, observation_id: int, calibration_id: int, scope: str | dict | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        """把一条具体的仪器校准登记同步到观测待复核清单。"""
        with store.edit(self.MODULE):
            obs = store.find(self.MODULE, observation_id)
            if obs is None:
                return None, f"观测记录 {observation_id} 不存在或已归档"
            cal = store.find("instrument", int(calibration_id))
            if cal is None:
                return None, f"仪器校准记录 {calibration_id} 不存在，无法关联"
            if cal.get("status") == "已撤回":
                return None, (
                    f"校准记录 #{cal['id']}（{cal.get('仪器编号', '')} "
                    f"{cal.get('仪器名称', '')} / {cal.get('校准日期', '')}）已撤回，"
                    "不能作为复核依据，请重新选择有效记录"
                )
            obs["校准记录ID"] = cal["id"]
            obs["校准仪器编号"] = cal.get("仪器编号", "")
            obs["校准仪器名称"] = cal.get("仪器名称", "")
            obs["校准日期"] = cal.get("校准日期", "")
            obs["校准结果"] = cal.get("校准结果", "")
            obs["校准关联时间"] = now_text()
            obs["校准关联范围"] = scope if isinstance(scope, str) else _scope_text(scope)
            obs["校准关联状态"] = "有效"
            return obs, "校准记录已同步到观测待复核清单"

    def link_status(self, observation_id: int) -> dict[str, Any] | None:
        obs = self.get_entry(observation_id)
        if obs is None:
            return None
        return self._build_link_status(obs)

    @staticmethod
    def _build_link_status(obs: dict[str, Any]) -> dict[str, Any]:
        cal_id = obs.get("校准记录ID")
        snapshot = {
            "calibration_id": cal_id,
            "instrument_code": obs.get("校准仪器编号", ""),
            "instrument_name": obs.get("校准仪器名称", ""),
            "calibration_date": obs.get("校准日期", ""),
            "calibration_result": obs.get("校准结果", ""),
            "linked_at": obs.get("校准关联时间", ""),
            "scope": obs.get("校准关联范围", ""),
        }
        if cal_id is None or cal_id == "":
            return {
                "observation_id": obs.get("id"),
                "linked": False,
                "valid": False,
                "reason": "尚未选择仪器校准记录",
                **snapshot,
                "calibration_status": None,
            }
        cal = store.find("instrument", int(cal_id))
        if cal is None:
            return {
                "observation_id": obs.get("id"),
                "linked": True,
                "valid": False,
                "reason": f"关联的校准记录 #{cal_id} 已不存在",
                **snapshot,
                "calibration_status": None,
            }
        withdrawn = cal.get("status") == "已撤回"
        changed = (
            str(cal.get("仪器编号", "")) != str(obs.get("校准仪器编号", ""))
            or str(cal.get("仪器名称", "")) != str(obs.get("校准仪器名称", ""))
            or str(cal.get("校准日期", "")) != str(obs.get("校准日期", ""))
        )
        reasons = []
        if withdrawn:
            reasons.append("该条校准已被撤回，依据失效")
        if changed:
            reasons.append("校准记录的仪器或日期已被更正")
        return {
            "observation_id": obs.get("id"),
            "linked": True,
            "valid": not withdrawn and not changed,
            "reason": "；".join(reasons),
            "changed": changed,
            **snapshot,
            "calibration_status": cal.get("status"),
            "live": {
                "instrument_code": cal.get("仪器编号", ""),
                "instrument_name": cal.get("仪器名称", ""),
                "calibration_date": cal.get("校准日期", ""),
                "calibration_result": cal.get("校准结果", ""),
                "status": cal.get("status"),
            },
        }

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20,
                      date_from=None, date_to=None, month=None, sort=None, sort_dir=None):
        items, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size,
            date_from=date_from, date_to=date_to, month=month, sort=sort, sort_dir=sort_dir,
        )
        for obs in items:
            status_info = self._build_link_status(obs)
            obs["校准有效"] = bool(status_info["valid"])
            obs["校准失效原因"] = status_info["reason"]
            obs["校准当前状态"] = status_info.get("calibration_status") or ""
        return items, total

    # ------------------------------------------------------------------ 签审

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "记录确认":
            entry = store.find(self.MODULE, entry_id)
            if entry is not None:
                cal_id = entry.get("校准记录ID")
                cal = store.find("instrument", int(cal_id)) if cal_id else None
                if cal is None:
                    return None, (
                        "尚未同步有效的仪器校准记录：请先在仪器校准清单中按观测时间"
                        "选择对应记录并同步到本观测，再执行签审"
                    )
                if cal.get("status") == "已撤回":
                    return None, (
                        f"关联的校准记录 #{cal_id}（{cal.get('仪器名称', '')} / "
                        f"{cal.get('校准日期', '')}）已撤回，该依据已失效；"
                        "请按原检索范围重新选择有效记录，不能改挂同名的另一台仪器"
                    )
                if (
                    str(cal.get("校准日期", "")) != str(entry.get("校准日期", ""))
                    or str(cal.get("仪器编号", "")) != str(entry.get("校准仪器编号", ""))
                ):
                    return None, (
                        "关联校准记录的仪器身份或校准日期已变更，请重新核对并选择后再签审"
                    )
        return super()._run_action(entry_id, action)

    def after_action(self, entry: dict[str, Any], action: str) -> None:
        if action != "记录确认" or entry.get("校准记录ID") is None:
            return
        cal = store.find("instrument", int(entry["校准记录ID"]))
        receipts = entry.setdefault("复核回执", [])
        receipt = {
            "回执编号": f"RCPT-OBS-{entry.get('id')}-{len(receipts) + 1:02d}",
            "观测记录ID": entry.get("id"),
            "观测时间": entry.get("观测时间", ""),
            "观测指标": entry.get("观测指标", ""),
            "校准记录ID": entry.get("校准记录ID"),
            "仪器编号": entry.get("校准仪器编号") or (cal or {}).get("仪器编号", ""),
            "仪器名称": entry.get("校准仪器名称") or (cal or {}).get("仪器名称", ""),
            "校准日期": entry.get("校准日期") or (cal or {}).get("校准日期", ""),
            "校准结果": entry.get("校准结果") or (cal or {}).get("校准结果", ""),
            "签审动作": action,
            "签审结果": entry.get("status", "已确认"),
            "回执时间": now_text(),
        }
        receipts.append(receipt)


def _scope_text(scope: dict[str, Any] | None) -> str:
    if not scope:
        return ""
    parts = [f"{key}={value}" for key, value in scope.items() if value not in (None, "")]
    return "；".join(parts)
