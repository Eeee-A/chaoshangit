"""RP-001 微调回归测试：单日、整套、模型草案异常与失败保留旧版。"""

import asyncio
import json
import sys
import types
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests.LYH_fixtures import LYH_plan_b, LYH_TEST_PLACES


class LYH_StubLLM:
    def __init__(self, LYH_responses):
        self.LYH_responses = list(LYH_responses)
        self.LYH_prompts = []
        self.LYH_calls = 0

    async def ainvoke(self, LYH_prompt):
        self.LYH_prompts.append(LYH_prompt)
        LYH_response = self.LYH_responses[min(self.LYH_calls, len(self.LYH_responses) - 1)]
        self.LYH_calls += 1
        if isinstance(LYH_response, Exception):
            raise LYH_response
        if isinstance(LYH_response, str):
            LYH_content = LYH_response
        else:
            LYH_content = json.dumps(LYH_response, ensure_ascii=False)
        return SimpleNamespace(content=LYH_content)


class LYH_SlowLLM:
    def __init__(self, LYH_delay=0.3):
        self.LYH_delay = LYH_delay

    async def ainvoke(self, LYH_prompt):
        await asyncio.sleep(self.LYH_delay)
        return SimpleNamespace(content=json.dumps({"days": []}, ensure_ascii=False))


def LYH_collect(LYH_stream):
    async def LYH_run():
        LYH_events = []
        async for LYH_raw in LYH_stream:
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events

    return asyncio.run(LYH_run())


def LYH_run_refine(monkeypatch, LYH_responses, LYH_plan, LYH_request, LYH_scope=None,
                   LYH_constraints=None, LYH_request_fields=None):
    import ai.refine_agent as LYH_refine_agent

    LYH_llm = LYH_StubLLM(LYH_responses)
    monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_llm)
    LYH_events = LYH_collect(LYH_refine_agent.refine_plan_stream(
        LYH_plan, LYH_request, scope=LYH_scope, constraints=LYH_constraints,
        LYH_request_fields=LYH_request_fields,
    ))
    return LYH_events, LYH_llm


def LYH_trip_card(LYH_events):
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events if LYH_event.get("type") == "trip_card"]
    assert LYH_cards, f"没有 trip_card 预览：{LYH_events}"
    return LYH_cards[-1]


def LYH_day(LYH_plan, LYH_day_number):
    return next(LYH_day_item for LYH_day_item in LYH_plan["days"]
                if LYH_day_item["day"] == LYH_day_number)


def LYH_activity_names(LYH_day_item):
    return [LYH_activity["name"] for LYH_activity in LYH_day_item["activities"]]


def test_single_day_refine_preserves_other_days_and_explains_change(monkeypatch, LYH_catalogue_db):
    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "title": "模型越界改动", "activities": [
            {"time": "10:00", "name": "汕头小公园", "type": "scenery",
             "LYH_place_id": "merchant:scenery:xiaogongyuan"},
        ]},
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, LYH_llm = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "把第 2 天的上午茶点换成潮州粿条", LYH_scope={"day": 2},
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_result["plan_id"] == "B"
    assert LYH_result["LYH_complete"] is True and LYH_result["_refined"] is True
    assert LYH_result["LYH_preview_summary"]
    assert "潮州工夫茶" in LYH_result["LYH_preview_summary"]
    assert "潮州粿条" in LYH_result["LYH_preview_summary"]
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    assert LYH_day(LYH_result, 2)["activities"][1]["name"] == "潮州粿条"
    LYH_guangji = next(LYH_item for LYH_item in LYH_day(LYH_result, 2)["activities"]
                       if LYH_item["name"] == "广济桥")
    assert LYH_guangji["time"] == "09:00" and LYH_guangji["LYH_place_id"] == "merchant:culture:guangjiqiao"
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    assert LYH_original == LYH_snapshot
    assert LYH_llm.LYH_calls == 1


