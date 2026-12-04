"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def match_month(value: str, month: str | None) -> bool:
    """支持 ``YYYY-MM``、``YYYY-M`` 与裸月份 ``M/MM`` 三种月份表达。"""
    if not month:
        return True
    text = str(value or "")
    token = month.strip()
    if not token:
        return True
    if len(token) <= 2 and token.isdigit():
        return text[5:7] == token.zfill(2)
    parts = token.split("-")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return text[:7] == f"{int(parts[0]):04d}-{int(parts[1]):02d}"
    return token in text


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []
    ACTION_HOLD = None
    # 历史筛选：日期字段名与默认排序，仪器校准等带时间历史的模块覆盖。
    DATE_FIELD: str | None = None
    KEYWORD_FIELDS: list[str] | None = None
    DEFAULT_SORT_FIELD: str | None = None
    DEFAULT_SORT_DIR: str = "asc"

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
        date_from: str | None = None,
        date_to: str | None = None,
        month: str | None = None,
        sort: str | None = None,
        sort_dir: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            fields = self.KEYWORD_FIELDS or [self.LIST_FIELDS[0]]
            needle = keyword.casefold()
            rows = [
                row for row in rows
                if any(needle in str(row.get(field, "")).casefold() for field in fields)
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        rows = self.apply_history_range(rows, date_from=date_from, date_to=date_to, month=month)
        rows = self.sort_rows(rows, sort=sort, sort_dir=sort_dir)
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def apply_history_range(
        self,
        rows: list[dict[str, Any]],
        *,
        date_from: str | None,
        date_to: str | None,
        month: str | None,
    ) -> list[dict[str, Any]]:
        if not self.DATE_FIELD:
            return rows
        field = self.DATE_FIELD

        def date_value(row: dict[str, Any]) -> str:
            return str(row.get(field, "") or "")

        result = rows
        if date_from:
            result = [row for row in result if date_value(row) >= date_from]
        if date_to:
            result = [row for row in result if date_value(row) <= date_to]
        if month:
            result = [row for row in result if match_month(date_value(row), month)]
        return result

    def sort_rows(
        self,
        rows: list[dict[str, Any]],
        *,
        sort: str | None,
        sort_dir: str | None,
    ) -> list[dict[str, Any]]:
        field = sort or self.DEFAULT_SORT_FIELD
        if not field:
            return rows
        direction = (sort_dir or self.DEFAULT_SORT_DIR or "asc").lower()
        reverse = direction == "desc"

        def key(row: dict[str, Any]) -> tuple[Any, int]:
            value = row.get(field, "")
            # 日期/文本按字符串排序（ISO 日期可直接比较），空值排最后；id 作为稳定次序。
            return (str(value) if value != "" else "~", int(row.get("id", 0) or 0))

        return sorted(rows, key=key, reverse=reverse)

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        self.after_create(entry)
        return entry, []

    def update_entry(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """更正登记字段（如更正校准日期），保留逐字段更正留痕。"""
        with store.edit(self.MODULE):
            return self._update_entry(entry_id, values)

    def _update_entry(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        allowed = {
            field: value
            for field, value in (values or {}).items()
            if field in self.LIST_FIELDS and value is not None
        }
        if not allowed:
            return entry, "没有可更正的登记字段"
        merged = {**entry, **allowed}
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(merged.get(field) or "").strip()
        ]
        if missing:
            return None, f"缺少必填字段：{'、'.join(missing)}"
        corrections = entry.setdefault("更正记录", [])
        stamp = now_text()
        for field, new_value in allowed.items():
            old_value = entry.get(field, "")
            if str(old_value) != str(new_value):
                corrections.append(
                    {
                        "字段": field,
                        "原值": old_value,
                        "新值": new_value,
                        "更正时间": stamp,
                    }
                )
            entry[field] = new_value
        self.after_update(entry, allowed)
        return entry, f"{self.ENTITY}已更正，更正痕迹已保留"

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._run_action(entry_id, action)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        hold = self.ACTION_HOLD
        if hold and action == hold['action']:
            field = hold['match_field']
            if not entry.get(field):
                return None, f"缺少{field}，无法核验"
            if any(row.get(field) == entry[field] and row['status'] == hold['source_status']
                   for row in store.rows(hold['source'])):
                return None, hold['message']
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        self.after_action(entry, action)
        return entry, f"{self.ENTITY}已{action}"

    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }

    def after_create(self, entry):
        pass

    def after_action(self, entry, action):
        pass

    def after_update(self, entry, changed):
        pass
