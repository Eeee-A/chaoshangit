"""RP-001 G6 返修回归：多日定向目标逐项校验、纠正重试与失败保留。"""

import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests.LYH_fixtures import LYH_TEST_VERSION, LYH_test_activity as LYH_make_activity


LYH_G6_REQUEST = "换第二天的午餐，调整第三天的下午行程，第一天及所有活动时间保持原样"


def LYH_g6_plan():
    from ai.LYH_planning import LYH_update_geometry

    LYH_plan = {
        "plan_id": "B",
        "title": "潮州3天 · 文化寻根",
        "theme": "文化寻根",
        "summary": "潮州3天 · 文化寻根",
        "days": [
            {"day": 1, "title": "潮州古城", "area": "潮州", "activities": [
                LYH_make_activity("merchant:culture:paifangjie", "09:00"),
                LYH_make_activity("merchant:food:niurouhuoguo", "12:00"),
            ]},
            {"day": 2, "title": "潮州非遗", "area": "潮州", "activities": [
                LYH_make_activity("merchant:culture:guangjiqiao", "09:00"),
                LYH_make_activity("merchant:food:haolao", "12:00"),
            ]},
            {"day": 3, "title": "潮州慢游", "area": "潮州", "activities": [
                LYH_make_activity("merchant:culture:longhuguzhai", "09:30"),
                LYH_make_activity("merchant:food:guotiao", "11:30"),
                LYH_make_activity("merchant:culture:hanwengongci", "14:30"),
            ]},
        ],
        "hotels": [],
        "transport": {},
        "tips": [],
        "enrichment": {"marker": "old-enrichment"},
        "LYH_locked_activities": [
            {"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "merchant:culture:paifangjie"},
            {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "merchant:culture:guangjiqiao"},
        ],
        "LYH_requirements": {
            "LYH_brief": "只在潮州，一定去广济桥",
            "LYH_required": ["广济桥"],
            "LYH_region": "潮州",
            "user_waypoints": [],
        },
        "LYH_catalogue_version": LYH_TEST_VERSION,
        "LYH_complete": True,
    }
    LYH_update_geometry(LYH_plan)
    return LYH_plan


def LYH_g6_draft(LYH_day2_name="潮州卤鹅", LYH_day2_id="merchant:food:lue",
                 LYH_day3_name="开元寺", LYH_day3_id="merchant:culture:kaiyuansi",
                 LYH_day1_lunch_time="12:15"):
    return {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "09:00", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": LYH_day1_lunch_time, "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:00", "name": LYH_day2_name, "type": "food",
             "LYH_place_id": LYH_day2_id},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
            {"time": "11:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "14:30", "name": LYH_day3_name, "type": "culture",
             "LYH_place_id": LYH_day3_id},
        ]},
    ]}


def LYH_g6_stub_llm(LYH_responses):
    LYH_state = {"calls": 0, "prompts": []}

    async def LYH_ainvoke(LYH_prompt):
        LYH_state["prompts"].append(LYH_prompt)
        LYH_index = min(LYH_state["calls"], len(LYH_responses) - 1)
        LYH_state["calls"] += 1
        LYH_response = LYH_responses[LYH_index]
        if isinstance(LYH_response, Exception):
            raise LYH_response
        LYH_content = (
            LYH_response
            if isinstance(LYH_response, str)
            else json.dumps(LYH_response, ensure_ascii=False)
        )
        LYH_message = SimpleNamespace()
        setattr(LYH_message, "content", LYH_content)
        return LYH_message

    LYH_llm = SimpleNamespace()
    setattr(LYH_llm, "ainvoke", LYH_ainvoke)
    setattr(LYH_llm, "LYH_state", LYH_state)
    return LYH_llm


def LYH_g6_collect(LYH_stream):
    async def LYH_run():
        LYH_events = []
        async for LYH_raw in LYH_stream:
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events

    return asyncio.run(LYH_run())


def LYH_g6_run_refine(LYH_responses, LYH_plan, LYH_request=LYH_G6_REQUEST, LYH_scope=None):
    import ai.refine_agent as LYH_refine_agent

    LYH_llm = LYH_g6_stub_llm(LYH_responses)
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_llm)
        LYH_events = LYH_g6_collect(LYH_refine_agent.refine_plan_stream(
            LYH_plan, LYH_request, scope=LYH_scope,
        ))
    return LYH_events, LYH_llm


def LYH_g6_day(LYH_plan, LYH_day_number):
    return next(
        LYH_day_item for LYH_day_item in LYH_plan["days"]
        if LYH_day_item.get("day") == LYH_day_number
    )


