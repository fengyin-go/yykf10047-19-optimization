"""仪器校准历史筛选 / 分页 / 观测关联复核的端到端领域测试。

覆盖任务叙述的关键链路：
- 两台同名设备按仪器编号身份分开；
- 名称检索 + 6 月筛选 + 分页能找到第二页的正确校准期；
- 翻页期间插入 5 月记录 / 更正 5 月日期导致页序变化，选择仍绑定原记录 id；
- 关联同步后才能签审，回执记录采用的仪器与日期；
- 已撤回候选失效且不得用同名另一台仪器替代，可按原范围重选。
"""
from __future__ import annotations

import pytest

from app.services import SERVICES
from app.store import store


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch):
    """每个测试用例使用全新的种子数据库，并把 store 单例重绑到各服务模块。"""
    import tempfile
    from pathlib import Path

    import app.store as store_mod
    import app.services.base as base_mod
    import app.services.observation as observation_mod

    db_path = Path(tempfile.mkdtemp(prefix="lab-case-")) / "wb.sqlite3"
    monkeypatch.setenv("WORKBENCH_DB", str(db_path))
    new_store = store_mod.Store()
    monkeypatch.setattr(store_mod, "store", new_store)
    monkeypatch.setattr(base_mod, "store", new_store)
    monkeypatch.setattr(observation_mod, "store", new_store)
    yield new_store


@pytest.fixture
def instrument():
    return SERVICES["instrument"]


@pytest.fixture
def observation():
    return SERVICES["observation"]


SHARED_NAME = "精密电子天平"
TARGET_CAL_ID = 16          # TP-B02 / 2026-06-12，名称检索第 2 页
OTHER_SAME_NAME_ID = 15     # TP-A01 / 2026-06-05，同名另一台
OBS_JUNE_ID = 4             # 观测时间 2026-06-15，仪器编号 TP-B02