def test_whole_plan_refine_preserves_required_locks_free_and_unaffected_days(monkeypatch, LYH_catalogue_db):
    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "10:00", "name": "潮州工夫茶", "type": "food",
             "LYH_place_id": "merchant:food:gongfucha"},
            {"time": "14:30", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
        ]},
    ]}
    LYH_events, _ = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "减少折返，优化全程游览顺序",
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_result["LYH_complete"] is True and LYH_result["_refined"] is True
    assert len(LYH_result["days"]) == len(LYH_snapshot["days"]) == 3
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    LYH_names = LYH_activity_names(LYH_day(LYH_result, 2))
    assert "广济桥" in LYH_names
    LYH_guangji = next(LYH_item for LYH_item in LYH_day(LYH_result, 2)["activities"]
                       if LYH_item["name"] == "广济桥")
    assert LYH_guangji["time"] == "09:00"
    assert LYH_result["LYH_locked_activities"] == LYH_snapshot["LYH_locked_activities"]
    for LYH_item in LYH_day(LYH_result, 2)["activities"]:
        LYH_minute = int(LYH_item["time"][:2]) * 60 + int(LYH_item["time"][3:])
        LYH_duration = 60 if LYH_item["type"] == "food" else 45
        assert not (LYH_minute < 1080 and LYH_minute + LYH_duration > 720), f"下午留白被占用：{LYH_item}"
    assert LYH_result["route_geo"]["waypoints"] == [
        {"name": LYH_item["name"], "lat": LYH_item["lat"], "lng": LYH_item["lng"],
         "LYH_place_id": LYH_item.get("LYH_place_id")}
        for LYH_day_item in LYH_result["days"]
        for LYH_item in LYH_day_item["activities"]
        if LYH_item.get("lat") is not None and LYH_item.get("lng") is not None and LYH_item.get("name")
    ]
    from ai.LYH_itinerary import LYH_describe_itinerary

    LYH_expected_summary = deepcopy(LYH_result)
    LYH_describe_itinerary(LYH_expected_summary)
    assert LYH_result["summary"] == LYH_expected_summary["summary"]
    assert LYH_result["summary"].startswith(LYH_result["title"])
    assert "潮州" in LYH_result["summary"]
    assert LYH_original == LYH_snapshot