def LYH_g6_error(LYH_events):
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_events)
    LYH_errors = [LYH_event["message"] for LYH_event in LYH_events
                  if LYH_event.get("type") == "error"]
    assert len(LYH_errors) == 1, LYH_events
    return LYH_errors[0]


def LYH_test_multiday_targets_both_change_and_protect_other_arrangements(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine([LYH_g6_draft()], LYH_original)
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events
                 if LYH_event.get("type") == "trip_card"]
    assert len(LYH_cards) == 1
    LYH_result = LYH_cards[0]

    assert LYH_result["LYH_complete"] is True and LYH_result["_refined"] is True
    LYH_summary = LYH_result["LYH_preview_summary"]
    assert LYH_summary.startswith("已预览第 2、3 天")
    assert "第 2 天午餐" in LYH_summary and "潮州蚝烙" in LYH_summary and "潮州卤鹅" in LYH_summary
    assert "第 3 天下午" in LYH_summary and "韩文公祠" in LYH_summary and "开元寺" in LYH_summary

    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    LYH_day_two = LYH_g6_day(LYH_result, 2)
    assert LYH_day_two["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert [(LYH_item["time"], LYH_item["name"], LYH_item["LYH_place_id"])
            for LYH_item in LYH_day_two["activities"][1:]] == [
        ("12:00", "潮州卤鹅", "merchant:food:lue"),
    ]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][:2] == LYH_snapshot["days"][2]["activities"][:2]
    assert [(LYH_item["time"], LYH_item["name"], LYH_item["LYH_place_id"])
            for LYH_item in LYH_day_three["activities"][2:]] == [
        ("14:30", "开元寺", "merchant:culture:kaiyuansi"),
    ]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_original == LYH_snapshot
    assert LYH_llm.LYH_state["calls"] == 1


def LYH_test_multiday_missing_target_recovered_by_single_correction_retry(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_draft(
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_partial, LYH_g6_draft()], LYH_original,
    )
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events
                 if LYH_event.get("type") == "trip_card"]
    assert len(LYH_cards) == 1
    LYH_result = LYH_cards[0]

    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天下午" in LYH_correction_prompt
    assert "14:30 韩文公祠" in LYH_correction_prompt
    assert "补齐" in LYH_correction_prompt
    assert "第 2 天午餐" not in LYH_correction_prompt
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["name"] == "潮州卤鹅"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["name"] == "开元寺"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["time"] == "14:30"
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_original == LYH_snapshot


