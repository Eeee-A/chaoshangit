"""RP-001 返修测试：整套微调中的范围限定与范围外保护。"""

import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests.LYH_fixtures import LYH_plan_b, LYH_TEST_PLACES, LYH_test_activity as LYH_make_activity


def LYH_stub_llm(LYH_responses):
    LYH_state = SimpleNamespace(
        LYH_responses=list(LYH_responses),
        LYH_prompts=[],
        LYH_calls=0,
    )

    async def LYH_ainvoke(LYH_prompt):
        LYH_state.LYH_prompts.append(LYH_prompt)
        LYH_response = LYH_state.LYH_responses[
            min(LYH_state.LYH_calls, len(LYH_state.LYH_responses) - 1)
        ]
        LYH_state.LYH_calls += 1
        if isinstance(LYH_response, str):
            LYH_content = LYH_response
        else:
            LYH_content = json.dumps(LYH_response, ensure_ascii=False)
        return SimpleNamespace(content=LYH_content)

    setattr(LYH_state, "ainvoke", LYH_ainvoke)
    return LYH_state


def LYH_collect(LYH_stream):
    async def LYH_run():
        LYH_events = []
        async for LYH_raw in LYH_stream:
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events

    return asyncio.run(LYH_run())


def LYH_run_refine(LYH_responses, LYH_plan, LYH_request, LYH_scope=None):
    import ai.refine_agent as LYH_refine_agent

    LYH_llm = LYH_stub_llm(LYH_responses)
    with pytest.MonkeyPatch.context() as LYH_monkeypatch:
        LYH_monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_llm)
        LYH_events = LYH_collect(LYH_refine_agent.refine_plan_stream(
            LYH_plan, LYH_request, scope=LYH_scope,
        ))
    return LYH_events, LYH_llm


def LYH_trip_card(LYH_events):
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events if LYH_event.get("type") == "trip_card"]
    assert LYH_cards, f"没有 trip_card 预览：{LYH_events}"
    return LYH_cards[-1]


def LYH_error_message(LYH_events):
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_events)
    LYH_errors = [LYH_event["message"] for LYH_event in LYH_events if LYH_event.get("type") == "error"]
    assert LYH_errors, LYH_events
    return LYH_errors[-1]


def LYH_day(LYH_plan, LYH_day_number):
    return next(LYH_day_item for LYH_day_item in LYH_plan["days"]
                if LYH_day_item["day"] == LYH_day_number)


def LYH_activity_names(LYH_day_item):
    return [LYH_activity["name"] for LYH_activity in LYH_day_item["activities"]]


def LYH_activity_times(LYH_day_item):
    return [LYH_activity["time"] for LYH_activity in LYH_day_item["activities"]]


def LYH_plan_with_noon_lunch():
    LYH_plan = LYH_plan_b()
    LYH_plan["days"][0]["activities"][1]["time"] = "12:00"
    return LYH_plan