def test_single_day_scope_applies_constraints_example(monkeypatch, LYH_catalogue_db):
    from ai.LYH_planning import LYH_allowed, LYH_minutes, LYH_open_status

    LYH_original = LYH_plan_b()
    LYH_original["LYH_locked_activities"] = [
        LYH_lock for LYH_lock in LYH_original["LYH_locked_activities"]
        if LYH_lock["LYH_day"] != 2
    ]
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "10:30", "name": "潮州粿条", "type": "food",
             "LYH_place_id": "merchant:food:guotiao"},
            {"time": "14:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_events, _ = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "只在潮州，一定去广济桥，第二天下午留空", LYH_scope={"day": 2},
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_result["LYH_complete"] is True
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    LYH_day_two_names = LYH_activity_names(LYH_day(LYH_result, 2))
    assert "广济桥" in LYH_day_two_names
    for LYH_activity in LYH_day(LYH_result, 2)["activities"]:
        LYH_place_id = LYH_activity.get("LYH_place_id")
        if LYH_place_id in LYH_TEST_PLACES:
            assert LYH_allowed(LYH_TEST_PLACES[LYH_place_id], {"LYH_region": "潮州"}) is True
        LYH_minute = LYH_minutes(LYH_activity["time"])
        LYH_duration_minutes = 60 if LYH_activity["type"] == "food" else 45
        assert not (LYH_minute < 1080 and LYH_minute + LYH_duration_minutes > 720), f"下午留白被占用：{LYH_activity}"
    LYH_guangji = next(LYH_activity for LYH_activity in LYH_day(LYH_result, 2)["activities"]
                       if LYH_activity["name"] == "广济桥")
    assert LYH_open_status(LYH_TEST_PLACES["merchant:culture:guangjiqiao"],
                           LYH_minutes(LYH_guangji["time"]), 45) is True
    assert LYH_original == LYH_snapshot


def test_whole_plan_repairs_missing_required_invalid_time_and_region(monkeypatch, LYH_catalogue_db):
    from ai.LYH_planning import LYH_allowed, LYH_minutes, LYH_open_status

    LYH_original = LYH_plan_b()
    LYH_original["days"][1]["activities"] = [
        LYH_item for LYH_item in LYH_original["days"][1]["activities"]
        if LYH_item["name"] != "广济桥"
    ]
    LYH_original["LYH_locked_activities"] = [
        LYH_lock for LYH_lock in LYH_original["LYH_locked_activities"]
        if LYH_lock["LYH_day"] != 2
    ]
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 1, "activities": [
            {"time": "25:99", "name": "牌坊街", "type": "culture",
             "LYH_place_id": "merchant:culture:paifangjie"},
            {"time": "11:30", "name": "汕头小公园", "type": "scenery",
             "LYH_place_id": "merchant:scenery:xiaogongyuan"},
        ]},
        {"day": 2, "activities": [
            {"time": "14:00", "name": "潮州牛肉火锅", "type": "food",
             "LYH_place_id": "merchant:food:niurouhuoguo"},
        ]},
    ]}
    LYH_events, _ = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "只在潮州，一定去广济桥，第二天下午留空",
    )
    LYH_result = LYH_trip_card(LYH_events)
    assert len(LYH_result["days"]) == 3
    LYH_day_three_signature = [(LYH_item["name"], LYH_item["time"], LYH_item.get("LYH_place_id"))
                               for LYH_item in LYH_day(LYH_result, 3)["activities"]]
    assert ("龙湖古寨", "09:30", "merchant:culture:longhuguzhai") in LYH_day_three_signature
    assert ("潮州粿条", "12:00", "merchant:food:guotiao") in LYH_day_three_signature
    LYH_day_one = LYH_day(LYH_result, 1)
    assert LYH_day_one["activities"][0]["name"] == "牌坊街"
    assert LYH_day_one["activities"][0]["time"] == "09:00"
    LYH_all_names = [LYH_activity["name"] for LYH_day_item in LYH_result["days"]
                     for LYH_activity in LYH_day_item["activities"]]
    assert "广济桥" in LYH_all_names
    assert "汕头小公园" not in LYH_all_names
    LYH_guangji = next(LYH_activity for LYH_day_item in LYH_result["days"]
                       for LYH_activity in LYH_day_item["activities"]
                       if LYH_activity["name"] == "广济桥")
    LYH_place = LYH_TEST_PLACES["merchant:culture:guangjiqiao"]
    LYH_start = LYH_minutes(LYH_guangji["time"])
    assert LYH_open_status(LYH_place, LYH_start, 45) is True
    for LYH_day_item in LYH_result["days"]:
        for LYH_activity in LYH_day_item["activities"]:
            LYH_place_id = LYH_activity.get("LYH_place_id")
            if LYH_place_id in LYH_TEST_PLACES:
                assert LYH_allowed(LYH_TEST_PLACES[LYH_place_id], {"LYH_region": "潮州"}) is True
    for LYH_activity in LYH_day(LYH_result, 2)["activities"]:
        LYH_minute = LYH_minutes(LYH_activity["time"])
        LYH_duration_minutes = 60 if LYH_activity["type"] == "food" else 45
        assert not (LYH_minute < 1080 and LYH_minute + LYH_duration_minutes > 720), f"下午留白被占用：{LYH_activity}"
    assert LYH_original == LYH_snapshot


def test_single_day_invalid_time_returns_concrete_error(monkeypatch, LYH_catalogue_db):
    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "title": "潮州非遗", "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "25:99", "name": "开元寺", "type": "culture",
             "LYH_place_id": "merchant:culture:kaiyuansi"},
        ]},
    ]}
    LYH_events, _ = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "调整第 2 天下午的参观", LYH_scope={"day": 2},
    )
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_events)
    LYH_errors = [LYH_event["message"] for LYH_event in LYH_events if LYH_event.get("type") == "error"]
    assert LYH_errors and "25:99" in LYH_errors[-1] and "第 2 天" in LYH_errors[-1]
    assert "调整失败，请重试" not in LYH_errors[-1]
    assert LYH_original == LYH_snapshot