def LYH_test_multiday_partial_day3_unchanged_returns_error_without_preview(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_draft(
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine([LYH_partial], LYH_original)
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天下午" in LYH_message
    assert "14:30 韩文公祠" in LYH_message
    assert "原方案已保留" in LYH_message
    assert "第 2 天" not in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_multiday_both_targets_unchanged_returns_error_for_both(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine([LYH_unchanged], LYH_original)
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 2 天午餐" in LYH_message and "12:00 潮州蚝烙" in LYH_message
    assert "第 3 天下午" in LYH_message and "14:30 韩文公祠" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 2 天午餐时段" in LYH_correction_prompt
    assert "第 3 天下午时段" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot


def LYH_test_multiday_infeasible_target_keeps_original_with_reason(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_omitted = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:00", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
            {"time": "11:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
        ]},
    ]}
    LYH_events, LYH_unused = LYH_g6_run_refine([LYH_omitted], LYH_original)
    LYH_message = LYH_g6_error(LYH_events)
    assert "第 3 天" in LYH_message and "下午" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_original == LYH_snapshot

    LYH_locked_original = LYH_g6_plan()
    LYH_locked_original["LYH_locked_activities"].append(
        {"LYH_day": 3, "LYH_time": "14:30", "LYH_place_id": "merchant:culture:hanwengongci"}
    )
    LYH_locked_snapshot = deepcopy(LYH_locked_original)
    LYH_locked_events, LYH_locked_unused = LYH_g6_run_refine(
        [LYH_g6_draft()], LYH_locked_original,
    )
    LYH_locked_message = LYH_g6_error(LYH_locked_events)
    assert "第 3 天" in LYH_locked_message and "下午" in LYH_locked_message
    assert "原方案已保留" in LYH_locked_message
    assert LYH_locked_original == LYH_locked_snapshot


LYH_G6_WHOLE_DAY_REQUEST = "换第二天的午餐，重新安排第三天的行程，第一天及所有活动时间保持原样"
LYH_G6_ALL_WHOLE_DAY_REQUEST = "重新安排第二天的行程，重新安排第三天的行程，第一天及所有活动时间保持原样"
LYH_G6_ATTRACTION_REQUEST = (
    "换第二天的午餐，调整第三天下午的景点，第三天午餐保持原样，第一天及所有活动时间保持原样"
)


def LYH_g6_attraction_plan():
    from ai.LYH_planning import LYH_update_geometry

    LYH_plan = LYH_g6_plan()
    LYH_plan["days"][2]["activities"][1]["time"] = "12:00"
    LYH_update_geometry(LYH_plan)
    return LYH_plan


def LYH_g6_drifted_time_draft():
    LYH_draft = LYH_g6_draft(
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_draft["days"][2]["activities"][0]["time"] = "10:00"
    LYH_draft["days"][2]["activities"][1]["time"] = "12:30"
    LYH_draft["days"][2]["activities"][2]["time"] = "15:00"
    return LYH_draft


def LYH_g6_attraction_draft(
    LYH_day2_name="潮州卤鹅", LYH_day2_id="merchant:food:lue",
    LYH_day3_lunch_name="潮州粿条", LYH_day3_lunch_id="merchant:food:guotiao",
    LYH_day3_lunch_time="12:00",
    LYH_day3_attr_name="开元寺", LYH_day3_attr_id="merchant:culture:kaiyuansi",
    LYH_day3_attr_time="14:30",
    LYH_day1_lunch_time="12:15",
):
    return {"days": [
        {"day": 1, "title": "越界改动", "activities": [
            {"time": "09:00", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": LYH_day1_lunch_time, "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:00", "name": LYH_day2_name, "type": "food",
             "LYH_place_id": LYH_day2_id},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
            {"time": LYH_day3_lunch_time, "name": LYH_day3_lunch_name, "type": "food",
             "LYH_place_id": LYH_day3_lunch_id},
            {"time": LYH_day3_attr_time, "name": LYH_day3_attr_name, "type": "culture",
             "LYH_place_id": LYH_day3_attr_id},
        ]},
    ]}


def LYH_g6_trip_card(LYH_events):
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events
                 if LYH_event.get("type") == "trip_card"]
    assert len(LYH_cards) == 1
    return LYH_cards[0]


def LYH_test_whole_day_target_success_changes_day3_and_protects_others(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_g6_draft()], LYH_original, LYH_G6_WHOLE_DAY_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_g6_day(LYH_result, 2)["activities"][0] == LYH_snapshot["days"][1]["activities"][0]
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["name"] == "潮州卤鹅"
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["time"] == "12:00"
    assert LYH_g6_day(LYH_result, 3)["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_g6_day(LYH_result, 3)["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["name"] == "开元寺"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["time"] == "14:30"
    assert "第 2 天午餐" in LYH_result["LYH_preview_summary"]
    assert "第 3 天" in LYH_result["LYH_preview_summary"]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_original == LYH_snapshot


def LYH_test_whole_day_target_only_day2_changed_returns_error_for_day3(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_draft(
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_partial], LYH_original, LYH_G6_WHOLE_DAY_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert "第 2 天" not in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天整日行程" in LYH_correction_prompt
    assert "09:30 龙湖古寨" in LYH_correction_prompt
    assert "补齐" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot


def LYH_test_whole_day_targets_both_unchanged_returns_error_for_both(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, LYH_G6_WHOLE_DAY_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 2 天午餐时段未完成" in LYH_message
    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_whole_day_target_recovered_by_correction_retry(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_draft(
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_partial, LYH_g6_draft()], LYH_original, LYH_G6_WHOLE_DAY_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["name"] == "潮州卤鹅"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["name"] == "开元寺"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["time"] == "14:30"
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_original == LYH_snapshot


def LYH_test_whole_day_target_time_drift_only_not_counted_as_complete(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_g6_drifted_time_draft()], LYH_original, LYH_G6_WHOLE_DAY_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "仅时间变化不计为完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_all_whole_day_targets_unchanged_returns_error_for_both(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, LYH_G6_ALL_WHOLE_DAY_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 2 天整日行程未完成" in LYH_message
    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_all_whole_day_targets_changed_returns_preview(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_g6_draft()], LYH_original, LYH_G6_ALL_WHOLE_DAY_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["name"] == "潮州卤鹅"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["name"] == "开元寺"
    assert LYH_g6_day(LYH_result, 3)["activities"][2]["time"] == "14:30"
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_scope_expresses_type_and_preserved_lunch():
    from ai.LYH_planning import LYH_infer_scope

    LYH_scope = LYH_infer_scope(LYH_g6_attraction_plan(), LYH_G6_ATTRACTION_REQUEST)
    LYH_day_three = LYH_scope["LYH_days"][1]
    assert LYH_day_three["day"] == 3
    assert LYH_day_three["period"] == "下午"
    assert set(LYH_day_three["LYH_types"]) == {"culture", "scenery"}
    assert LYH_day_three["LYH_preserved_periods"] == ["午餐"]
    assert LYH_day_three["LYH_keep_times"] is True


def LYH_test_attraction_only_day3_lunch_change_rejected(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天下午景点未完成" in LYH_message
    assert "第 2 天午餐时段未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天午餐必须保持原样" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_codex_repro_lunch_replaced_attraction_unchanged_rejected(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天下午景点未完成" in LYH_message
    assert "14:30 韩文公祠" in LYH_message
    assert "原方案已保留" in LYH_message
    assert "第 2 天" not in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_and_lunch_both_correct_returns_preview(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_g6_attraction_draft()], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_g6_day(LYH_result, 2)["activities"][1]["name"] == "潮州卤鹅"
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert "第 3 天下午景点" in LYH_result["LYH_preview_summary"]
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_success_protects_lunch_even_when_draft_replaces_it(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["LYH_place_id"] == "merchant:food:guotiao"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_all_unchanged_returns_error_for_both(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_attraction_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 2 天午餐时段未完成" in LYH_message
    assert "第 3 天下午景点未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_attraction_correction_success_keeps_lunch(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_complete = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_partial, LYH_complete], LYH_original, LYH_G6_ATTRACTION_REQUEST,
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 2
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_original == LYH_snapshot


LYH_G6_EXPLICIT_DAY_REQUEST = "重新安排第三天的行程，第一天及所有活动时间保持原样"
LYH_G6_EXPLICIT_DAY_PROTECTED_REQUEST = (
    "重新安排第三天的行程，第三天午餐保持原样，所有活动时间保持原样"
)


def LYH_test_explicit_day_whole_day_unchanged_returns_error(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
        LYH_day1_lunch_time="12:00",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, LYH_G6_EXPLICIT_DAY_REQUEST, LYH_scope={"day": 3},
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天整日行程" in LYH_correction_prompt
    assert "09:30 龙湖古寨" in LYH_correction_prompt
    assert "补齐" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_without_keep_times_no_op_still_rejected(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
        LYH_day1_lunch_time="12:00",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, "重新安排第三天的行程", LYH_scope={"day": 3},
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_success_changes_day3_and_protects_others(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_g6_draft()], LYH_original, LYH_G6_EXPLICIT_DAY_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_g6_day(LYH_result, 1)["activities"][1]["time"] == "12:00"
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_result["LYH_preview_summary"].startswith("已预览第 3 天")
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_scope_merges_text_protections():
    from ai.LYH_planning import LYH_request_protections, LYH_scope_merge_protections

    LYH_keep_times, LYH_preserved = LYH_request_protections(LYH_G6_EXPLICIT_DAY_PROTECTED_REQUEST)
    assert LYH_keep_times is True
    assert LYH_preserved[3]["periods"] == ["午餐"]
    LYH_scope = LYH_scope_merge_protections({"day": 3}, LYH_keep_times, LYH_preserved)
    assert LYH_scope["day"] == 3
    assert LYH_scope["LYH_keep_times"] is True
    assert LYH_scope["LYH_preserved_periods"] == ["午餐"]
    LYH_original_scope = {"day": 3}
    LYH_scope_merge_protections(LYH_original_scope, LYH_keep_times, LYH_preserved)
    assert LYH_original_scope == {"day": 3}

    LYH_keep_times_plain, LYH_preserved_plain = LYH_request_protections("午餐保持原样")
    assert LYH_keep_times_plain is False
    assert LYH_preserved_plain[None]["periods"] == ["午餐"]
    LYH_plain_scope = LYH_scope_merge_protections({"day": 3}, LYH_keep_times_plain, LYH_preserved_plain)
    assert LYH_plain_scope["LYH_preserved_periods"] == ["午餐"]


def LYH_test_explicit_day_protected_lunch_time_drift_rejected(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_lunch_time="12:15",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_EXPLICIT_DAY_PROTECTED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天午餐必须保持原样" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_protected_lunch_and_real_reorder_succeeds(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_lunch_time="12:15",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_EXPLICIT_DAY_PROTECTED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_protected_lunch_correction_retry_succeeds(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_partial = LYH_g6_attraction_draft(
        LYH_day3_lunch_time="12:15",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_complete = LYH_g6_attraction_draft(LYH_day3_lunch_time="12:15")
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_partial, LYH_complete], LYH_original,
        LYH_G6_EXPLICIT_DAY_PROTECTED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天整日行程" in LYH_correction_prompt
    assert "第 3 天午餐必须保持原样" in LYH_correction_prompt
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_refine_api_sse_error_and_preview(LYH_catalogue_db):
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

    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_draft(
        LYH_day2_name="潮州蚝烙", LYH_day2_id="merchant:food:haolao",
        LYH_day3_name="韩文公祠", LYH_day3_id="merchant:culture:hanwengongci",
        LYH_day1_lunch_time="12:00",
    )
    LYH_error_llm = LYH_g6_stub_llm([LYH_unchanged])
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_error_llm)
        LYH_error_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": LYH_G6_EXPLICIT_DAY_REQUEST,
            "scope": {"day": 3},
        })
    assert LYH_error_response.status_code == 200
    LYH_error_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_error_response.text.splitlines()
                        if LYH_line.startswith("data: ")]
    assert LYH_error_events[-1]["type"] == "done"
    assert not any(LYH_event["type"] == "trip_card" for LYH_event in LYH_error_events)
    LYH_error_messages = [LYH_event["message"] for LYH_event in LYH_error_events
                          if LYH_event["type"] == "error"]
    assert LYH_error_messages and "第 3 天整日行程未完成" in LYH_error_messages[-1]
    assert "原方案已保留" in LYH_error_messages[-1]

    LYH_success_llm = LYH_g6_stub_llm([LYH_g6_draft()])
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_success_llm)
        LYH_success_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": LYH_G6_EXPLICIT_DAY_REQUEST,
            "scope": {"day": 3},
        })
    assert LYH_success_response.status_code == 200
    LYH_success_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_success_response.text.splitlines()
                          if LYH_line.startswith("data: ")]
    assert LYH_success_events[-1]["type"] == "done"
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_success_events
                 if LYH_event["type"] == "trip_card"]
    assert len(LYH_cards) == 1
    assert LYH_g6_day(LYH_cards[0], 3)["activities"][2]["name"] == "开元寺"
    assert LYH_original == LYH_snapshot


LYH_G6_CONCISE_LUNCH_REQUESTS = (
    "重新安排第三天的行程，保留原来的午餐，所有活动时间保持原样",
    "重新安排第三天的行程，保留午餐，所有活动时间保持原样",
    "重新安排第三天的行程，午餐保留，所有活动时间保持原样",
)


def LYH_test_request_protections_recognizes_concise_lunch_preservation():
    from ai.LYH_planning import (
        LYH_infer_scope,
        LYH_request_protections,
        LYH_scope_merge_protections,
    )

    for LYH_request in LYH_G6_CONCISE_LUNCH_REQUESTS:
        LYH_keep_times, LYH_preserved = LYH_request_protections(LYH_request)
        assert LYH_keep_times is True
        LYH_periods = {
            LYH_period
            for LYH_entry in LYH_preserved.values()
            for LYH_period in (LYH_entry.get("periods") or [])
        }
        assert "午餐" in LYH_periods
        LYH_scope = LYH_scope_merge_protections({"day": 3}, LYH_keep_times, LYH_preserved)
        assert LYH_scope["day"] == 3
        assert LYH_scope["LYH_keep_times"] is True
        assert LYH_scope["LYH_preserved_periods"] == ["午餐"]
        LYH_inferred = LYH_infer_scope(LYH_g6_attraction_plan(), LYH_request)
        assert LYH_inferred["day"] == 3
        assert LYH_inferred["LYH_keep_times"] is True
        assert LYH_inferred["LYH_preserved_periods"] == ["午餐"]

    LYH_day_keep_times, LYH_day_preserved = LYH_request_protections("第三天保留原来的午餐")
    assert LYH_day_keep_times is False
    assert LYH_day_preserved[3]["periods"] == ["午餐"]


def LYH_test_request_protections_does_not_confuse_dinner_or_modify_lunch():
    from ai.LYH_planning import LYH_request_protections

    LYH_keep_times, LYH_preserved = LYH_request_protections(
        "重新安排第三天的行程，保留晚餐，所有活动时间保持原样"
    )
    assert LYH_keep_times is True
    LYH_periods = {
        LYH_period
        for LYH_entry in LYH_preserved.values()
        for LYH_period in (LYH_entry.get("periods") or [])
    }
    assert "晚餐" in LYH_periods
    assert "午餐" not in LYH_periods

    for LYH_request in (
        "重新安排第三天的行程，换午餐，所有活动时间保持原样",
        "重新安排第三天的行程，调整午餐，所有活动时间保持原样",
    ):
        LYH_unused_keep_times, LYH_modify_preserved = LYH_request_protections(LYH_request)
        assert all(
            "午餐" not in (LYH_entry.get("periods") or [])
            for LYH_entry in LYH_modify_preserved.values()
        )


@pytest.mark.parametrize("LYH_request", LYH_G6_CONCISE_LUNCH_REQUESTS)
def LYH_test_explicit_day_concise_lunch_protection_rejects_lunch_only_change(
    LYH_catalogue_db, LYH_request,
):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_request, LYH_scope={"day": 3},
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天" in LYH_message
    assert "第 3 天整日行程未完成" in LYH_message
    assert "12:00 潮州粿条" in LYH_message
    assert "merchant:food:guotiao" in LYH_message
    assert "候选预览中仍保持原方案" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    LYH_correction_prompt = LYH_llm.LYH_state["prompts"][1]
    assert "第 3 天午餐必须保持原样" in LYH_correction_prompt
    assert "12:00 潮州粿条" in LYH_correction_prompt
    assert LYH_original == LYH_snapshot
    LYH_day_three = LYH_g6_day(LYH_original, 3)
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["LYH_place_id"] == "merchant:food:guotiao"
    assert LYH_day_three["activities"][1]["time"] == "12:00"


def LYH_test_free_text_concise_lunch_protection_rejects_lunch_only_change(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_CONCISE_LUNCH_REQUESTS[0],
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "12:00 潮州粿条" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


@pytest.mark.parametrize("LYH_request", LYH_G6_CONCISE_LUNCH_REQUESTS)
def LYH_test_explicit_day_concise_lunch_protection_keeps_lunch_and_completes_attraction(
    LYH_catalogue_db, LYH_request,
):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_lunch_time="12:15",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_request, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]
    assert LYH_day_three["activities"][1]["name"] == "潮州粿条"
    assert LYH_day_three["activities"][1]["LYH_place_id"] == "merchant:food:guotiao"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_day_three["activities"][2]["name"] == "开元寺"
    assert LYH_day_three["activities"][2]["time"] == "14:30"
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_preserved_dinner_does_not_protect_lunch(LYH_catalogue_db):
    LYH_original = LYH_g6_attraction_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_attraction_draft(
        LYH_day3_lunch_name="潮州工夫茶", LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_attr_name="韩文公祠", LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original,
        "重新安排第三天的行程，保留晚餐，所有活动时间保持原样",
        LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert LYH_day_three["activities"][1]["name"] == "潮州工夫茶"
    assert LYH_day_three["activities"][1]["LYH_place_id"] == "merchant:food:gongfucha"
    assert LYH_day_three["activities"][1]["time"] == "12:00"
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_keep_times_omitted_locked_activity_restored(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_original["LYH_locked_activities"].append(
        {"LYH_day": 3, "LYH_time": "09:30", "LYH_place_id": "merchant:culture:longhuguzhai"}
    )
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "11:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "14:30", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
        ]},
    ]}
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original,
        "重新安排第三天的行程，所有活动时间保持原样",
        LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert [(LYH_item["time"], LYH_item["name"], LYH_item["LYH_place_id"])
            for LYH_item in LYH_day_three["activities"]] == [
        ("09:30", "龙湖古寨", "merchant:culture:longhuguzhai"),
        ("11:30", "潮州粿条", "merchant:food:guotiao"),
        ("14:30", "开元寺", "merchant:culture:kaiyuansi"),
    ]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_keep_times_omitted_required_and_locked_day2_restored(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "12:00", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original,
        "重新安排第二天的行程，所有活动时间保持原样",
        LYH_scope={"day": 2},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 3) == LYH_snapshot["days"][2]
    LYH_day_two = LYH_g6_day(LYH_result, 2)
    assert [(LYH_item["time"], LYH_item["name"], LYH_item["LYH_place_id"])
            for LYH_item in LYH_day_two["activities"]] == [
        ("09:00", "广济桥", "merchant:culture:guangjiqiao"),
        ("12:00", "潮州卤鹅", "merchant:food:lue"),
    ]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_original == LYH_snapshot


