"""统一资源接口：查询、导出、登记和动作按模块 key 分派到领域服务。"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, LinkPayload, PageResult
from app.services import service_for

router = APIRouter(prefix="/api", tags=["业务资源"])


def require_service(module: str):
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return service


def field_filters(service, request: Request) -> dict[str, str]:
    """把属于模块登记字段的查询参数收为模糊过滤条件。"""
    return {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    date_from: str | None = Query(default=None, description="历史日期范围起（含）"),
    date_to: str | None = Query(default=None, description="历史日期范围止（含）"),
    month: str | None = Query(default=None, description="月份筛选：YYYY-MM 或 M/MM"),
    sort: str | None = Query(default=None, description="排序字段"),
    sort_dir: str | None = Query(default=None, pattern="^(asc|desc)$"),
) -> PageResult[dict]:
    service = require_service(module)
    filters = field_filters(service, request)
    items, total = service.list_entries(
        filters=filters,
        keyword=keyword,
        status=status,
        page=page,
        size=size,
        date_from=date_from,
        date_to=date_to,
        month=month,
        sort=sort,
        sort_dir=sort_dir,
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    month: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    filters = field_filters(service, request)
    items, _ = service.list_entries(
        filters=filters,
        keyword=keyword,
        status=status,
        page=1,
        size=1_000_000,
        date_from=date_from,
        date_to=date_to,
        month=month,
    )
    output = io.StringIO()
    output.write("﻿")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *service.LIST_FIELDS, "status"])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in service.LIST_FIELDS),
                  item.get("status", "")]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.patch("/{module}/{entry_id}", response_model=ActionResult)
def update_entry(module: str, entry_id: int, payload: EntryPayload) -> ActionResult:
    """更正登记字段（例如更正 5 月校准日期），服务层保留更正痕迹。"""
    service = require_service(module)
    entry, message = service.update_entry(entry_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    entry, missing = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message=f"{service.ENTITY}已登记", entry=entry)


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    entry, message = service.run_action(entry_id, payload.action.strip())
    return ActionResult(ok=entry is not None, message=message, entry=entry)


def _link_calibration(module: str, entry_id: int, payload: LinkPayload) -> ActionResult:
    service = require_service(module)
    calibration_id = payload.calibration_id if payload.calibration_id is not None else payload.target_id
    if calibration_id is None:
        raise HTTPException(status_code=422, detail="缺少 calibration_id（校准记录 id）")
    linker = getattr(service, "link_calibration", None)
    if linker is None:
        raise HTTPException(status_code=400, detail=f"{service.ENTITY}不支持校准记录关联")
    entry, message = linker(entry_id, int(calibration_id), payload.scope)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


# 同时提供语义化路径与通用 /link 路径，方便复核工作台与外部验收脚本调用。
@router.post("/{module}/{entry_id}/link-calibration", response_model=ActionResult)
def link_calibration_semantic(module: str, entry_id: int, payload: LinkPayload) -> ActionResult:
    return _link_calibration(module, entry_id, payload)


@router.post("/{module}/{entry_id}/link", response_model=ActionResult)
def link_calibration_generic(module: str, entry_id: int, payload: LinkPayload) -> ActionResult:
    return _link_calibration(module, entry_id, payload)


@router.get("/{module}/{entry_id}/link-status", response_model=dict)
def link_status(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    checker = getattr(service, "link_status", None)
    if checker is None:
        raise HTTPException(status_code=400, detail=f"{service.ENTITY}不支持校准关联状态查询")
    status = checker(entry_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return status