def test_infeasible_required_point_returns_concrete_error(monkeypatch, LYH_catalogue_db):
    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
        ]},
    ]}
    LYH_events, _ = LYH_run_refine(
        monkeypatch, [LYH_draft], LYH_original,
        "一定去不存在的地方",
    )
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_events)
    LYH_errors = [LYH_event["message"] for LYH_event in LYH_events if LYH_event.get("type") == "error"]
    assert LYH_errors and "不存在的地方" in LYH_errors[-1] and "必去点" in LYH_errors[-1]
    assert LYH_original == LYH_snapshot


def test_timeout_and_failure_keep_old_plan(monkeypatch, LYH_catalogue_db):
    import ai.refine_agent as LYH_refine_agent

    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)

    LYH_fail_llm = LYH_StubLLM([RuntimeError("stub boom")])
    monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_fail_llm)
    LYH_fail_events = LYH_collect(LYH_refine_agent.refine_plan_stream(
        LYH_original, "减少折返",
    ))
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_fail_events)
    assert any(LYH_event.get("type") == "error" for LYH_event in LYH_fail_events)
    assert LYH_original == LYH_snapshot

    LYH_original_wait_for = asyncio.wait_for

    async def LYH_short_wait_for(LYH_awaitable, timeout, **LYH_kwargs):
        return await LYH_original_wait_for(LYH_awaitable, min(timeout, 0.05), **LYH_kwargs)

    monkeypatch.setattr(LYH_refine_agent.asyncio, "wait_for", LYH_short_wait_for)
    LYH_slow_llm = LYH_SlowLLM(0.3)
    monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_slow_llm)
    LYH_timeout_events = LYH_collect(LYH_refine_agent.refine_plan_stream(
        LYH_original, "减少折返",
    ))
    assert not any(LYH_event.get("type") == "trip_card" for LYH_event in LYH_timeout_events)
    LYH_errors = [LYH_event["message"] for LYH_event in LYH_timeout_events if LYH_event.get("type") == "error"]
    assert LYH_errors and "超时" in LYH_errors[-1]
    assert LYH_original == LYH_snapshot


def test_single_activity_preview_still_works(monkeypatch, LYH_catalogue_db):
    import ai.refine_agent as LYH_refine_agent

    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)

    def LYH_fail_get_llm(**LYH_kwargs):
        raise AssertionError("单活动快速预览不应调用 LLM")

    monkeypatch.setattr(LYH_refine_agent, "get_llm", LYH_fail_get_llm)
    LYH_events = LYH_collect(LYH_refine_agent.refine_plan_stream(
        LYH_original, "换掉「潮州工夫茶」，推荐一个同类型的其他地点",
        scope={"day": 2, "activity_name": "潮州工夫茶"},
    ))
    LYH_result = LYH_trip_card(LYH_events)
    assert LYH_result["LYH_complete"] is True
    assert LYH_result["LYH_preview_summary"]
    assert "潮州工夫茶" in LYH_result["LYH_preview_summary"]
    assert LYH_day(LYH_result, 1) == LYH_snapshot["days"][0]
    assert LYH_day(LYH_result, 3) == LYH_snapshot["days"][2]
    assert "潮州工夫茶" not in LYH_activity_names(LYH_day(LYH_result, 2))
    assert LYH_original == LYH_snapshot