def LYH_test_explicit_day_keep_times_omitted_lunch_places_attraction_in_target_slot(LYH_catalogue_db):
    LYH_original = LYH_g6_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 3, "title": "潮州慢游", "activities": [
            {"time": "09:30", "name": "龙湖古寨", "type": "culture",
             "LYH_place_id": "merchant:culture:longhuguzhai"},
            {"time": "14:30", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
        ]},
    ]}
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original,
        "重新安排第三天的行程，所有活动时间保持原样",
        LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    LYH_day_three_times = {LYH_item["name"]: LYH_item["time"]
                           for LYH_item in LYH_day_three["activities"]}
    assert LYH_day_three_times.get("龙湖古寨") == "09:30"
    assert LYH_day_three_times.get("开元寺") == "14:30"
    assert "韩文公祠" not in LYH_day_three_times
    assert all(not (LYH_item["name"] == "开元寺" and LYH_item["time"] == "11:30")
               for LYH_item in LYH_day_three["activities"])
    assert LYH_original == LYH_snapshot


LYH_G6_D01_LOCKED_REQUEST = "重新安排第三天的行程，保留原来的午餐，所有活动时间保持原样"
LYH_G6_D01_KEEP_TIMES_REQUEST = "重新安排第三天的行程，所有活动时间保持原样"
LYH_G6_D01_CONCISE_LUNCH_REQUEST = "重新安排第三天的行程，保留午餐，所有活动时间保持原样"


