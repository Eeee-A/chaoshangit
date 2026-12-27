"""RP-001 回归：首次生成/整组重做三套方案与单套换一换仍可用。"""
import asyncio
import json
import sys
import types

from tests.conftest import PLACES

import ai.trip_agent as trip_agent


def make_fake_graph():
    ids = list(PLACES)

    class FakeGraph:
        async def astream(self, state, stream_mode="updates"):
            plan_id = state["plan_id"]
            days = int(state["days"])
            day_list = []
            for day in range(1, days + 1):
                pid = ids[(day - 1) % len(ids)]
                place = PLACES[pid]
                day_list.append({
                    "day": day,
                    "title": f"第{day}天",
                    "area": "潮州",
                    "activities": [{
                        "time": "09:00",
                        "name": place["name"],
                        "type": place["kind"],
                        "LYH_place_id": pid,
                    }],
                })
            merged = {
                "plan_id": plan_id,
                "title": f"方案{plan_id}",
                "theme": state.get("theme", ""),
                "summary": "测试方案",
                "transport": {},
                "hotels": [],
                "days": day_list,
                "tips": [],
            }
            yield {"orchestrator_merge": {"merged_plan": merged}}

    return FakeGraph()


def install_fake_graph(monkeypatch):
    module = types.ModuleType("ai.trip_graph")
    module.get_trip_graph = lambda: make_fake_graph()
    monkeypatch.setitem(sys.modules, "ai.trip_graph", module)


def collect(events_iter):
    async def run():
        return [json.loads(event[6:]) for event in [item async for item in events_iter] if event.startswith("data: ")]

    return asyncio.run(run())


def base_params():
    return {
        "origin": "广州",
        "days": 3,
        "crowd_type": "2",
        "interests": ["文化"],
        "budget": "mid",
        "user_id": None,
    }


def test_generate_and_redo_still_produce_three_complete_plans(monkeypatch):
    install_fake_graph(monkeypatch)
    for extra in ({}, {"LYH_previous_ids": ["m:food:lue1"], "LYH_locks": {}}):
        events = collect(trip_agent.generate_trip_plans_stream({**base_params(), **extra}))
        cards = [event["plan"] for event in events if event.get("type") == "trip_card"]
        complete = {card["plan_id"]: card for card in cards if card.get("LYH_complete")}
        assert set(complete) == {"A", "B", "C"}
        for card in complete.values():
            assert len(card["days"]) == 3
            assert card["route_geo"]["waypoints"]


def test_regenerate_single_plan_still_returns_one_complete_plan(monkeypatch):
    install_fake_graph(monkeypatch)
    events = collect(trip_agent.regenerate_single_plan_stream(
        base_params(), plan_id="B", avoid_items=["广济桥"]
    ))
    cards = [event["plan"] for event in events if event.get("type") == "trip_card" and event["plan"].get("LYH_complete")]
    assert {card["plan_id"] for card in cards} == {"B"}
    assert len(cards[-1]["days"]) == 3