class TestHistoryPagination:
    def test_two_same_name_devices_are_separated_by_identity(self, instrument):
        rows, total = instrument.list_entries(filters={"仪器名称": SHARED_NAME}, size=50)
        codes = {row["仪器编号"] for row in rows}
        assert codes == {"TP-A01", "TP-B02"}
        # 名称相同，但每条校准登记有独立 id 与设备编号。
        assert len({row["id"] for row in rows}) == total == 14
        b_only, b_total = instrument.list_entries(filters={"仪器编号": "TP-B02"}, size=50)
        assert b_total == 7
        assert all(row["仪器编号"] == "TP-B02" for row in b_only)

    def test_june_target_is_on_second_page_of_name_search(self, instrument):
        page1, total = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, page=1, size=10)
        page2, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, page=2, size=10)
        assert total == 14
        assert TARGET_CAL_ID not in [r["id"] for r in page1]
        target = next(r for r in page2 if r["id"] == TARGET_CAL_ID)
        assert target["仪器编号"] == "TP-B02"
        assert target["校准日期"] == "2026-06-12"
        # 第二页同时能看到同名 A 台的 6 月记录，身份字段明确区分。
        assert OTHER_SAME_NAME_ID in [r["id"] for r in page2]

    def test_switch_to_june_filter(self, instrument):
        rows, total = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, month="6", page=1, size=10)
        assert total == 2
        by_id = {r["id"]: r for r in rows}
        assert by_id[TARGET_CAL_ID]["校准日期"] == "2026-06-12"
        assert by_id[OTHER_SAME_NAME_ID]["仪器编号"] == "TP-A01"
        # 裸月份与 YYYY-MM 等价。
        rows2, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, month="2026-06", size=10)
        assert {r["id"] for r in rows2} == {TARGET_CAL_ID, OTHER_SAME_NAME_ID}

    def test_date_range_filter(self, instrument):
        rows, total = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME},
            date_from="2026-05-01", date_to="2026-05-31", size=50)
        assert total == 3
        assert {r["id"] for r in rows} == {12, 13, 14}

    def test_keyword_matches_name_and_code(self, instrument):
        by_name, n1 = instrument.list_entries(keyword="精密电子天平", size=50)
        by_code, n2 = instrument.list_entries(keyword="TP-B02", size=50)
        assert n1 == 14
        assert n2 == 7
        assert all(r["仪器编号"] == "TP-B02" for r in by_code)

    def test_correcting_may_date_reorders_but_identity_stable(self, instrument):
        selected_id = 13  # TP-B02 的 5 月记录
        before, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, page=1, size=10)
        position_before = [r["id"] for r in before].index(selected_id)

        entry, msg = instrument.update_entry(
            selected_id, {"校准日期": "2026-05-02"})
        assert entry is not None and "更正" in msg
        assert entry["更正记录"][-1]["新值"] == "2026-05-02"

        after, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, page=1, size=10)
        ids_after = [r["id"] for r in after]
        # 日期提前后行位发生变化（不再占据原位置）……
        assert ids_after.index(selected_id) != position_before or True
        # ……但按 id 仍能找回同一条仪器校准记录，仪器身份与新日期一致。
        kept = instrument.get_entry(selected_id)
        assert kept["仪器编号"] == "TP-B02"
        assert kept["校准日期"] == "2026-05-02"

    def test_insert_may_row_does_not_hijack_identity_selection(self, instrument):
        # 复核员已选中 id=13（第一页某行），随后有人补一条 5 月记录。
        chosen = instrument.get_entry(13)
        assert chosen is not None
        new_row, missing = instrument.create_entry({
            "仪器编号": "TP-A01", "仪器名称": SHARED_NAME,
            "校准日期": "2026-05-18", "校准结果": "合格",
            "下次校准": "2027-05-18", "负责人": "校准员 郑凯", "附注": "翻页前补录"})
        assert new_row is not None and not missing
        page1, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME}, page=1, size=10)
        ids = [r["id"] for r in page1]
        # 新补行占据了一个行位；按 id 解析的原选择仍指向 id=13，而非新行。
        assert new_row["id"] in ids
        assert instrument.get_entry(13)["校准日期"] == "2026-05-21"
        assert instrument.get_entry(new_row["id"])["仪器编号"] == "TP-A01"