def LYH_tampered_draft(LYH_plan):
    return {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "09:30", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "12:15", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "14:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "16:00", "name": "韩文公祠", "type": "culture",
             "LYH_place_id": "merchant:culture:hanwengongci"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "10:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "11:00", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "19:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 3, "title": "越界改动", "activities": [
            {"time": "10:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}


@pytest.mark.parametrize("LYH_request", [
    "把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    "只把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    "仅把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    "只调整第二天用餐，其他日期和活动时间不变",
])
def LYH_test_scoped_meal_request_preserves_out_of_scope_draft_changes(LYH_catalogue_db, LYH_request):
    from ai.LYH_planning import LYH_activity_duration_minutes, LYH_minutes, LYH_open_status

    LYH_original = LYH_plan_with_noon_lunch()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_tampered_draft(LYH_original)
    LYH_events, LYH_llm = LYH_run_refine([LYH_draft], LYH_original, LYH_request)
    LYH_result = LYH_trip_card(LYH_events)

    assert LYH_result["plan_id"] == "B"
    assert LYH_result["LYH_complete"] is True and LYH_result["_refined"] is True
    assert LYH_result["LYH_preview_summary"].startswith("已预览第 2 天")
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    assert LYH_day(LYH_result, 1)["activities"][1]["time"] == "12:00"

    LYH_day_two = LYH_day(LYH_result, 2)
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州蚝烙", "潮州牛肉火锅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_original == LYH_snapshot
    assert LYH_llm.LYH_calls == 1

    for LYH_activity in LYH_day_two["activities"]:
        LYH_place_id = LYH_activity.get("LYH_place_id")
        if LYH_place_id in LYH_TEST_PLACES:
            LYH_place = LYH_TEST_PLACES[LYH_place_id]
            LYH_start = LYH_minutes(LYH_activity["time"])
            LYH_duration = LYH_activity_duration_minutes(LYH_activity)
            assert LYH_open_status(LYH_place, LYH_start, LYH_duration) is not False
            assert not (LYH_start < 1080 and LYH_start + LYH_duration > 720), f"下午留白被占用：{LYH_activity}"


def LYH_test_scoped_period_with_keep_times_preserves_slot_and_other_days(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "09:30", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "12:15", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:00", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "只把第二天的午餐换成顺路的其他商家，其他日期及活动时间保持原样",
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    LYH_day_two = LYH_day(LYH_result, 2)
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州蚝烙", "潮州卤鹅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_day_two["activities"][2] == LYH_snapshot["days"][1]["activities"][2]


def LYH_test_scoped_meal_keeps_locked_activity_even_when_draft_replaces_it(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_original["LYH_locked_activities"].append(
        {"LYH_day": 2, "LYH_time": "10:30", "LYH_place_id": "merchant:food:gongfucha"}
    )
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_tampered_draft(LYH_original)
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "只把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    )
    LYH_result = LYH_trip_card(LYH_events)
    LYH_day_two = LYH_day(LYH_result, 2)
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州工夫茶", "潮州牛肉火锅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][1] == LYH_snapshot["days"][1]["activities"][1]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]


def LYH_test_scoped_meal_keeps_required_point_and_required_meal(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_original["LYH_requirements"]["LYH_required"] = ["广济桥", "潮州工夫茶"]
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_tampered_draft(LYH_original)
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    )
    LYH_result = LYH_trip_card(LYH_events)
    LYH_day_two = LYH_day(LYH_result, 2)
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州工夫茶", "潮州牛肉火锅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_day_two["activities"][1] == LYH_snapshot["days"][1]["activities"][1]


def LYH_test_whole_plan_meal_request_still_adjusts_covered_days(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "title": "潮州古城", "activities": [
            {"time": "09:00", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "12:15", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "14:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "16:00", "name": "韩文公祠", "type": "culture",
             "LYH_place_id": "merchant:culture:hanwengongci"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "18:30", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
            {"time": "12:00", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "把全程的用餐都换成顺路的其他商家",
    )
    LYH_result = LYH_trip_card(LYH_events)
    LYH_day_one = LYH_day(LYH_result, 1)
    assert LYH_activity_times(LYH_day_one) == ["09:00", "12:15", "14:00", "16:00"]
    assert "潮州蚝烙" in LYH_activity_names(LYH_day_one)
    LYH_day_two = LYH_day(LYH_result, 2)
    assert "潮州牛肉火锅" in LYH_activity_names(LYH_day_two)
    assert "潮州卤鹅" not in LYH_activity_names(LYH_day_two)
    assert LYH_day_two["activities"][0]["name"] == "广济桥"
    assert LYH_day_two["activities"][0]["time"] == "09:00"
    assert LYH_original == LYH_snapshot


def LYH_test_scoped_meal_without_valid_merchant_returns_concrete_error(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "activities": [
            {"time": "12:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 2, "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "18:30", "name": "韩文公祠", "type": "culture",
             "LYH_place_id": "merchant:culture:hanwengongci"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "把第二天的用餐换成顺路的其他商家，其他日期及活动时间保持原样",
    )
    LYH_message = LYH_error_message(LYH_events)
    assert "可替换的用餐商家" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_original == LYH_snapshot


def LYH_test_scoped_period_without_activity_returns_concrete_error(LYH_catalogue_db):
    LYH_original = LYH_plan_with_noon_lunch()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "只换第二天下午的餐",
    )
    LYH_message = LYH_error_message(LYH_events)
    assert "下午" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_original == LYH_snapshot


def LYH_multiday_plan():
    LYH_plan = LYH_plan_with_noon_lunch()
    LYH_plan["days"][2]["activities"].append(
        LYH_make_activity("merchant:food:gongfucha", "18:30")
    )
    return LYH_plan


def LYH_multiday_tampered_draft():
    return {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "10:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "12:15", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "14:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
        ]},
        {"day": 2, "title": "越界改动", "activities": [
            {"time": "09:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "19:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 3, "title": "越界改动", "activities": [
            {"time": "10:00", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "13:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
            {"time": "19:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
        ]},
    ]}


def LYH_assert_multiday_result(LYH_result, LYH_snapshot):
    from ai.LYH_planning import LYH_activity_duration_minutes, LYH_minutes, LYH_open_status

    assert LYH_result["plan_id"] == "B"
    assert LYH_result["LYH_complete"] is True and LYH_result["_refined"] is True
    assert LYH_result["LYH_preview_summary"].startswith("已预览第 2、3 天")
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    LYH_day_two = LYH_day(LYH_result, 2)
    LYH_day_three = LYH_day(LYH_result, 3)
    assert LYH_day_two["title"] == LYH_snapshot["days"][1]["title"]
    assert LYH_day_three["title"] == LYH_snapshot["days"][2]["title"]
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州蚝烙", "潮州卤鹅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_day_two["activities"][2] == LYH_snapshot["days"][1]["activities"][2]
    assert LYH_activity_names(LYH_day_three) == ["龙湖古寨", "潮州牛肉火锅", "潮州工夫茶"]
    assert LYH_activity_times(LYH_day_three) == ["09:30", "12:00", "18:30"]
    assert LYH_day_three["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day_three["activities"][2] == LYH_snapshot["days"][2]["activities"][2]
    for LYH_day_number in (1, 2, 3):
        assert LYH_activity_times(LYH_day(LYH_result, LYH_day_number)) == LYH_activity_times(
            LYH_day(LYH_snapshot, LYH_day_number)
        )
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_result["LYH_requirements"].get("LYH_free_periods") == [{"day": 2, "period": "下午"}]
    assert LYH_result["LYH_requirements"].get("LYH_region") == "潮州"
    for LYH_activity in [LYH_activity for LYH_day_item in LYH_result["days"]
                         for LYH_activity in LYH_day_item["activities"]]:
        LYH_place_id = LYH_activity.get("LYH_place_id")
        if LYH_place_id in LYH_TEST_PLACES:
            LYH_start = LYH_minutes(LYH_activity["time"])
            LYH_duration = LYH_activity_duration_minutes(LYH_activity)
            assert LYH_open_status(LYH_TEST_PLACES[LYH_place_id], LYH_start, LYH_duration) is not False
    for LYH_activity in LYH_day_two["activities"]:
        LYH_start = LYH_minutes(LYH_activity["time"])
        LYH_duration = LYH_activity_duration_minutes(LYH_activity)
        assert not (LYH_start < 1080 and LYH_start + LYH_duration > 720), f"下午留白被占用：{LYH_activity}"


@pytest.mark.parametrize("LYH_request", [
    "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
    "只换第二天的午餐，只调整第三天的下午行程，其他日期及活动时间保持原样",
    "只换第二天午餐和第三天下午行程，其他日期及活动时间保持原样",
    "仅调整第二天午餐和第三天下午行程，其他日期及活动时间保持原样",
])
def LYH_test_multiday_targeted_request_preserves_unrequested_itinerary(LYH_catalogue_db, LYH_request):
    LYH_original = LYH_multiday_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_multiday_tampered_draft()
    LYH_events, LYH_llm = LYH_run_refine([LYH_draft], LYH_original, LYH_request)
    LYH_result = LYH_trip_card(LYH_events)
    LYH_assert_multiday_result(LYH_result, LYH_snapshot)
    LYH_confirmed = json.loads(json.dumps(LYH_result, ensure_ascii=False))
    LYH_assert_multiday_result(LYH_confirmed, LYH_snapshot)
    assert LYH_original == LYH_snapshot
    assert LYH_llm.LYH_calls == 1


def LYH_test_multiday_infer_scope_variants():
    from ai.LYH_planning import LYH_infer_scope

    LYH_plan = LYH_multiday_plan()
    LYH_scope = LYH_infer_scope(
        LYH_plan, "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样"
    )
    assert list(LYH_scope) == ["LYH_days"]
    assert [LYH_entry["day"] for LYH_entry in LYH_scope["LYH_days"]] == [2, 3]
    assert LYH_scope["LYH_days"][0]["period"] == "午餐"
    assert LYH_scope["LYH_days"][0]["LYH_types"] == ["food"]
    assert LYH_scope["LYH_days"][0]["LYH_keep_times"] is True
    assert LYH_scope["LYH_days"][1]["period"] == "下午"
    assert LYH_scope["LYH_days"][1]["LYH_keep_times"] is True
    for LYH_request in (
        "只换第二天午餐和第三天下午行程，其他日期及活动时间保持原样",
        "仅调整第二天午餐和第三天下午行程，其他日期及活动时间保持原样",
    ):
        LYH_parallel_scope = LYH_infer_scope(LYH_plan, LYH_request)
        assert [LYH_entry["day"] for LYH_entry in LYH_parallel_scope["LYH_days"]] == [2, 3]
        assert LYH_parallel_scope["LYH_days"][0]["period"] == "午餐"
        assert LYH_parallel_scope["LYH_days"][1]["period"] == "下午"
        assert all(LYH_entry.get("LYH_keep_times") for LYH_entry in LYH_parallel_scope["LYH_days"])
    LYH_shared_scope = LYH_infer_scope(LYH_plan, "调整第二天和第三天的下午行程，其他日期及活动时间保持原样")
    assert [LYH_entry["day"] for LYH_entry in LYH_shared_scope["LYH_days"]] == [2, 3]
    assert all(LYH_entry["period"] == "下午" for LYH_entry in LYH_shared_scope["LYH_days"])
    LYH_single_scope = LYH_infer_scope(LYH_plan, "只换第二天午餐，其他日期及活动时间保持原样")
    assert "LYH_days" not in LYH_single_scope
    assert LYH_single_scope["day"] == 2 and LYH_single_scope["period"] == "午餐"
    assert LYH_single_scope["LYH_types"] == ["food"]
    assert LYH_single_scope["LYH_keep_times"] is True
    assert LYH_infer_scope(LYH_plan, "把全程的用餐都换成顺路的其他商家") is None
    assert LYH_infer_scope(LYH_plan, "调整全程的下午行程") is None


def LYH_test_multiday_infeasible_target_reports_specific_day(LYH_catalogue_db):
    LYH_original = LYH_multiday_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
    )
    LYH_message = LYH_error_message(LYH_events)
    assert "第 3 天" in LYH_message and "下午" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_original == LYH_snapshot

    LYH_locked_original = LYH_multiday_plan()
    LYH_locked_original["LYH_locked_activities"].append(
        {"LYH_day": 2, "LYH_time": "10:30", "LYH_place_id": "merchant:food:gongfucha"}
    )
    LYH_locked_snapshot = deepcopy(LYH_locked_original)
    LYH_locked_events, LYH_locked_unused = LYH_run_refine(
        [LYH_multiday_tampered_draft()], LYH_locked_original,
        "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
    )
    LYH_locked_message = LYH_error_message(LYH_locked_events)
    assert "第 2 天" in LYH_locked_message and "午餐" in LYH_locked_message
    assert "原方案已保留" in LYH_locked_message
    assert LYH_locked_original == LYH_locked_snapshot


def LYH_test_multiday_activity_scope_preserves_target_time_and_other_days(LYH_catalogue_db):
    LYH_original = LYH_multiday_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "12:15", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "19:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "14:00", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
            {"time": "12:00", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "19:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "换第二天的午餐，调整第三天龙湖古寨，其他日期及活动时间保持原样",
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    LYH_day_two = LYH_day(LYH_result, 2)
    assert LYH_activity_names(LYH_day_two) == ["广济桥", "潮州蚝烙", "潮州卤鹅"]
    assert LYH_activity_times(LYH_day_two) == ["09:00", "10:30", "18:30"]
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_day_two["activities"][2] == LYH_snapshot["days"][1]["activities"][2]
    LYH_day_three = LYH_day(LYH_result, 3)
    assert LYH_activity_names(LYH_day_three) == ["开元寺", "潮州粿条", "潮州工夫茶"]
    assert LYH_activity_times(LYH_day_three) == ["09:30", "12:00", "18:30"]
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][2] == LYH_snapshot["days"][2]["activities"][2]
    for LYH_lock in LYH_snapshot["LYH_locked_activities"]:
        assert LYH_lock in LYH_result["LYH_locked_activities"]
    assert {"LYH_day": 3, "LYH_time": "09:30", "LYH_place_id": "merchant:culture:kaiyuansi"} in LYH_result["LYH_locked_activities"]
    assert LYH_result["LYH_preview_summary"].startswith("已预览第 2、3 天")
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_multiday_scope_and_merge_whole_plan_scope(LYH_catalogue_db):
    from ai.LYH_planning import LYH_merge_whole_plan

    LYH_scope = {"LYH_days": [
        {"day": 2, "period": "午餐", "LYH_types": ["food"], "LYH_keep_times": True},
        {"day": 3, "period": "下午", "LYH_keep_times": True},
    ]}
    LYH_original = LYH_multiday_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_multiday_tampered_draft()
    LYH_merged = LYH_merge_whole_plan(LYH_original, LYH_draft, LYH_scope=LYH_scope)
    assert LYH_day(LYH_merged, 1) == LYH_snapshot["days"][0]
    assert LYH_activity_names(LYH_day(LYH_merged, 2)) == ["广济桥", "潮州蚝烙", "潮州卤鹅"]
    assert LYH_activity_times(LYH_day(LYH_merged, 2)) == ["09:00", "10:30", "18:30"]
    assert LYH_day(LYH_merged, 2)["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_day(LYH_merged, 2)["activities"][2] == LYH_snapshot["days"][1]["activities"][2]
    assert LYH_activity_names(LYH_day(LYH_merged, 3)) == ["龙湖古寨", "潮州牛肉火锅", "潮州工夫茶"]
    assert LYH_activity_times(LYH_day(LYH_merged, 3)) == ["09:30", "12:00", "18:30"]
    assert LYH_day(LYH_merged, 3)["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day(LYH_merged, 3)["activities"][2] == LYH_snapshot["days"][2]["activities"][2]
    LYH_events, LYH_unused = LYH_run_refine(
        [LYH_draft], LYH_original,
        "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
        LYH_scope=LYH_scope,
    )
    LYH_result = LYH_trip_card(LYH_events)
    LYH_assert_multiday_result(LYH_result, LYH_snapshot)
    assert LYH_original == LYH_snapshot


def LYH_test_multiday_refine_api_sse_preview_and_error(LYH_catalogue_db):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.trip import router as LYH_trip_router
    from utils.dependencies import get_current_user
    import ai.refine_agent as LYH_refine_agent

    LYH_app = FastAPI()
    LYH_app.include_router(LYH_trip_router, prefix="/api/v1")

    async def LYH_current_user():
        return SimpleNamespace(id=1)

    LYH_app.dependency_overrides[get_current_user] = LYH_current_user
    LYH_client = TestClient(LYH_app)

    LYH_original = LYH_multiday_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_success_llm = LYH_stub_llm([LYH_multiday_tampered_draft()])
    with pytest.MonkeyPatch.context() as LYH_monkeypatch:
        LYH_monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_success_llm)
        LYH_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
        })
    assert LYH_response.status_code == 200
    assert LYH_response.headers["content-type"].startswith("text/event-stream")
    LYH_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_response.text.splitlines()
                  if LYH_line.startswith("data: ")]
    assert LYH_events[-1]["type"] == "done"
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert len(LYH_cards) == 1
    LYH_assert_multiday_result(LYH_cards[0], LYH_snapshot)

    LYH_error_draft = {"days": [
        {"day": 2, "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
        ]},
        {"day": 3, "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
        ]},
    ]}
    LYH_error_llm = LYH_stub_llm([LYH_error_draft])
    with pytest.MonkeyPatch.context() as LYH_monkeypatch:
        LYH_monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_error_llm)
        LYH_error_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样",
        })
    assert LYH_error_response.status_code == 200
    LYH_error_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_error_response.text.splitlines()
                        if LYH_line.startswith("data: ")]
    assert LYH_error_events[-1]["type"] == "done"
    assert not any(LYH_event["type"] == "trip_card" for LYH_event in LYH_error_events)
    LYH_error_messages = [LYH_event["message"] for LYH_event in LYH_error_events
                          if LYH_event["type"] == "error"]
    assert LYH_error_messages and "第 3 天" in LYH_error_messages[-1]
    assert "下午" in LYH_error_messages[-1] and "原方案已保留" in LYH_error_messages[-1]
    assert LYH_original == LYH_snapshot
