"""RP-001 单日/整套微调及模型草案异常的自动化回归测试。"""
import asyncio
import copy
import json

from tests.conftest import FakeLLM, activity, draft_from


import ai.refine_agent as refine_agent
from ai.LYH_planning import LYH_minutes, LYH_open_status
from ai.refine_agent import refine_plan_stream


def collect_events(monkeypatch, plan, request, payload, scope=None, constraints=None):
    fake = FakeLLM(payload)
    monkeypatch.setattr(refine_agent, "get_llm", lambda *args, **kwargs: fake)
    events = []

    async def run():
        async for event in refine_plan_stream(
            copy.deepcopy(plan), request, scope=scope, constraints=constraints
        ):
            if event.startswith("data: "):
                events.append(json.loads(event[6:]))

    asyncio.run(run())
    return events, fake


def trip_card(events):
    cards = [event["plan"] for event in events if event.get("type") == "trip_card"]
    assert len(cards) == 1, events
    return cards[0]


def error_message(events):
    errors = [event["message"] for event in events if event.get("type") == "error"]
    assert len(errors) == 1, events
    assert not any(event.get("type") == "trip_card" for event in events)
    return errors[0]


def day_by_num(plan, number):
    return next(day for day in plan["days"] if day["day"] == number)


def names(day):
    return [item["name"] for item in day["activities"]]