def LYH_g6_d01_plan(LYH_required_day3=False):
    from ai.LYH_planning import LYH_update_geometry

    LYH_plan = LYH_g6_attraction_plan()
    LYH_plan["days"][2]["activities"][0]["time"] = "09:00"
    if LYH_required_day3:
        LYH_plan["LYH_requirements"]["LYH_required"] = ["广济桥", "龙湖古寨"]
    else:
        LYH_plan["LYH_locked_activities"].append(
            {"LYH_day": 3, "LYH_time": "09:00", "LYH_place_id": "merchant:culture:longhuguzhai"}
        )
    LYH_update_geometry(LYH_plan)
    return LYH_plan


def LYH_g6_d01_draft(
    LYH_include_locked=True,
    LYH_include_lunch=True,
    LYH_day3_lunch_name="潮州粿条",
    LYH_day3_lunch_id="merchant:food:guotiao",
    LYH_day3_lunch_time="12:00",
    LYH_day3_attr_name="开元寺",
    LYH_day3_attr_id="merchant:culture:kaiyuansi",
    LYH_day3_attr_time="14:30",
):
    LYH_day3_activities = []
    if LYH_include_locked:
        LYH_day3_activities.append({
            "time": "09:00", "name": "龙湖古寨", "type": "culture",
            "LYH_place_id": "merchant:culture:longhuguzhai",
        })
    if LYH_include_lunch:
        LYH_day3_activities.append({
            "time": LYH_day3_lunch_time, "name": LYH_day3_lunch_name, "type": "food",
            "LYH_place_id": LYH_day3_lunch_id,
        })
    LYH_day3_activities.append({
        "time": LYH_day3_attr_time, "name": LYH_day3_attr_name, "type": "culture",
        "LYH_place_id": LYH_day3_attr_id,
    })
    return {"days": [
        {"day": 1, "title": "潮州古城", "activities": [
            {"time": "09:00", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "12:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "12:00", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
        ]},
        {"day": 3, "title": "潮州慢游", "activities": LYH_day3_activities},
    ]}


def LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot):
    assert LYH_g6_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_g6_day(LYH_result, 2) == LYH_snapshot["days"][1]
    LYH_day_three = LYH_g6_day(LYH_result, 3)
    assert [(LYH_item["time"], LYH_item["name"], LYH_item["LYH_place_id"])
            for LYH_item in LYH_day_three["activities"]] == [
        ("09:00", "龙湖古寨", "merchant:culture:longhuguzhai"),
        ("12:00", "潮州粿条", "merchant:food:guotiao"),
        ("14:30", "开元寺", "merchant:culture:kaiyuansi"),
    ]
    assert LYH_day_three["activities"][0] == LYH_snapshot["days"][2]["activities"][0]
    assert LYH_day_three["activities"][1] == LYH_snapshot["days"][2]["activities"][1]