def test_refine_api_sse_entry_keeps_fields(monkeypatch, LYH_catalogue_db):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.trip import router as LYH_trip_router
    from utils.dependencies import get_current_user
    import ai.refine_agent as LYH_refine_agent

    LYH_original = LYH_plan_b()
    LYH_snapshot = deepcopy(LYH_original)
    LYH_draft = {"days": [
        {"day": 2, "activities": [
            {"time": "09:00", "name": "广济桥", "type": "culture",
             "LYH_place_id": "merchant:culture:guangjiqiao"},
            {"time": "10:30", "name": "潮州蚝烙", "type": "food",
             "LYH_place_id": "merchant:food:haolao"},
            {"time": "18:30", "name": "潮州卤鹅", "type": "food",
             "LYH_place_id": "merchant:food:lue"},
        ]},
    ]}
    LYH_llm = LYH_StubLLM([LYH_draft])
    monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda **LYH_kwargs: LYH_llm)

    LYH_app = FastAPI()
    LYH_app.include_router(LYH_trip_router, prefix="/api/v1")

    async def LYH_current_user():
        return SimpleNamespace(id=1)

    LYH_app.dependency_overrides[get_current_user] = LYH_current_user
    LYH_client = TestClient(LYH_app)
    LYH_response = LYH_client.post("/api/v1/trip/plan/refine", json={
        "plan": LYH_original,
        "request": "把第 2 天的上午茶点换成潮州蚝烙",
        "scope": {"day": 2},
    })
    assert LYH_response.status_code == 200
    assert LYH_response.headers["content-type"].startswith("text/event-stream")
    LYH_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_response.text.splitlines()
                  if LYH_line.startswith("data: ")]
    assert LYH_events[-1]["type"] == "done"
    LYH_cards = [LYH_event["plan"] for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert LYH_cards and LYH_cards[-1]["LYH_complete"] is True
    assert LYH_cards[-1]["plan_id"] == "B"
    assert LYH_day(LYH_cards[-1], 1) == LYH_snapshot["days"][0]
    assert "潮州蚝烙" in LYH_activity_names(LYH_day(LYH_cards[-1], 2))
    assert LYH_original == LYH_snapshot


class LYH_FakeGraph:
    async def astream(self, LYH_state, stream_mode="updates"):
        yield {"orchestrator_merge": {"merged_plan": {
            "plan_id": LYH_state["plan_id"],
            "title": f"方案{LYH_state['plan_id']}",
            "days": [],
        }}}


def LYH_install_fake_graph(monkeypatch):
    LYH_module = types.ModuleType("ai.trip_graph")
    LYH_module.get_trip_graph = lambda: LYH_FakeGraph()
    monkeypatch.setitem(sys.modules, "ai.trip_graph", LYH_module)


def test_generation_redo_and_single_regenerate_regression(monkeypatch, LYH_catalogue_db):
    import ai.trip_agent as LYH_trip_agent

    LYH_install_fake_graph(monkeypatch)

    def LYH_complete_plan_ids(LYH_params, LYH_regenerate=False, LYH_plan_id="B"):
        if LYH_regenerate:
            LYH_stream = LYH_trip_agent.regenerate_single_plan_stream(LYH_params, LYH_plan_id, ["牌坊街"])
        else:
            LYH_stream = LYH_trip_agent.generate_trip_plans_stream(LYH_params)
        LYH_events = LYH_collect(LYH_stream)
        LYH_cards = {}
        for LYH_event in LYH_events:
            if LYH_event.get("type") == "trip_card":
                LYH_card = LYH_event.get("plan") or {}
                if LYH_card.get("LYH_complete"):
                    LYH_cards[LYH_card.get("plan_id")] = LYH_card
        return LYH_cards

    LYH_params = {
        "origin": "广州", "days": 2, "crowd_type": "couple", "interests": ["文化"],
        "budget": "mid", "user_waypoints": [], "user_id": 1,
        "LYH_brief": "只在潮州，一定去广济桥，第二天下午留空",
    }
    LYH_first = LYH_complete_plan_ids(LYH_params)
    assert set(LYH_first) == {"A", "B", "C"}
    assert all(len(LYH_plan["days"]) == 2 for LYH_plan in LYH_first.values())
    LYH_redo_params = {**LYH_params, "LYH_previous_ids": ["merchant:culture:paifangjie"]}
    LYH_redo = LYH_complete_plan_ids(LYH_redo_params)
    assert set(LYH_redo) == {"A", "B", "C"}
    LYH_single = LYH_complete_plan_ids(LYH_params, LYH_regenerate=True, LYH_plan_id="B")
    assert set(LYH_single) == {"B"}
    assert len(LYH_single["B"]["days"]) == 2