def test_single_day_refine_preserves_other_days_locks_and_summary(monkeypatch, plan):
    original = copy.deepcopy(plan)
    draft = draft_from(plan, lambda d: (
        d["days"][0]["activities"].__setitem__(
            0, {"time": "10:00", "name": "牌坊街", "type": "culture", "LYH_place_id": "m:culture:paifang"}
        ),
        d["days"][1]["activities"].__setitem__(
            1, {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"}
        ),
        d["days"][2]["activities"].__setitem__(
            0, {"time": "09:30", "name": "开元寺", "type": "culture", "LYH_place_id": "m:culture:kaiyuan"}
        ),
    ))
    events, _ = collect_events(
        monkeypatch, plan, "把第二天的午餐换成别的地方", draft, scope={"day": 2}
    )
    result = trip_card(events)

    assert day_by_num(result, 1) == original["days"][0]
    assert day_by_num(result, 3) == original["days"][2]
    assert day_by_num(result, 2)["activities"][0]["name"] == "开元寺"
    assert day_by_num(result, 2)["activities"][0]["time"] == "09:00"
    assert day_by_num(result, 2)["activities"][1]["name"] == "牌坊卤鹅"
    assert day_by_num(result, 2)["activities"][2]["name"] == "潮州牛肉火锅"
    assert result["LYH_locked_activities"] == original["LYH_locked_activities"]
    assert result["LYH_preview_summary"].startswith("已预览第 2 天")
    assert result["summary"] != "已预览第 2 天的调整"
    assert result["summary"].startswith("潮州3天 · 文化寻根。安排包括")
    route_names = {point["name"] for point in result["route_geo"]["waypoints"]}
    assert "牌坊卤鹅" in route_names
    assert "广济桥" in route_names
    assert plan == original


def test_whole_plan_only_day2_lunch_preserves_untouched_days(monkeypatch, plan):
    original = copy.deepcopy(plan)
    draft = draft_from(plan, lambda d: (
        d["days"][0]["activities"].__setitem__(
            0, {"time": "10:00", "name": "牌坊街", "type": "culture", "LYH_place_id": "m:culture:paifang"}
        ),
        d["days"][1]["activities"].__setitem__(
            1, {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"}
        ),
        d["days"][2]["activities"].__setitem__(
            0, {"time": "09:30", "name": "开元寺", "type": "culture", "LYH_place_id": "m:culture:kaiyuan"}
        ),
    ))
    events, _ = collect_events(monkeypatch, plan, "只换第二天午餐", draft, scope=None)
    result = trip_card(events)

    assert day_by_num(result, 1) == original["days"][0]
    assert day_by_num(result, 3) == original["days"][2]
    day2 = day_by_num(result, 2)
    assert names(day2) == ["开元寺", "牌坊卤鹅", "潮州牛肉火锅"]
    assert day2["activities"][0]["time"] == "09:00"
    assert day2["activities"][2]["time"] == "18:30"
    assert result["LYH_locked_activities"] == original["LYH_locked_activities"]
    assert result["LYH_preview_summary"].startswith("已预览第 2 天")


def test_target_day_omitted_locked_activity_is_restored(monkeypatch, plan):
    def mutate(d):
        d["days"][1]["activities"] = [
            {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"},
            {"time": "18:30", "name": "潮州牛肉火锅", "type": "food", "LYH_place_id": "m:food:beef"},
        ]

    draft = draft_from(plan, mutate)
    events, _ = collect_events(
        monkeypatch, plan, "把第二天的午餐换成别的地方", draft, scope={"day": 2}
    )
    result = trip_card(events)
    day2 = day_by_num(result, 2)
    locked = [item for item in day2["activities"] if item["name"] == "开元寺"]
    assert len(locked) == 1
    assert locked[0]["time"] == "09:00"
    assert {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "m:culture:kaiyuan"} in result["LYH_locked_activities"]


def test_target_day_locked_conflict_returns_specific_reason(monkeypatch, plan):
    def mutate(d):
        d["days"][1]["activities"] = [
            {"time": "09:00", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"},
            {"time": "10:30", "name": "粿条小店", "type": "food", "LYH_place_id": "m:food:noodle"},
            {"time": "18:30", "name": "潮州牛肉火锅", "type": "food", "LYH_place_id": "m:food:beef"},
        ]

    draft = draft_from(plan, mutate)
    events, _ = collect_events(
        monkeypatch, plan, "把第二天的午餐换成别的地方", draft, scope={"day": 2}
    )
    message = error_message(events)
    assert "无法保留锁定活动" in message
    assert "开元寺" in message
    assert "原方案已保留" in message


def test_whole_plan_omitted_locked_activity_is_restored(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"][1]["activities"].pop(0))
    events, _ = collect_events(monkeypatch, plan, "减少折返", draft, scope=None)
    result = trip_card(events)
    day2 = day_by_num(result, 2)
    locked = [item for item in day2["activities"] if item["name"] == "开元寺"]
    assert len(locked) == 1
    assert locked[0]["time"] == "09:00"
    assert {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "m:culture:kaiyuan"} in result["LYH_locked_activities"]


def test_whole_plan_preserves_untouched_days_and_required(monkeypatch, plan):
    original = copy.deepcopy(plan)
    draft = draft_from(plan, lambda d: (
        d["days"][0]["activities"].__setitem__(
            2, {"time": "14:00", "name": "工夫茶馆", "type": "food", "LYH_place_id": "m:food:tea"}
        ),
        d["days"][0]["activities"].__setitem__(
            3, {"time": "16:30", "name": "牌坊街", "type": "culture", "LYH_place_id": "m:culture:paifang"}
        ),
    ))
    events, _ = collect_events(monkeypatch, plan, "减少折返", draft, scope=None)
    result = trip_card(events)

    assert day_by_num(result, 2) == original["days"][1]
    assert day_by_num(result, 3) == original["days"][2]
    assert set(names(day_by_num(result, 1))) == {"广济桥", "卤鹅老店", "牌坊街", "工夫茶馆"}
    guangji = next(item for item in day_by_num(result, 1)["activities"] if item["name"] == "广济桥")
    assert guangji["time"] == "09:00"
    assert LYH_open_status(
        {"hours": "09:00-17:30"}, LYH_minutes(guangji["time"]), 45
    ) is True
    assert {"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "m:scenery:guangji"} in result["LYH_locked_activities"]
    assert len(result["days"]) == 3
    assert "广济桥" in result["summary"]
    assert result["route_geo"]["waypoints"]


def test_whole_plan_omitted_required_is_reinserted(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"][0]["activities"].pop(0))
    events, _ = collect_events(monkeypatch, plan, "减少折返", draft, scope=None)
    result = trip_card(events)
    guangji = [item for day in result["days"] for item in day["activities"] if item["name"] == "广济桥"]
    assert len(guangji) == 1
    assert LYH_open_status(
        {"hours": "09:00-17:30"}, LYH_minutes(guangji[0]["time"]), 45
    ) is True
    for item in day_by_num(result, 2)["activities"]:
        if item.get("type") != "rest":
            start = LYH_minutes(item["time"])
            assert not (720 <= start < 1080), item


def test_incomplete_days_are_recovered_from_original(monkeypatch, plan):
    original = copy.deepcopy(plan)
    draft = draft_from(plan, lambda d: d["days"].pop(2))
    events, _ = collect_events(monkeypatch, plan, "减少折返", draft, scope=None)
    result = trip_card(events)
    assert len(result["days"]) == 3
    assert day_by_num(result, 3) == original["days"][2]
    assert result["LYH_complete"] is True


def test_no_catalogue_out_of_range_day_is_discarded_and_original_day_backfilled(monkeypatch, plan, tmp_path):
    original = copy.deepcopy(plan)
    monkeypatch.setenv("LYH_PLACES_DB", str(tmp_path / "missing-catalogue.sqlite3"))
    draft = draft_from(plan, lambda d: d["days"].__setitem__(
        -1, {"day": 7, "title": "越界天", "activities": [
            {"time": "09:00", "name": "越界活动", "type": "culture", "LYH_place_id": "m:culture:hanwen"},
        ]}
    ))
    events, _ = collect_events(monkeypatch, plan, "减少折返", draft, scope=None)
    result = trip_card(events)
    assert [day["day"] for day in result["days"]] == [1, 2, 3]
    assert day_by_num(result, 3) == original["days"][2]
    assert all(day["day"] != 7 for day in result["days"])


def test_unrecoverable_incomplete_days_are_rejected(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"].pop(2))
    events, fake = collect_events(
        monkeypatch, plan, "把行程延长到四天", draft, scope=None, constraints={"days": 4}
    )
    message = error_message(events)
    assert "天数不完整" in message
    assert "原方案已保留" in message
    assert fake.calls == 2


def test_invalid_time_is_rejected_without_preview(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"][1]["activities"].__setitem__(
        1, {"time": "25:99", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"}
    ))
    events, _ = collect_events(
        monkeypatch, plan, "把第二天的午餐换成别的地方", draft, scope={"day": 2}
    )
    message = error_message(events)
    assert "25:99" in message
    assert "无效" in message
    assert "原方案已保留" in message


def test_non_plan_scope_ignores_days_constraint(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"][1]["activities"].__setitem__(
        1, {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"}
    ))
    events, _ = collect_events(
        monkeypatch,
        plan,
        "把第二天的午餐换成别的地方",
        draft,
        scope={"day": 2},
        constraints={"days": 5},
    )
    result = trip_card(events)
    assert len(result["days"]) == 3


def test_required_activity_outside_open_hours_is_restored_to_valid_slot(monkeypatch, plan):
    draft = draft_from(plan, lambda d: (
        d["days"][0]["activities"].__setitem__(
            0, {"time": "18:00", "name": "广济桥", "type": "scenery", "LYH_place_id": "m:scenery:guangji"}
        ),
        d["days"][0]["activities"].__setitem__(
            2, {"time": "14:00", "name": "韩文公祠", "type": "culture", "LYH_place_id": "m:culture:hanwen"}
        ),
    ))
    events, _ = collect_events(
        monkeypatch,
        plan,
        "把第一天的安排往后调整",
        draft,
        scope={"day": 1},
    )
    result = trip_card(events)
    guangji = next(item for item in day_by_num(result, 1)["activities"] if item["name"] == "广济桥")
    assert guangji["time"] == "09:00"
    assert LYH_open_status(
        {"hours": "09:00-17:30"}, LYH_minutes(guangji["time"]), 45
    ) is True


def test_required_activity_cannot_be_replaced_by_llm_draft(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"][0]["activities"].__setitem__(
        0, {"time": "09:00", "name": "牌坊街", "type": "culture", "LYH_place_id": "m:culture:paifang"}
    ))
    events, _ = collect_events(
        monkeypatch,
        plan,
        "调整广济桥的安排",
        draft,
        scope={"day": 1, "activity_name": "广济桥"},
    )
    message = error_message(events)
    assert "无法保留必去点广济桥" in message
    assert "原方案已保留" in message


def test_activity_scope_omitted_locked_other_activity_is_restored(monkeypatch, plan):
    def mutate(d):
        d["days"][1]["activities"] = [
            {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"},
            {"time": "18:30", "name": "潮州牛肉火锅", "type": "food", "LYH_place_id": "m:food:beef"},
        ]

    draft = draft_from(plan, mutate)
    events, _ = collect_events(
        monkeypatch,
        plan,
        "调整粿条小店的安排，推荐一个同类型的其他地点",
        draft,
        scope={"day": 2, "activity_name": "粿条小店"},
    )
    result = trip_card(events)
    day2 = day_by_num(result, 2)
    assert names(day2) == ["开元寺", "牌坊卤鹅", "潮州牛肉火锅"]
    assert day2["activities"][0]["time"] == "09:00"
    assert {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "m:culture:kaiyuan"} in result["LYH_locked_activities"]


def test_preview_activity_swap_keeps_other_days_and_locked(monkeypatch, plan):
    original = copy.deepcopy(plan)
    events, _ = collect_events(
        monkeypatch,
        plan,
        "换掉「粿条小店」，推荐一个同类型的其他地点",
        {},
        scope={"day": 2, "activity_name": "粿条小店"},
    )
    result = trip_card(events)
    assert day_by_num(result, 1) == original["days"][0]
    assert day_by_num(result, 3) == original["days"][2]
    day2 = day_by_num(result, 2)
    assert day2["activities"][0]["name"] == "开元寺"
    assert day2["activities"][0]["time"] == "09:00"
    assert "粿条小店" not in names(day2)
    assert day2["activities"][1]["type"] == "food"
    assert "粿条小店" in result["LYH_preview_summary"]
    assert "→" in result["LYH_preview_summary"]
    route_names = {point["name"] for point in result["route_geo"]["waypoints"]}
    assert day2["activities"][1]["name"] in route_names


def test_preview_activity_cannot_replace_required(monkeypatch, plan):
    events, _ = collect_events(
        monkeypatch,
        plan,
        "换掉「广济桥」，推荐一个同类型的其他地点",
        {},
        scope={"day": 1, "activity_name": "广济桥"},
    )
    message = error_message(events)
    assert "无法保留必去点广济桥" in message
    assert "原方案已保留" in message