def LYH_test_d01_explicit_day_missing_locked_restored_and_preview_succeeds(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_d01_draft(LYH_include_locked=False)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_D01_LOCKED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert not any(LYH_event.get("type") == "error" for LYH_event in LYH_events)
    LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot)
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥"]
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_missing_required_restored_and_preview_succeeds(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan(LYH_required_day3=True)
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_d01_draft(LYH_include_locked=False)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_D01_LOCKED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert not any(LYH_event.get("type") == "error" for LYH_event in LYH_events)
    LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot)
    assert LYH_result["LYH_requirements"].get("LYH_required") == ["广济桥", "龙湖古寨"]
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_missing_lunch_restored_without_slot_shift(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_d01_draft(LYH_include_lunch=False)
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_D01_KEEP_TIMES_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    assert not any(LYH_event.get("type") == "error" for LYH_event in LYH_events)
    LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot)
    assert "韩文公祠" not in [LYH_item["name"] for LYH_item in LYH_g6_day(LYH_result, 3)["activities"]]
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_normal_change_preview_succeeds(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_d01_draft()
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_D01_LOCKED_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot)
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_concise_lunch_wording_keeps_lunch(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = LYH_g6_d01_draft(
        LYH_include_locked=False,
        LYH_day3_lunch_name="潮州工夫茶",
        LYH_day3_lunch_id="merchant:food:gongfucha",
        LYH_day3_lunch_time="12:15",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_draft], LYH_original, LYH_G6_D01_CONCISE_LUNCH_REQUEST, LYH_scope={"day": 3},
    )
    LYH_result = LYH_g6_trip_card(LYH_events)

    assert LYH_llm.LYH_state["calls"] == 1
    LYH_g6_d01_assert_day3_success(LYH_result, LYH_snapshot)
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_no_change_errors_after_single_correction(LYH_catalogue_db):
    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_unchanged = LYH_g6_d01_draft(
        LYH_day3_attr_name="韩文公祠",
        LYH_day3_attr_id="merchant:culture:hanwengongci",
    )
    LYH_events, LYH_llm = LYH_g6_run_refine(
        [LYH_unchanged], LYH_original, LYH_G6_D01_KEEP_TIMES_REQUEST, LYH_scope={"day": 3},
    )
    LYH_message = LYH_g6_error(LYH_events)

    assert "第 3 天整日行程未完成" in LYH_message
    assert "原方案已保留" in LYH_message
    assert LYH_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot


