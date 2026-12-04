"""仪器校准领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

同名设备靠稳定的「仪器编号」（设备资产身份）区分；每条校准登记有自己的
记录 id 与校准日期，历史清单按校准日期排序，选择始终绑定记录 id 而非行位。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InstrumentService(BaseModuleService):
    MODULE = "instrument"
    ENTITY = "仪器校准"
    OPERATION_TERM = "校准确认"
    ACTION_HOLD = None
    # 仪器编号是设备身份；仪器名称允许两台设备相同。
    LIST_FIELDS = ["仪器编号", "仪器名称", "校准日期", "校准结果", "下次校准", "负责人", "附注"]
    REQUIRED_FIELDS = ["仪器编号", "仪器名称", "校准日期", "校准结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"校准确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    DATE_FIELD = "校准日期"
    KEYWORD_FIELDS = ["仪器名称", "仪器编号"]
    DEFAULT_SORT_FIELD = "校准日期"
    DEFAULT_SORT_DIR = "asc"