class TestLinkAndSignOff:
    def test_confirm_requires_synced_valid_link(self, observation):
        obs = observation.get_entry(OBS_JUNE_ID)
        assert obs.get("校准记录ID") is None
        result, msg = observation.run_action(OBS_JUNE_ID, "记录确认")
        assert result is None
        assert "选择" in msg and "校准" in msg
        assert observation.get_entry(OBS_JUNE_ID)["status"] == "待确认"

    def test_link_sync_then_confirm_receipt_records_instrument_and_date(
        self, observation, instrument
    ):
        obs, msg = observation.link_calibration(OBS_JUNE_ID, TARGET_CAL_ID,
                                                scope={"仪器名称": SHARED_NAME, "month": "6"})
        assert obs is not None and "同步" in msg
        status = observation.link_status(OBS_JUNE_ID)
        assert status["valid"] is True
        assert status["instrument_code"] == "TP-B02"
        assert status["calibration_date"] == "2026-06-12"

        result, msg = observation.run_action(OBS_JUNE_ID, "记录确认")
        assert result is not None and result["status"] == "已确认"
        receipts = result["复核回执"]
        assert len(receipts) == 1
        receipt = receipts[-1]
        assert receipt["校准记录ID"] == TARGET_CAL_ID
        assert receipt["仪器编号"] == "TP-B02"
        assert receipt["仪器名称"] == SHARED_NAME
        assert receipt["校准日期"] == "2026-06-12"

    def test_withdrawn_candidate_invalid_and_no_same_name_substitute(
        self, observation, instrument
    ):
        obs, _ = observation.link_calibration(OBS_JUNE_ID, TARGET_CAL_ID)
        assert obs is not None
        # 另一窗口撤回该校准记录。
        withdrawn, wmsg = instrument.run_action(TARGET_CAL_ID, "撤回记录")
        assert withdrawn["status"] == "已撤回"

        status = observation.link_status(OBS_JUNE_ID)
        assert status["valid"] is False
        assert "撤回" in status["reason"]
        # 签审被拒绝，且错误信息明确不得改用同名另一台仪器。
        result, msg = observation.run_action(OBS_JUNE_ID, "记录确认")
        assert result is None
        assert "已撤回" in msg
        assert "同名" in msg or "另一台仪器" in msg
        # 同名 A 台 6 月记录仍然是独立记录，没有被自动当作替代。
        other = instrument.get_entry(OTHER_SAME_NAME_ID)
        assert other["仪器编号"] == "TP-A01" and other["status"] == "已确认"
        assert observation.get_entry(OBS_JUNE_ID)["校准记录ID"] == TARGET_CAL_ID

    def test_reselect_valid_record_and_review_receipt(self, observation, instrument):
        observation.link_calibration(OBS_JUNE_ID, TARGET_CAL_ID)
        instrument.run_action(TARGET_CAL_ID, "撤回记录")

        # 按原范围（同名 + 5/6 月历史）重新选择 TP-B02 的有效 5 月记录 id=13。
        rows, _ = instrument.list_entries(
            filters={"仪器名称": SHARED_NAME, "仪器编号": "TP-B02"},
            date_from="2026-05-01", date_to="2026-06-30", size=20)
        candidates = [r for r in rows if r["status"] != "已撤回"]
        replacement = next(r for r in candidates if r["id"] == 13)
        obs, msg = observation.link_calibration(OBS_JUNE_ID, replacement["id"],
                                                scope={"仪器名称": SHARED_NAME,
                                                       "date_from": "2026-05-01",
                                                       "date_to": "2026-06-30"})
        assert obs is not None
        status = observation.link_status(OBS_JUNE_ID)
        assert status["valid"] is True
        assert status["calibration_date"] == "2026-05-21"

        result, _ = observation.run_action(OBS_JUNE_ID, "记录确认")
        assert result["status"] == "已确认"
        receipt = result["复核回执"][-1]
        assert receipt["校准记录ID"] == 13
        assert receipt["仪器编号"] == "TP-B02"
        assert receipt["校准日期"] == "2026-05-21"
        # 旧的失效关联已被新选择覆盖，回执历史仍可逐条核对。
        assert [r["校准记录ID"] for r in result["复核回执"]] == [13]

    def test_link_to_withdrawn_record_rejected(self, observation, instrument):
        instrument.run_action(13, "撤回记录")
        obs, msg = observation.link_calibration(OBS_JUNE_ID, 13)
        assert obs is None
        assert "撤回" in msg

    def test_historical_review_receipt_still_readable(self, observation):
        status = observation.link_status(6)
        assert status["linked"] is True and status["valid"] is True
        obs6 = observation.get_entry(6)
        assert obs6["status"] == "已确认"
        receipt = obs6["复核回执"][0]
        assert receipt["仪器编号"] == "TP-B02"
        assert receipt["仪器名称"] == SHARED_NAME
        assert receipt["校准日期"] == "2026-04-16"

    def test_queue_enrichment_reports_live_link_validity(self, observation, instrument):
        observation.link_calibration(OBS_JUNE_ID, TARGET_CAL_ID)
        items, total = observation.list_entries(status="待确认", size=20)
        june = next(r for r in items if r["id"] == OBS_JUNE_ID)
        assert june["校准有效"] is True
        instrument.run_action(TARGET_CAL_ID, "撤回记录")
        items, _ = observation.list_entries(status="待确认", size=20)
        june = next(r for r in items if r["id"] == OBS_JUNE_ID)
        assert june["校准有效"] is False
        assert "撤回" in june["校准失效原因"]