def LYH_test_d01_explicit_day_sse_missing_locked_preview_and_no_change_error(LYH_catalogue_db):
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

    LYH_original = LYH_g6_d01_plan()
    LYH_snapshot = deepcopy(LYH_original)

    LYH_success_llm = LYH_g6_stub_llm([
        LYH_g6_d01_draft(LYH_include_locked=False)
    ])
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_success_llm)
        LYH_success_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": LYH_G6_D01_LOCKED_REQUEST,
            "scope": {"day": 3},
        })
    assert LYH_success_response.status_code == 200
    LYH_success_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_success_response.text.splitlines()
                          if LYH_line.startswith("data: ")]
    assert LYH_success_events[-1]["type"] == "done"
    assert not any(LYH_event["type"] == "error" for LYH_event in LYH_success_events)
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_success_events
                 if LYH_event["type"] == "trip_card"]
    assert len(LYH_cards) == 1
    LYH_g6_d01_assert_day3_success(LYH_cards[0], LYH_snapshot)
    assert LYH_success_llm.LYH_state["calls"] == 1
    assert LYH_original == LYH_snapshot

    LYH_error_llm = LYH_g6_stub_llm([
        LYH_g6_d01_draft(
            LYH_day3_attr_name="韩文公祠",
            LYH_day3_attr_id="merchant:culture:hanwengongci",
        )
    ])
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_error_llm)
        LYH_error_response = LYH_client.post("/api/v1/trip/plan/refine", json={
            "plan": LYH_original,
            "request": LYH_G6_D01_KEEP_TIMES_REQUEST,
            "scope": {"day": 3},
        })
    assert LYH_error_response.status_code == 200
    LYH_error_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_error_response.text.splitlines()
                        if LYH_line.startswith("data: ")]
    assert LYH_error_events[-1]["type"] == "done"
    assert not any(LYH_event["type"] == "trip_card" for LYH_event in LYH_error_events)
    LYH_error_messages = [LYH_event["message"] for LYH_event in LYH_error_events
                          if LYH_event["type"] == "error"]
    assert len(LYH_error_messages) == 1
    assert "第 3 天整日行程未完成" in LYH_error_messages[0]
    assert "原方案已保留" in LYH_error_messages[0]
    assert LYH_error_llm.LYH_state["calls"] == 2
    assert LYH_original == LYH_snapshot
