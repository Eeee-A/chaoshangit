"""RP-003 后端并发生成回归：并发上限、完成顺序、预算、回退、去重与隔离。"""

import asyncio
import json
import re
import sqlite3
import sys
import time
import types
from copy import deepcopy
from types import SimpleNamespace

import pytest

import ai.LYH_parallel as LYH_parallel_module
import ai.LYH_planning as LYH_planning_module
import ai.llm as LYH_llm_module
import ai.trip_agent as LYH_trip_agent
from ai.LYH_planning import LYH_city, LYH_duration, LYH_minutes, LYH_prepare_planning, LYH_rank_places
from config import get_settings


LYH_CITY_CENTERS = {
    "汕头": (23.357, 116.676, "金平"),
    "潮州": (23.664, 116.645, "湘桥"),
    "揭阳": (23.548, 116.371, "榕城"),
}
LYH_FOOD_TEMPLATES = (
    ("卤鹅老店", "潮州菜", ["卤鹅", "美食"], 60),
    ("牛肉火锅", "火锅", ["牛肉火锅", "美食"], 90),
    ("粿条小店", "小吃", ["粿条", "美食"], 25),
    ("砂锅粥店", "粥品", ["砂锅粥", "美食"], 55),
    ("春卷小店", "小吃", ["春卷", "美食"], 18),
    ("蚝烙小馆", "潮州菜", ["蚝烙", "美食"], 35),
    ("工夫茶馆", "茶饮", ["工夫茶", "美食"], 40),
    ("卤味馆", "潮州菜", ["卤味", "美食"], 68),
)


def LYH_build_synthetic_records():
    LYH_records = {}

    def LYH_add(LYH_id, LYH_name, LYH_kind, LYH_lat, LYH_lng, LYH_district, LYH_category,
                LYH_tags, LYH_hours, LYH_price, LYH_duration_min=45, LYH_rating=4.5):
        LYH_records[LYH_id] = {
            "id": LYH_id, "name": LYH_name, "kind": LYH_kind, "lat": LYH_lat, "lng": LYH_lng,
            "district": LYH_district, "category": LYH_category, "tags": LYH_tags,
            "source": "合成测试目录", "rating": LYH_rating, "hours": LYH_hours,
            "duration": LYH_duration_min, "price": LYH_price, "estimate": LYH_price,
        }

    for LYH_city_name, (LYH_lat, LYH_lng, LYH_area) in LYH_CITY_CENTERS.items():
        for LYH_index in range(1, 6):
            LYH_kind = "culture" if LYH_index <= 3 else "scenery"
            LYH_add(
                f"m:{LYH_kind}:{LYH_city_name}:{LYH_index}",
                f"{LYH_city_name}测试{'文化点' if LYH_kind == 'culture' else '景点'}{LYH_index}",
                LYH_kind, LYH_lat + 0.0006 * LYH_index, LYH_lng + 0.0005 * LYH_index,
                f"{LYH_city_name}{LYH_area}", "古建" if LYH_kind == "culture" else "景点",
                ["古城", "非遗"] if LYH_kind == "culture" else ["自然风光"],
                "08:00-18:00", 20, 45, 4.2 + 0.1 * LYH_index,
            )
        for LYH_index, (LYH_name, LYH_category, LYH_tags, LYH_price) in enumerate(LYH_FOOD_TEMPLATES, 1):
            LYH_add(
                f"m:food:{LYH_city_name}:{LYH_index}",
                f"{LYH_city_name}{LYH_name}{LYH_index}",
                "food", LYH_lat + 0.0004 * LYH_index, LYH_lng - 0.0004 * LYH_index,
                f"{LYH_city_name}{LYH_area}", LYH_category, LYH_tags,
                "08:00-21:00", LYH_price, 50, 4.3 + 0.05 * LYH_index,
            )
        for LYH_index in (1, 2):
            LYH_add(
                f"m:hotel:{LYH_city_name}:{LYH_index}",
                f"{LYH_city_name}测试客栈{LYH_index}",
                "hotel", LYH_lat + 0.0008 * LYH_index, LYH_lng + 0.0008 * LYH_index,
                f"{LYH_city_name}{LYH_area}", "住宿", ["古城"],
                "全天营业", 200 if LYH_index == 1 else 320, 0, 4.4,
            )
    LYH_add(
        "m:culture:guangji", "广济桥", "culture", 23.6647, 116.6484,
        "潮州湘桥", "古桥", ["古桥", "非遗"], "09:00-17:30", 20, 45, 4.8,
    )
    return LYH_records


def LYH_write_catalogue(LYH_path, LYH_records, LYH_version="rp003-synthetic-v1"):
    with sqlite3.connect(LYH_path) as LYH_connection:
        LYH_connection.execute("CREATE TABLE places (id TEXT PRIMARY KEY, kind TEXT, record TEXT, version TEXT)")
        LYH_connection.executemany(
            "INSERT INTO places VALUES (?, ?, ?, ?)",
            [(LYH_id, LYH_record["kind"], json.dumps(LYH_record, ensure_ascii=False), LYH_version)
             for LYH_id, LYH_record in LYH_records.items()],
        )


@pytest.fixture
def LYH_synthetic_catalogue(tmp_path, monkeypatch):
    LYH_records = LYH_build_synthetic_records()
    LYH_path = tmp_path / "rp003.sqlite3"
    LYH_write_catalogue(LYH_path, LYH_records)
    monkeypatch.setenv("LYH_PLACES_DB", str(LYH_path))
    return {"records": LYH_records, "path": LYH_path, "version": "rp003-synthetic-v1"}


def LYH_set_settings(monkeypatch, **LYH_values):
    LYH_settings = get_settings()
    for LYH_key, LYH_value in LYH_values.items():
        monkeypatch.setattr(LYH_settings, LYH_key, LYH_value)
    return LYH_settings


def LYH_base_params(**LYH_extra):
    LYH_params = {
        "origin": "广州", "days": 2, "crowd_type": "couple", "interests": ["文化", "美食"],
        "budget": "mid", "user_id": None, "user_waypoints": [],
    }
    LYH_params.update(LYH_extra)
    return LYH_params


def LYH_valid_candidate(LYH_records, LYH_theme_id, LYH_days, LYH_prefix="模型候选"):
    LYH_city_cycle = {"A": ["汕头"], "B": ["潮州"], "C": ["汕头", "潮州", "揭阳"]}
    LYH_cities = LYH_city_cycle.get(LYH_theme_id, ["潮州"])
    LYH_days_payload = []
    for LYH_day_index in range(LYH_days):
        LYH_city_name = LYH_cities[LYH_day_index % len(LYH_cities)]
        LYH_pool = [LYH_record for LYH_record in LYH_records.values()
                    if LYH_city(LYH_record.get("district") or "") == LYH_city_name]
        LYH_non_food = [LYH_record for LYH_record in LYH_pool if LYH_record["kind"] in {"culture", "scenery"}]
        LYH_food = [LYH_record for LYH_record in LYH_pool
                    if LYH_record["kind"] == "food" and LYH_record.get("category") not in {"茶饮"}]
        LYH_activities = [
            {"LYH_place_id": LYH_non_food[LYH_day_index % len(LYH_non_food)]["id"],
             "period": "上午", "reason": f"{LYH_prefix}{LYH_theme_id}-{LYH_day_index + 1}-上午"},
            {"LYH_place_id": LYH_food[(LYH_day_index * 2) % len(LYH_food)]["id"],
             "period": "午餐", "reason": f"{LYH_prefix}{LYH_theme_id}-{LYH_day_index + 1}-午餐"},
            {"LYH_place_id": LYH_food[(LYH_day_index * 2 + 1) % len(LYH_food)]["id"],
             "period": "晚餐", "reason": f"{LYH_prefix}{LYH_theme_id}-{LYH_day_index + 1}-晚餐"},
        ]
        LYH_days_payload.append({"day": LYH_day_index + 1, "activities": LYH_activities})
    return {"days": LYH_days_payload}


class LYH_FakeLLM:
    def __init__(self, LYH_handler):
        self.LYH_handler = LYH_handler
        self.LYH_active = 0
        self.LYH_max_active = 0
        self.LYH_calls = []
        self.LYH_ends = {}
        self.LYH_cancelled = 0

    async def ainvoke(self, LYH_prompt):
        LYH_match = re.search(r"方案([ABC])", LYH_prompt)
        LYH_theme_id = LYH_match.group(1) if LYH_match else "?"
        LYH_started = asyncio.get_running_loop().time()
        self.LYH_active += 1
        self.LYH_max_active = max(self.LYH_max_active, self.LYH_active)
        self.LYH_calls.append((LYH_theme_id, LYH_started))
        try:
            LYH_result = self.LYH_handler(LYH_theme_id, LYH_prompt)
            if asyncio.iscoroutine(LYH_result):
                LYH_result = await LYH_result
            if isinstance(LYH_result, BaseException):
                raise LYH_result
            if isinstance(LYH_result, str):
                LYH_content = LYH_result
            else:
                LYH_content = json.dumps(LYH_result, ensure_ascii=False)
            return SimpleNamespace(content=LYH_content)
        except asyncio.CancelledError:
            self.LYH_cancelled += 1
            raise
        finally:
            self.LYH_ends[LYH_theme_id] = asyncio.get_running_loop().time()
            self.LYH_active -= 1


def LYH_install_fake_llm(monkeypatch, LYH_fake):
    monkeypatch.setattr(LYH_llm_module, "get_llm", lambda *LYH_args, **LYH_kwargs: LYH_fake)


def LYH_collect(LYH_stream):
    async def LYH_run():
        LYH_events = []
        async for LYH_raw in LYH_stream:
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events
    return asyncio.run(LYH_run())


def LYH_cards(LYH_events):
    return [LYH_event["plan"] for LYH_event in LYH_events
            if LYH_event.get("type") == "trip_card" and (LYH_event.get("plan") or {}).get("LYH_complete")]


async def LYH_collect_router_stream(LYH_user_id, LYH_started_at):
    """直接消费路由 SSE 流并记录每个事件相对开始的时间，含 done。"""
    from routers.trip import create_trip_plan_stream
    from schemas.trip import TripPlanStreamRequest

    LYH_response = await create_trip_plan_stream(
        TripPlanStreamRequest(
            origin="广州", days=2, crowd_type="couple",
            preferences=["文化"], budget="mid",
        ),
        SimpleNamespace(id=LYH_user_id),
    )
    LYH_timed_events = []
    async for LYH_chunk in LYH_response.body_iterator:
        if isinstance(LYH_chunk, bytes):
            LYH_chunk = LYH_chunk.decode("utf-8")
        for LYH_line in LYH_chunk.splitlines():
            if LYH_line.startswith("data: "):
                LYH_timed_events.append((
                    asyncio.get_running_loop().time() - LYH_started_at,
                    json.loads(LYH_line[6:]),
                ))
    return LYH_timed_events, asyncio.get_running_loop().time() - LYH_started_at


def LYH_set_fast_settings(monkeypatch, **LYH_overrides):
    LYH_values = {
        "LYH_PLAN_MODEL_CONCURRENCY": 2,
        "LYH_GLOBAL_MODEL_CONCURRENCY": 4,
        "LYH_PLAN_MODEL_BUDGET_SECONDS": 5.0,
        "LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS": 5.0,
        "ENABLE_ROUTE_ENRICHER": False,
    }
    LYH_values.update(LYH_overrides)
    LYH_set_settings(monkeypatch, **LYH_values)


def test_parallel_generation_caps_concurrency_and_emits_completion_order(monkeypatch, LYH_synthetic_catalogue):
    """并发上限为 2，空位立即启动第三个任务，卡片按完成顺序各发一次。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.30, "B": 0.05, "C": 0.05}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_fake = LYH_FakeLLM(LYH_handler)
    LYH_install_fake_llm(monkeypatch, LYH_fake)
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert [LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards] == ["B", "C", "A"]
    assert len({LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards}) == 3
    assert LYH_fake.LYH_max_active == 2
    assert len(LYH_fake.LYH_calls) == 3
    LYH_starts = dict(LYH_fake.LYH_calls)
    assert LYH_starts["C"] < LYH_fake.LYH_ends["A"]
    assert LYH_starts["C"] >= LYH_fake.LYH_ends["B"] - 0.02
    assert [LYH_plan["_index"] for LYH_plan in LYH_complete_cards] == [1, 2, 3]
    assert all(LYH_plan["LYH_complete"] is True and LYH_plan["_total"] == 3
               for LYH_plan in LYH_complete_cards)
    assert not any(LYH_event.get("type") == "plan_failed" for LYH_event in LYH_events)
    for LYH_plan in LYH_complete_cards:
        assert len(LYH_plan["days"]) == 2
        assert any(str(LYH_item.get("reason") or "").startswith(f"候选{LYH_plan['plan_id']}")
                   for LYH_day in LYH_plan["days"] for LYH_item in LYH_day["activities"])


def test_model_budget_deadline_falls_back_to_catalogue_and_releases_slots(
    monkeypatch, LYH_synthetic_catalogue
):
    """整组预算到点后立即回退目录基线，并释放等待中的模型配额。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(
        monkeypatch,
        LYH_PLAN_MODEL_BUDGET_SECONDS=0.15,
        LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS=0.15,
    )

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep(5)
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "迟到候选")

    LYH_fake = LYH_FakeLLM(LYH_handler)
    LYH_install_fake_llm(monkeypatch, LYH_fake)
    LYH_started = time.monotonic()
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_elapsed = time.monotonic() - LYH_started
    LYH_complete_cards = LYH_cards(LYH_events)

    assert LYH_elapsed < 1.5
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert len(LYH_complete_cards) == 3
    assert len(LYH_fake.LYH_calls) <= 2
    assert LYH_fake.LYH_cancelled == len(LYH_fake.LYH_calls)
    assert not any("迟到候选" in str(LYH_item.get("reason") or "")
                   for LYH_plan in LYH_complete_cards for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"])
    assert not any(LYH_event.get("type") == "plan_failed" for LYH_event in LYH_events)


def test_late_candidate_after_deadline_is_discarded(monkeypatch, LYH_synthetic_catalogue):
    """模型忽略取消并在截止时间后才返回时，结果必须失效并回退目录基线。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(
        monkeypatch,
        LYH_PLAN_MODEL_BUDGET_SECONDS=0.12,
        LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS=0.12,
    )

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        try:
            await asyncio.sleep(0.4)
        except asyncio.CancelledError:
            pass
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "迟到候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert not any("迟到候选" in str(LYH_item.get("reason") or "")
                   for LYH_plan in LYH_complete_cards for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"])


def test_invalid_candidate_falls_back_to_catalogue_baseline(monkeypatch, LYH_synthetic_catalogue):
    """候选缺项、未知 ID、无法解析时使用该主题经校验的目录基线。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)
    LYH_invalid = {
        "A": "not json",
        "B": {"days": [
            {"day": 1, "activities": [
                {"LYH_place_id": "unknown:place", "period": "上午", "reason": "坏B"},
            ]},
            {"day": 2, "activities": [
                {"LYH_place_id": "m:food:潮州:1", "period": "午餐", "reason": "坏B2"},
            ]},
        ]},
        "C": {"days": [
            {"day": 1, "activities": [
                {"LYH_place_id": "m:food:汕头:1", "period": "午餐"},
            ]},
            {"day": 2, "activities": [
                {"LYH_place_id": "m:food:潮州:1", "period": "午餐", "reason": "坏C2"},
            ]},
        ]},
    }
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt: LYH_invalid[LYH_theme_id]))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    for LYH_plan in LYH_complete_cards:
        assert len(LYH_plan["days"]) == 2
        assert all(LYH_day.get("activities") for LYH_day in LYH_plan["days"])
        assert not any(str(LYH_item.get("reason") or "").startswith("坏")
                       for LYH_day in LYH_plan["days"] for LYH_item in LYH_day["activities"])
        assert LYH_plan["LYH_catalogue_version"] == LYH_synthetic_catalogue["version"]
        assert LYH_plan["route_geo"]["waypoints"]
        assert set(LYH_item["LYH_place_id"] for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"]) <= set(LYH_records)


def test_candidate_validation_failure_falls_back_to_baseline(monkeypatch, LYH_synthetic_catalogue):
    """候选通过结构解析但排程校验失败时立即改用目录基线。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)
    LYH_real_schedule = LYH_planning_module.LYH_schedule_plan

    def LYH_guard_schedule(LYH_plan, LYH_params, *LYH_args, **LYH_kwargs):
        if any(LYH_day.get("activities") for LYH_day in LYH_plan.get("days") or []):
            raise ValueError("候选校验失败")
        return LYH_real_schedule(LYH_plan, LYH_params, *LYH_args, **LYH_kwargs)

    monkeypatch.setattr(LYH_planning_module, "LYH_schedule_plan", LYH_guard_schedule)
    LYH_install_fake_llm(
        monkeypatch,
        LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "应回退")),
    )
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert not any("应回退" in str(LYH_item.get("reason") or "")
                   for LYH_plan in LYH_complete_cards for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"])


def test_parallel_baseline_preserves_required_lock_free_dish_region_budget(
    monkeypatch, LYH_synthetic_catalogue
):
    """目录回退保留必去点、锁定、留白、菜品、区域、返回时限与预算校验。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)
    LYH_locks = {
        LYH_theme_id: [{"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "m:culture:guangji"}]
        for LYH_theme_id in ("A", "B", "C")
    }
    LYH_params = LYH_base_params(
        LYH_brief="只在潮州，一定去广济桥，第二天下午留空，想吃卤鹅，18:00前回到酒店",
        LYH_locks=LYH_locks,
        LYH_budget_amount=500,
        LYH_budget_unit="person",
        LYH_party_size=2,
        LYH_room_count=1,
    )
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_params))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    for LYH_plan in LYH_complete_cards:
        assert LYH_plan["LYH_complete"] is True
        assert LYH_plan["LYH_requirements"]["LYH_required"] == ["广济桥"]
        assert LYH_plan["LYH_requirements"]["LYH_free_periods"] == [{"day": 2, "period": "下午"}]
        assert LYH_plan["LYH_requirements"]["LYH_region"] == "潮州"
        assert LYH_plan["LYH_requirements"]["LYH_last_return"] == "18:00"
        assert LYH_plan["LYH_requirements"]["LYH_budget_amount"] == 500
        assert LYH_plan["LYH_requirements"]["LYH_party_size"] == 2
        assert LYH_plan["LYH_unmet_dishes"] == []
        assert LYH_plan["LYH_budget_check"]["limit"] == 500
        assert LYH_plan["LYH_budget_check"]["unit"] == "person"
        assert LYH_plan["LYH_catalogue_version"] == LYH_synthetic_catalogue["version"]
        assert {"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "m:culture:guangji"} in LYH_plan["LYH_locked_activities"]
        LYH_day_one = next(LYH_day for LYH_day in LYH_plan["days"] if LYH_day["day"] == 1)
        LYH_guangji = next(LYH_item for LYH_item in LYH_day_one["activities"]
                           if LYH_item.get("LYH_place_id") == "m:culture:guangji")
        assert LYH_guangji["time"] == "09:00"
        LYH_all_activities = [LYH_item for LYH_day in LYH_plan["days"] for LYH_item in LYH_day["activities"]]
        assert any(LYH_record["kind"] == "food"
                   and any("卤鹅" in LYH_tag for LYH_tag in LYH_record.get("tags", []))
                   for LYH_item in LYH_all_activities
                   if (LYH_record := LYH_records.get(LYH_item.get("LYH_place_id"))) is not None)
        for LYH_item in LYH_all_activities:
            LYH_place = LYH_records[LYH_item["LYH_place_id"]]
            assert LYH_city(LYH_place["district"]) == "潮州"
            LYH_start = LYH_minutes(LYH_item["time"])
            LYH_end = LYH_start + LYH_duration(LYH_place)
            assert LYH_end <= 18 * 60
        LYH_day_two = next(LYH_day for LYH_day in LYH_plan["days"] if LYH_day["day"] == 2)
        for LYH_item in LYH_day_two["activities"]:
            LYH_place = LYH_records[LYH_item["LYH_place_id"]]
            LYH_start = LYH_minutes(LYH_item["time"])
            LYH_end = LYH_start + LYH_duration(LYH_place)
            assert not (LYH_start < 18 * 60 and LYH_end > 12 * 60)
        assert LYH_plan["summary"].startswith(LYH_plan["title"])
        assert LYH_plan["LYH_timing_status"]
        assert LYH_plan["route_geo"]["waypoints"] == [
            {"name": LYH_item["name"], "lat": LYH_item["lat"], "lng": LYH_item["lng"],
             "LYH_place_id": LYH_item.get("LYH_place_id")}
            for LYH_day in LYH_plan["days"] for LYH_item in LYH_day["activities"]
            if LYH_item.get("name") and LYH_item.get("lat") is not None and LYH_item.get("lng") is not None
        ]


def test_ready_route_events_before_last_card_do_not_overwrite_main_plan(
    monkeypatch, LYH_synthetic_catalogue
):
    """含最后一套在内三套定稿后 route_* 仍可发送，且只带增量、不改写已定稿主行程。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=1.0)
    LYH_enrich_calls = []

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        LYH_plan_id = LYH_plan.get("plan_id")
        LYH_enrich_calls.append(LYH_plan_id)
        return {
            "enrichment": {
                "weather": [{"name": "晴"}],
                "foods": [{"name": f"周边小吃-{LYH_plan_id}"}],
                "heritages": [{"name": "周边非遗"}],
                "hotels": [{"name": "周边客栈"}],
            },
            "route_geo": {"waypoints": [{"name": "不应覆盖"}], "route_line": []},
        }

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        # A 最后返回；其立即返回的周边也应在 done/流结束前发出
        if LYH_theme_id == "A":
            await asyncio.sleep(0.35)
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))

    LYH_card_events = [LYH_event for LYH_event in LYH_events if LYH_event.get("type") == "trip_card"]
    assert len(LYH_card_events) == 3
    assert all(LYH_event["plan"].get("LYH_complete") for LYH_event in LYH_card_events)
    assert sorted(LYH_event["plan"]["plan_id"] for LYH_event in LYH_card_events) == ["A", "B", "C"]
    assert all("enrichment" not in LYH_event["plan"] for LYH_event in LYH_card_events)

    LYH_route_events = [LYH_event for LYH_event in LYH_events
                        if str(LYH_event.get("type", "")).startswith("route_")]
    assert LYH_route_events
    assert {LYH_event["type"] for LYH_event in LYH_route_events} == {
        "route_weather", "route_foods", "route_heritages", "route_hotels",
    }
    assert {LYH_event.get("plan_id") for LYH_event in LYH_route_events} == {"A", "B", "C"}
    assert set(LYH_enrich_calls) == {"A", "B", "C"}
    LYH_foods_events = [LYH_event for LYH_event in LYH_route_events
                        if LYH_event["type"] == "route_foods"]
    assert {LYH_event["plan_id"] for LYH_event in LYH_foods_events} == {"A", "B", "C"}
    LYH_card_positions = {LYH_event["plan"]["plan_id"]: LYH_index
                          for LYH_index, LYH_event in enumerate(LYH_events)
                          if LYH_event.get("type") == "trip_card"}
    for LYH_event in LYH_route_events:
        assert LYH_events.index(LYH_event) > LYH_card_positions[LYH_event["plan_id"]]
    for LYH_event in LYH_route_events:
        assert "days" not in LYH_event and "summary" not in LYH_event and "title" not in LYH_event


def test_full_batch_all_themes_including_last_emit_compatible_route_foods(
    monkeypatch, LYH_synthetic_catalogue
):
    """整组 A/B/C（含最后完成主题）均触发 route_foods，SSE 字段与原契约一致。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=1.0)

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        LYH_plan_id = LYH_plan.get("plan_id")
        return {
            "enrichment": {
                "weather": [{"name": f"weather-{LYH_plan_id}"}],
                "foods": [{"name": f"foods-{LYH_plan_id}"}],
                "heritages": [{"name": f"heritages-{LYH_plan_id}"}],
                "hotels": [{"name": f"hotels-{LYH_plan_id}"}],
            },
        }

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.02, "B": 0.04, "C": 0.2}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))

    async def LYH_run():
        return await LYH_collect_router_stream(9934, asyncio.get_running_loop().time())

    LYH_timed_events, LYH_elapsed = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_timed_events]

    assert LYH_elapsed < 1.0
    assert LYH_events[-1]["type"] == "done"
    assert sum(1 for LYH_event in LYH_events if LYH_event["type"] == "done") == 1
    LYH_card_events = [LYH_event for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert sorted(LYH_event["plan"]["plan_id"] for LYH_event in LYH_card_events) == ["A", "B", "C"]
    LYH_card_positions = {LYH_event["plan"]["plan_id"]: LYH_index
                          for LYH_index, LYH_event in enumerate(LYH_events)
                          if LYH_event["type"] == "trip_card"}
    LYH_done_index = len(LYH_events) - 1
    LYH_field_by_type = {
        "route_weather": "weather",
        "route_foods": "foods",
        "route_heritages": "heritages",
        "route_hotels": "hotels",
    }
    LYH_route_events = [LYH_event for LYH_event in LYH_events
                        if str(LYH_event.get("type", "")).startswith("route_")]
    assert {LYH_event["type"] for LYH_event in LYH_route_events} == set(LYH_field_by_type)
    for LYH_event in LYH_route_events:
        LYH_field = LYH_field_by_type[LYH_event["type"]]
        assert set(LYH_event) == {"type", "plan_id", LYH_field}
        assert LYH_event[LYH_field] == [{"name": f"{LYH_field}-{LYH_event['plan_id']}"}]
        assert LYH_events.index(LYH_event) > LYH_card_positions[LYH_event["plan_id"]]
        assert LYH_events.index(LYH_event) < LYH_done_index
    LYH_foods_events = [LYH_event for LYH_event in LYH_route_events
                        if LYH_event["type"] == "route_foods"]
    assert sorted(LYH_event["plan_id"] for LYH_event in LYH_foods_events) == ["A", "B", "C"]


def test_immediate_route_enrichment_after_event_loop_yields_reaches_last_theme(
    monkeypatch, LYH_synthetic_catalogue
):
    """周边替身经事件循环让出后立即返回，最后完成的主题仍能在 done 前发出 route_foods。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=1.0)

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return {"enrichment": {"foods": [{"name": f"yield-foods-{LYH_plan.get('plan_id')}"}]}}

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)
    LYH_install_fake_llm(
        monkeypatch,
        LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")),
    )

    async def LYH_run():
        return await LYH_collect_router_stream(9937, asyncio.get_running_loop().time())

    LYH_timed_events, LYH_unused = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_timed_events]
    assert LYH_events[-1]["type"] == "done"
    LYH_foods_events = [LYH_event for LYH_event in LYH_events if LYH_event.get("type") == "route_foods"]
    assert sorted(LYH_event["plan_id"] for LYH_event in LYH_foods_events) == ["A", "B", "C"]
    LYH_card_positions = {LYH_event["plan"]["plan_id"]: LYH_index
                          for LYH_index, LYH_event in enumerate(LYH_events)
                          if LYH_event.get("type") == "trip_card"}
    LYH_done_index = len(LYH_events) - 1
    for LYH_event in LYH_foods_events:
        assert LYH_card_positions[LYH_event["plan_id"]] < LYH_events.index(LYH_event) < LYH_done_index


def test_single_regenerate_b_emits_compatible_route_foods(
    monkeypatch, LYH_synthetic_catalogue
):
    """单套换一换（仅主题 B）也启动周边并发出兼容 SSE 字段的 route_foods。"""
    from routers.trip import regenerate_trip_plan
    from schemas.trip import TripPlanRegenerateRequest

    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=1.0)
    LYH_enrich_calls = []

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        LYH_plan_id = LYH_plan.get("plan_id")
        LYH_enrich_calls.append(LYH_plan_id)
        return {
            "enrichment": {
                "weather": [{"name": "晴"}],
                "foods": [{"name": f"单套小吃-{LYH_plan_id}"}],
                "heritages": [{"name": "单套非遗"}],
                "hotels": [{"name": "单套客栈"}],
            },
        }

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)
    LYH_install_fake_llm(
        monkeypatch,
        LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")),
    )

    async def LYH_run():
        LYH_response = await regenerate_trip_plan(
            TripPlanRegenerateRequest(
                origin="广州", days=2, crowd_type="couple",
                preferences=["文化"], budget="mid", plan_id="B",
            ),
            SimpleNamespace(id=9935),
        )
        LYH_events = []
        async for LYH_chunk in LYH_response.body_iterator:
            if isinstance(LYH_chunk, bytes):
                LYH_chunk = LYH_chunk.decode("utf-8")
            for LYH_line in LYH_chunk.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events

    LYH_events = asyncio.run(LYH_run())
    assert LYH_enrich_calls == ["B"]
    assert LYH_events[-1]["type"] == "done"
    assert sum(1 for LYH_event in LYH_events if LYH_event["type"] == "done") == 1
    LYH_card_events = [LYH_event for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert [LYH_event["plan"]["plan_id"] for LYH_event in LYH_card_events] == ["B"]
    assert LYH_card_events[0]["plan"].get("LYH_complete") is True
    LYH_card_index = LYH_events.index(LYH_card_events[0])
    LYH_done_index = len(LYH_events) - 1
    LYH_foods_events = [LYH_event for LYH_event in LYH_events if LYH_event["type"] == "route_foods"]
    assert len(LYH_foods_events) == 1
    assert set(LYH_foods_events[0]) == {"type", "plan_id", "foods"}
    assert LYH_foods_events[0]["plan_id"] == "B"
    assert LYH_foods_events[0]["foods"] == [{"name": "单套小吃-B"}]
    assert LYH_card_index < LYH_events.index(LYH_foods_events[0]) < LYH_done_index
    LYH_route_types = {LYH_event["type"] for LYH_event in LYH_events
                       if str(LYH_event.get("type", "")).startswith("route_")}
    assert LYH_route_types == {
        "route_weather", "route_foods", "route_heritages", "route_hotels",
    }


def test_single_regenerate_slow_enrichment_does_not_block_done(
    monkeypatch, LYH_synthetic_catalogue
):
    """单套换一换的慢周边同样不拖 done，且 done 后无事件。"""
    from routers.trip import regenerate_trip_plan
    from schemas.trip import TripPlanRegenerateRequest

    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=2.5)
    LYH_enrich_calls = []

    async def LYH_slow_enrich(LYH_plan, LYH_hints):
        LYH_enrich_calls.append(LYH_plan.get("plan_id"))
        await asyncio.sleep(2.5)
        return {"enrichment": {"foods": [{"name": "迟到单套小吃"}]}}

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_slow_enrich)
    LYH_install_fake_llm(
        monkeypatch,
        LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")),
    )

    async def LYH_run():
        LYH_started = asyncio.get_running_loop().time()
        LYH_response = await regenerate_trip_plan(
            TripPlanRegenerateRequest(
                origin="广州", days=2, crowd_type="couple",
                preferences=["文化"], budget="mid", plan_id="B",
            ),
            SimpleNamespace(id=9936),
        )
        LYH_events = []
        async for LYH_chunk in LYH_response.body_iterator:
            if isinstance(LYH_chunk, bytes):
                LYH_chunk = LYH_chunk.decode("utf-8")
            for LYH_line in LYH_chunk.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events, asyncio.get_running_loop().time() - LYH_started

    LYH_events, LYH_elapsed = asyncio.run(LYH_run())
    assert LYH_elapsed < 1.0
    assert LYH_enrich_calls == ["B"]
    assert LYH_events[-1]["type"] == "done"
    assert sum(1 for LYH_event in LYH_events if LYH_event["type"] == "done") == 1
    assert not any(str(LYH_event.get("type", "")).startswith("route_") for LYH_event in LYH_events)
    assert [LYH_event["plan"]["plan_id"] for LYH_event in LYH_events
            if LYH_event["type"] == "trip_card"] == ["B"]


def test_refine_location_change_emits_route_foods(monkeypatch, plan):
    """微调路径地点变化时仍启动周边并发出 route_foods。"""
    from tests.conftest import FakeLLM, PLACES, draft_from
    import ai.refine_agent as LYH_refine_agent
    import ai.route_enricher as LYH_route_enricher

    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=1.0)
    LYH_replacements = {
        (1, 1): "m:food:lue2",
        (1, 3): "m:food:dessert",
        (2, 1): "m:food:springroll",
        (3, 1): "m:food:goose",
        (3, 2): "m:culture:hanwen",
    }

    def LYH_mutate_draft(LYH_draft):
        for LYH_day in LYH_draft["days"]:
            for LYH_index, LYH_activity in enumerate(LYH_day["activities"]):
                LYH_place_id = LYH_replacements.get((LYH_day["day"], LYH_index))
                if LYH_place_id:
                    LYH_place = PLACES[LYH_place_id]
                    LYH_activity.update({
                        "name": LYH_place["name"],
                        "type": LYH_place["kind"],
                        "LYH_place_id": LYH_place["id"],
                    })

    LYH_draft = draft_from(plan, LYH_mutate_draft)
    monkeypatch.setattr(LYH_refine_agent, "get_llm", lambda *LYH_args, **LYH_kwargs: FakeLLM(LYH_draft))
    LYH_enrich_calls = []

    async def LYH_fake_enrich(LYH_refined_plan, LYH_hints):
        LYH_enrich_calls.append(LYH_refined_plan.get("plan_id"))
        return {
            "enrichment": {
                "weather": [{"name": "晴"}],
                "foods": [{"name": "微调周边小吃"}],
                "heritages": [{"name": "微调周边非遗"}],
                "hotels": [{"name": "微调周边客栈"}],
            },
            "route_geo": {"waypoints": [], "route_line": []},
        }

    monkeypatch.setattr(LYH_route_enricher, "enrich_plan", LYH_fake_enrich)
    LYH_events = LYH_collect(LYH_refine_agent.refine_plan_stream(plan, "整体行程改得更轻松一些"))
    assert LYH_enrich_calls == ["B"]
    LYH_foods_events = [LYH_event for LYH_event in LYH_events if LYH_event.get("type") == "route_foods"]
    assert len(LYH_foods_events) == 1
    assert set(LYH_foods_events[0]) == {"type", "plan_id", "foods"}
    assert LYH_foods_events[0]["plan_id"] == "B"
    assert LYH_foods_events[0]["foods"] == [{"name": "微调周边小吃"}]


def test_slow_route_incremental_does_not_block_stream_end_after_last_card(
    monkeypatch, LYH_synthetic_catalogue
):
    """受控慢周边：三卡约 2.39s 定稿时核心流立即结束，不再被未完成周边拖到约 3.58s。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=10.0)
    LYH_enrich_calls = []

    async def LYH_slow_enrich(LYH_plan, LYH_hints):
        LYH_enrich_calls.append(LYH_plan.get("plan_id"))
        await asyncio.sleep(1.2)
        return {
            "enrichment": {"weather": [{"name": "迟到天气"}]},
            "route_geo": {"waypoints": [{"name": "不应覆盖"}], "route_line": []},
        }

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_slow_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.05, "B": 0.05, "C": 2.04}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))

    async def LYH_run():
        LYH_loop = asyncio.get_running_loop()
        LYH_started = LYH_loop.time()
        LYH_recorded = []
        async for LYH_raw in LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()):
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_recorded.append((LYH_loop.time() - LYH_started, json.loads(LYH_line[6:])))
        return LYH_recorded

    LYH_recorded = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_recorded]
    LYH_complete_times = [LYH_t for LYH_t, LYH_event in LYH_recorded
                          if LYH_event.get("type") == "trip_card"
                          and (LYH_event.get("plan") or {}).get("LYH_complete")]
    LYH_cards_list = LYH_cards(LYH_events)
    LYH_stream_end = LYH_recorded[-1][0]

    assert len(LYH_cards_list) == 3
    assert len(LYH_complete_times) == 3
    LYH_last_card_at = max(LYH_complete_times)
    # 最后一卡定稿后核心流立即结束（旧实现会等待 1.2s 慢周边，多出约 1.2s）
    assert LYH_stream_end - LYH_last_card_at < 0.25
    assert LYH_stream_end < 3.0
    assert len({LYH_plan["plan_id"] for LYH_plan in LYH_cards_list}) == 3
    assert all(LYH_plan["LYH_complete"] is True and LYH_plan["_total"] == 3
               for LYH_plan in LYH_cards_list)
    # 最后一卡之后不再出现迟到主卡或迟到 route_* 改写
    LYH_last_card_index = max(LYH_index for LYH_index, LYH_event in enumerate(LYH_events)
                              if LYH_event.get("type") == "trip_card")
    assert all(LYH_event.get("type") != "trip_card" or LYH_event["plan"].get("LYH_complete")
               for LYH_event in LYH_events)
    assert all(not str(LYH_event.get("type", "")).startswith("route_")
               for LYH_event in LYH_events[LYH_last_card_index + 1:])
    assert set(LYH_enrich_calls) == {"A", "B", "C"}
    for LYH_plan in LYH_cards_list:
        assert "enrichment" not in LYH_plan
        assert len(LYH_plan["days"]) == 2


def test_api_stream_done_not_delayed_by_slow_route_enrichment(
    monkeypatch, LYH_synthetic_catalogue
):
    """SSE 接口在慢周边场景下三卡落定即结束并正常以 done 收尾。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.trip import router as LYH_trip_router
    from utils.dependencies import get_current_user

    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=True, LYH_ENRICHMENT_TIMEOUT_SECONDS=10.0)

    async def LYH_slow_enrich(LYH_plan, LYH_hints):
        await asyncio.sleep(1.5)
        return {"enrichment": {"weather": [{"name": "迟到天气"}]},
                "route_geo": {"waypoints": [{"name": "不应覆盖"}], "route_line": []}}

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_slow_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.05, "B": 0.05, "C": 0.25}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))
    LYH_app = FastAPI()
    LYH_app.include_router(LYH_trip_router, prefix="/api/v1")
    LYH_app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=9903)
    LYH_client = TestClient(LYH_app)

    LYH_started = time.monotonic()
    LYH_response = LYH_client.post("/api/v1/trip/plan/stream", json={
        "origin": "广州", "days": 2, "crowd_type": "couple",
        "preferences": ["文化"], "budget": "mid",
    })
    LYH_elapsed = time.monotonic() - LYH_started
    assert LYH_response.status_code == 200
    assert LYH_elapsed < 1.0
    LYH_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_response.text.splitlines()
                  if LYH_line.startswith("data: ")]
    assert LYH_events[-1]["type"] == "done"
    assert len([LYH_event for LYH_event in LYH_events if LYH_event["type"] == "trip_card"
                and LYH_event["plan"].get("LYH_complete")]) == 3


def test_slow_route_enrichment_does_not_delay_done_and_ready_increment_precedes_done(
    monkeypatch, LYH_synthetic_catalogue
):
    """三套定稿后不等待慢周边：B 及时增量在 done 前发出，C 慢周边被取消，末卡 A 不启动周边。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(
        monkeypatch,
        ENABLE_ROUTE_ENRICHER=True,
        LYH_ENRICHMENT_TIMEOUT_SECONDS=2.5,
        LYH_PLAN_MODEL_BUDGET_SECONDS=5.0,
        LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS=5.0,
    )
    LYH_timing = {}
    LYH_enrich_started = []
    LYH_slow_cancelled = []

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        LYH_plan_id = LYH_plan.get("plan_id")
        LYH_enrich_started.append(LYH_plan_id)
        if LYH_plan_id == "B":
            await asyncio.sleep(0.02)
            return {
                "enrichment": {
                    "weather": [{"name": "晴"}],
                    "foods": [{"name": "周边小吃"}],
                    "heritages": [{"name": "周边非遗"}],
                    "hotels": [{"name": "周边客栈"}],
                },
            }
        LYH_plan["title"] = f"周边覆盖-{LYH_plan_id}"
        for LYH_day in LYH_plan.get("days") or []:
            for LYH_item in LYH_day.get("activities") or []:
                LYH_item["name"] = f"周边覆盖-{LYH_plan_id}"
        try:
            await asyncio.sleep(2.5)
        except asyncio.CancelledError:
            LYH_slow_cancelled.append((LYH_plan_id, asyncio.get_running_loop().time()))
            raise
        return {"enrichment": {"weather": [{"name": f"迟到-{LYH_plan_id}"}]}}

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.35, "B": 0.02, "C": 0.05}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))

    async def LYH_run():
        LYH_loop = asyncio.get_running_loop()
        LYH_timing["started"] = LYH_loop.time()
        return await LYH_collect_router_stream(9931, LYH_timing["started"])

    LYH_timed_events, LYH_elapsed = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_timed_events]

    assert LYH_elapsed < 1.5
    assert LYH_events[-1]["type"] == "done"
    assert sum(1 for LYH_event in LYH_events if LYH_event["type"] == "done") == 1
    LYH_done_index = len(LYH_events) - 1
    LYH_done_time = LYH_timed_events[LYH_done_index][0]

    LYH_card_events = [LYH_event for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert len(LYH_card_events) == 3
    assert [LYH_event["plan"]["plan_id"] for LYH_event in LYH_card_events] == ["B", "C", "A"]
    assert all(LYH_event["plan"].get("LYH_complete") for LYH_event in LYH_card_events)

    LYH_b_card_index = next(
        LYH_index for LYH_index, LYH_event in enumerate(LYH_events)
        if LYH_event["type"] == "trip_card" and LYH_event["plan"]["plan_id"] == "B"
    )
    LYH_route_timed = [
        (LYH_time, LYH_event) for LYH_time, LYH_event in LYH_timed_events
        if str(LYH_event.get("type", "")).startswith("route_")
    ]
    LYH_route_events = [LYH_event for LYH_unused, LYH_event in LYH_route_timed]
    assert {LYH_event["type"] for LYH_event in LYH_route_events} == {
        "route_weather", "route_foods", "route_heritages", "route_hotels",
    }
    assert all(LYH_event.get("plan_id") == "B" for LYH_event in LYH_route_events)
    assert all(LYH_time < LYH_done_time for LYH_time, LYH_unused in LYH_route_timed)
    LYH_route_indexes = [
        LYH_index for LYH_index, LYH_event in enumerate(LYH_events)
        if str(LYH_event.get("type", "")).startswith("route_")
    ]
    assert min(LYH_route_indexes) > LYH_b_card_index
    assert max(LYH_route_indexes) < LYH_done_index

    assert LYH_enrich_started == ["B", "C", "A"]
    assert {LYH_plan_id for LYH_plan_id, LYH_unused in LYH_slow_cancelled} == {"A", "C"}
    assert all(
        LYH_cancelled_at - LYH_timing["started"] < 1.5
        for LYH_unused, LYH_cancelled_at in LYH_slow_cancelled
    )
    LYH_event_text = json.dumps(LYH_events, ensure_ascii=False)
    assert "周边覆盖" not in LYH_event_text
    assert "迟到-" not in LYH_event_text
    for LYH_event in LYH_card_events:
        assert LYH_event["plan"]["days"]
        assert any(
            str(LYH_item.get("reason") or "").startswith("候选")
            for LYH_day in LYH_event["plan"]["days"]
            for LYH_item in LYH_day.get("activities") or []
        )


def test_unfinished_and_cancelled_late_route_updates_cannot_overwrite_final_cards(
    monkeypatch, LYH_synthetic_catalogue
):
    """周边未完成被取消或取消后仍返回迟到结果时，不发事件、不覆盖已定稿卡片。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(
        monkeypatch,
        ENABLE_ROUTE_ENRICHER=True,
        LYH_ENRICHMENT_TIMEOUT_SECONDS=2.5,
        LYH_PLAN_MODEL_BUDGET_SECONDS=5.0,
        LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS=5.0,
    )
    LYH_active_enrichments = 0
    LYH_enrich_started = []
    LYH_cancelled_enrichments = []

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        nonlocal LYH_active_enrichments
        LYH_active_enrichments += 1
        LYH_plan_id = LYH_plan.get("plan_id")
        LYH_enrich_started.append(LYH_plan_id)
        try:
            if LYH_plan_id == "B":
                await asyncio.sleep(0.02)
                return {"enrichment": {"weather": [{"name": "晴"}]}}
            await asyncio.sleep(2.5)
            return {"enrichment": {"weather": [{"name": f"迟到-{LYH_plan_id}"}]}}
        except asyncio.CancelledError:
            LYH_cancelled_enrichments.append(LYH_plan_id)
            LYH_plan["title"] = f"取消后覆盖-{LYH_plan_id}"
            for LYH_day in LYH_plan.get("days") or []:
                for LYH_item in LYH_day.get("activities") or []:
                    LYH_item["name"] = f"取消后覆盖-{LYH_plan_id}"
            return {"enrichment": {"weather": [{"name": f"取消后迟到-{LYH_plan_id}"}]}}
        finally:
            LYH_active_enrichments -= 1

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep({"A": 0.05, "B": 0.0, "C": 0.4}[LYH_theme_id])
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))

    async def LYH_run():
        LYH_started = asyncio.get_running_loop().time()
        LYH_timed_events, LYH_elapsed = await LYH_collect_router_stream(9932, LYH_started)
        await asyncio.sleep(0.05)
        return LYH_timed_events, LYH_elapsed

    LYH_timed_events, LYH_elapsed = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_timed_events]

    assert LYH_elapsed < 1.0
    assert LYH_active_enrichments == 0
    assert set(LYH_enrich_started) == {"A", "B", "C"}
    assert set(LYH_cancelled_enrichments) == {"A", "C"}
    assert LYH_events[-1]["type"] == "done"
    LYH_card_events = [LYH_event for LYH_event in LYH_events if LYH_event["type"] == "trip_card"]
    assert len(LYH_card_events) == 3
    assert {LYH_event["plan"]["plan_id"] for LYH_event in LYH_card_events} == {"A", "B", "C"}
    assert all(
        not str(LYH_event["plan"].get("title") or "").startswith("取消后覆盖")
        for LYH_event in LYH_card_events
    )
    LYH_route_events = [LYH_event for LYH_event in LYH_events
                        if str(LYH_event.get("type", "")).startswith("route_")]
    assert [LYH_event.get("plan_id") for LYH_event in LYH_route_events] == ["B"]
    LYH_event_text = json.dumps(LYH_events, ensure_ascii=False)
    assert "取消后覆盖" not in LYH_event_text
    assert "取消后迟到" not in LYH_event_text
    assert "迟到-" not in LYH_event_text


def test_stream_without_route_enrichment_still_ends_with_single_done(
    monkeypatch, LYH_synthetic_catalogue
):
    """关闭周边富化时三张卡片正常结束，仅一个 done 且无 route_* 事件。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, ENABLE_ROUTE_ENRICHER=False)
    LYH_enrich_calls = []

    async def LYH_fake_enrich(LYH_plan, LYH_hints):
        LYH_enrich_calls.append(LYH_plan.get("plan_id"))
        return {"enrichment": {"weather": [{"name": "不应调用"}]}}

    monkeypatch.setattr(LYH_parallel_module, "LYH_enrich_plan_call", LYH_fake_enrich)
    LYH_install_fake_llm(
        monkeypatch,
        LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "候选")),
    )

    async def LYH_run():
        return await LYH_collect_router_stream(9933, asyncio.get_running_loop().time())

    LYH_timed_events, LYH_elapsed = asyncio.run(LYH_run())
    LYH_events = [LYH_event for LYH_unused, LYH_event in LYH_timed_events]

    assert LYH_elapsed < 1.0
    assert LYH_enrich_calls == []
    assert LYH_events[-1]["type"] == "done"
    assert sum(1 for LYH_event in LYH_events if LYH_event["type"] == "done") == 1
    assert not any(str(LYH_event.get("type", "")).startswith("route_") for LYH_event in LYH_events)
    assert {LYH_event["plan"]["plan_id"] for LYH_event in LYH_events
            if LYH_event["type"] == "trip_card"} == {"A", "B", "C"}


def test_model_1113_switch_records_rejected_model_for_later_themes(
    monkeypatch, LYH_synthetic_catalogue
):
    """首选 1113 直接切换备用，协调器共享被拒模型，后续主题不再重复启动失败模型。"""
    from openai import RateLimitError
    import httpx
    import ai.model_selector as LYH_model_selector

    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, LYH_PLAN_MODEL_CONCURRENCY=1)
    LYH_called_models = []

    def LYH_make_factory(LYH_provider):
        def LYH_factory(LYH_model, **LYH_options):
            async def LYH_invoke(LYH_prompt):
                LYH_called_models.append((LYH_provider, LYH_model))
                LYH_match = re.search(r"方案([ABC])", LYH_prompt)
                LYH_theme_id = LYH_match.group(1) if LYH_match else "A"
                if LYH_provider == "qwen":
                    LYH_request = httpx.Request("POST", "https://model.example.invalid")
                    raise RateLimitError(
                        "quota", response=httpx.Response(429, request=LYH_request),
                        body={"error": {"code": "1113"}},
                    )
                await asyncio.sleep(0)
                return SimpleNamespace(content=json.dumps(
                    LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "备用候选"), ensure_ascii=False
                ))
            return SimpleNamespace(ainvoke=LYH_invoke)
        return LYH_factory

    monkeypatch.setattr(LYH_model_selector.settings, "MODEL_CHAIN_HIGH",
                        "qwen:qwen-plus,deepseek:deepseek-flash")
    monkeypatch.setattr(LYH_model_selector.settings, "QWEN_API_KEY", "local-fixture")
    monkeypatch.setattr(LYH_model_selector.settings, "DEEPSEEK_API_KEY", "local-fixture")
    monkeypatch.setattr(LYH_model_selector, "_PROVIDER_FACTORIES", {
        "qwen": LYH_make_factory("qwen"),
        "deepseek": LYH_make_factory("deepseek"),
    })
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert len(LYH_complete_cards) == 3
    assert ("qwen", "qwen-plus") in LYH_called_models
    assert LYH_called_models.count(("qwen", "qwen-plus")) == 1
    assert LYH_called_models.count(("deepseek", "deepseek-flash")) == 3


def test_all_models_unavailable_still_returns_three_catalogue_cards(
    monkeypatch, LYH_synthetic_catalogue
):
    """全部模型不可用时三套均返回目录基线，不产生 plan_failed。"""
    from ai.model_selector import LYH_RouteModelsUnavailable

    LYH_set_fast_settings(monkeypatch)

    def LYH_handler(LYH_theme_id, LYH_prompt):
        raise LYH_RouteModelsUnavailable("模型均不可用")

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert len(LYH_complete_cards) == 3
    assert not any(LYH_event.get("type") == "plan_failed" for LYH_event in LYH_events)
    assert all(LYH_plan["route_geo"]["waypoints"] for LYH_plan in LYH_complete_cards)


def test_infeasible_conflict_emits_plan_failed_with_matching_theme_id(
    monkeypatch, LYH_synthetic_catalogue
):
    """客观无解时给出具体原因，plan_failed.theme_id 等于该套 plan_id。"""
    LYH_set_fast_settings(monkeypatch)
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(
        LYH_base_params(LYH_brief="一定去不存在的地方")
    ))
    LYH_failed = [LYH_event for LYH_event in LYH_events if LYH_event.get("type") == "plan_failed"]

    assert {LYH_event["theme_id"] for LYH_event in LYH_failed} == {"A", "B", "C"}
    assert all(LYH_event["theme_id"] == LYH_event.get("theme_id") for LYH_event in LYH_failed)
    assert all("不存在的地方" in LYH_event["error"] and "必去点" in LYH_event["error"]
               for LYH_event in LYH_failed)
    assert not LYH_cards(LYH_events)
    assert any(LYH_event.get("type") == "error" for LYH_event in LYH_events)


def test_closing_stream_cancels_late_tasks_and_releases_model_slot(
    monkeypatch, LYH_synthetic_catalogue
):
    """流被中断关闭时取消后台模型任务、释放配额，旧结果不进入新请求。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch, LYH_PLAN_MODEL_CONCURRENCY=1,
                          LYH_PLAN_MODEL_BUDGET_SECONDS=5.0,
                          LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS=5.0)

    async def LYH_slow_handler(LYH_theme_id, LYH_prompt):
        await asyncio.sleep(5)
        return LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "旧请求")

    LYH_slow = LYH_FakeLLM(LYH_slow_handler)
    LYH_install_fake_llm(monkeypatch, LYH_slow)

    async def LYH_run():
        LYH_stream = LYH_trip_agent.generate_trip_plans_stream(LYH_base_params())
        await anext(LYH_stream)
        await anext(LYH_stream)
        LYH_pending = asyncio.create_task(anext(LYH_stream))
        await asyncio.sleep(0.05)
        assert len(LYH_slow.LYH_calls) == 1
        LYH_pending.cancel()
        try:
            await LYH_pending
        except asyncio.CancelledError:
            pass
        await LYH_stream.aclose()
        await asyncio.sleep(0.05)
        assert LYH_slow.LYH_cancelled >= 1
        LYH_fast = LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                               LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "新请求"))
        LYH_install_fake_llm(monkeypatch, LYH_fast)
        LYH_events = []
        async for LYH_raw in LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()):
            for LYH_line in LYH_raw.splitlines():
                if LYH_line.startswith("data: "):
                    LYH_events.append(json.loads(LYH_line[6:]))
        return LYH_events

    LYH_started = time.monotonic()
    LYH_events = asyncio.run(LYH_run())
    assert time.monotonic() - LYH_started < 2.0
    LYH_complete_cards = LYH_cards(LYH_events)
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert not any(str(LYH_item.get("reason") or "").startswith("旧请求")
                   for LYH_plan in LYH_complete_cards for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"])


def test_single_regenerate_uses_parallel_catalogue_path_without_full_group(
    monkeypatch, LYH_synthetic_catalogue
):
    """单套换一换只重算所点主题并保留避开地点。"""
    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)
    LYH_fake = LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt:
                           LYH_valid_candidate(LYH_records, LYH_theme_id, 2, "换一换"))
    LYH_install_fake_llm(monkeypatch, LYH_fake)
    LYH_events = LYH_collect(LYH_trip_agent.regenerate_single_plan_stream(
        LYH_base_params(), "B", ["广济桥"]
    ))
    LYH_complete_cards = LYH_cards(LYH_events)

    assert [LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards] == ["B"]
    assert len(LYH_complete_cards[0]["days"]) == 2
    assert [LYH_call[0] for LYH_call in LYH_fake.LYH_calls] == ["B"]


def test_prepare_planning_once_snapshot_isolated_and_catalogue_cached(
    monkeypatch, LYH_synthetic_catalogue
):
    """每请求一次 prepare、缓存容器隔离、输入冻结、权重按请求隔离。"""
    import ai.LYH_planning as LYH_planning

    LYH_prepare_calls = []
    LYH_original_prepare = LYH_planning.LYH_prepare_planning

    async def LYH_counted_prepare(LYH_params):
        LYH_prepare_calls.append(1)
        return await LYH_original_prepare(LYH_params)

    monkeypatch.setattr(LYH_planning, "LYH_prepare_planning", LYH_counted_prepare)
    LYH_set_fast_settings(monkeypatch)
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    assert len(LYH_prepare_calls) == 1
    assert len(LYH_cards(LYH_events)) == 3

    LYH_version_one, LYH_places_one = LYH_planning.LYH_load_batch()
    LYH_version_two, LYH_places_two = LYH_planning.LYH_load_batch()
    assert LYH_version_one == LYH_version_two == LYH_synthetic_catalogue["version"]
    assert LYH_places_one is not LYH_places_two
    LYH_places_one.pop(next(iter(LYH_places_one)))
    assert len(LYH_places_two) == len(LYH_synthetic_catalogue["records"])

    LYH_input_required = ["广济桥"]
    LYH_prepared = asyncio.run(LYH_original_prepare(LYH_base_params(LYH_required=LYH_input_required)))
    LYH_input_required.append("被篡改")
    assert LYH_prepared["LYH_required"] == ["广济桥"]
    LYH_view_a = LYH_parallel_module.LYH_make_theme_params(
        LYH_prepared, {"m:food:潮州:1"}, LYH_prepared["LYH_rejected_models"]
    )
    LYH_view_b = LYH_parallel_module.LYH_make_theme_params(
        LYH_prepared, {"m:food:潮州:2"}, LYH_prepared["LYH_rejected_models"]
    )
    LYH_view_a["LYH_diversity"].add("only-a")
    assert "only-a" not in LYH_view_b["LYH_diversity"]
    assert LYH_view_a["LYH_places"] is LYH_view_b["LYH_places"]


def test_ranking_respects_previous_penalty_diversity_and_request_weights(
    monkeypatch, LYH_synthetic_catalogue
):
    """上一版降权、跨主题软避重与不同用户权重互不串扰。"""
    LYH_prepared_one = asyncio.run(LYH_prepare_planning(LYH_base_params(
        LYH_tag_preferences={"美食": 1.0, "古城": 1.0}, LYH_signal_count=3,
    )))
    LYH_prepared_two = asyncio.run(LYH_prepare_planning(LYH_base_params(
        LYH_tag_preferences={"自然风光": 1.0, "牛肉火锅": 1.0}, LYH_signal_count=3,
    )))
    assert LYH_prepared_one["LYH_weights"] != LYH_prepared_two["LYH_weights"]
    assert LYH_prepared_one["LYH_places"] is not LYH_prepared_two["LYH_places"]
    LYH_base_rank = LYH_rank_places(LYH_prepared_one, ("food",), "A", "潮州", LYH_limit=8)
    assert LYH_base_rank
    LYH_top_id = LYH_base_rank[0]["id"]
    LYH_prepared_one["LYH_previous_ids"] = [LYH_top_id]
    LYH_repeat_rank = LYH_rank_places(LYH_prepared_one, ("food",), "A", "潮州", LYH_limit=8)
    assert LYH_repeat_rank[0]["id"] != LYH_top_id
    LYH_prepared_one["LYH_previous_ids"] = []
    LYH_prepared_one["LYH_diversity"] = {LYH_top_id}
    LYH_diversity_rank = LYH_rank_places(LYH_prepared_one, ("food",), "A", "潮州", LYH_limit=8)
    assert LYH_diversity_rank[0]["id"] != LYH_top_id


def test_three_soft_differentiated_baselines_when_model_unavailable(
    monkeypatch, LYH_synthetic_catalogue
):
    """模型不可用时三套目录基线仍体现主题差异，而非三份相同路线。"""
    LYH_set_fast_settings(monkeypatch)
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(
        LYH_base_params(days=3, LYH_brief="只在潮州")
    ))
    LYH_complete_cards = LYH_cards(LYH_events)
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    LYH_signatures = {
        LYH_plan["plan_id"]: tuple(
            LYH_item["LYH_place_id"] for LYH_day in LYH_plan["days"]
            for LYH_item in LYH_day["activities"]
        )
        for LYH_plan in LYH_complete_cards
    }
    assert len(set(LYH_signatures.values())) >= 2


def test_concurrent_requests_share_global_model_cap_and_isolate_user_state(
    monkeypatch, LYH_synthetic_catalogue
):
    """不同用户并发请求共享全局模型上限，偏好与结果互不串扰。"""
    LYH_set_fast_settings(
        monkeypatch,
        LYH_PLAN_MODEL_CONCURRENCY=2,
        LYH_GLOBAL_MODEL_CONCURRENCY=2,
    )
    LYH_active = {"now": 0, "max": 0}
    LYH_prompts = []

    async def LYH_handler(LYH_theme_id, LYH_prompt):
        LYH_prompts.append(LYH_prompt)
        LYH_active["now"] += 1
        LYH_active["max"] = max(LYH_active["max"], LYH_active["now"])
        try:
            await asyncio.sleep(0.05)
            return "not json"
        finally:
            LYH_active["now"] -= 1

    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(LYH_handler))

    async def LYH_run():
        async def LYH_consume(LYH_params):
            LYH_events = []
            async for LYH_raw in LYH_trip_agent.generate_trip_plans_stream(LYH_params):
                for LYH_line in LYH_raw.splitlines():
                    if LYH_line.startswith("data: "):
                        LYH_events.append(json.loads(LYH_line[6:]))
            return LYH_events

        return await asyncio.gather(
            LYH_consume(LYH_base_params(LYH_brief="只在汕头")),
            LYH_consume(LYH_base_params(LYH_brief="只在潮州", origin="深圳")),
        )

    LYH_events_list = asyncio.run(LYH_run())
    assert LYH_active["max"] == 2
    assert sum("只在汕头" in LYH_prompt for LYH_prompt in LYH_prompts) == 3
    assert sum("只在潮州" in LYH_prompt for LYH_prompt in LYH_prompts) == 3
    for LYH_events, LYH_expected_city in zip(LYH_events_list, ("汕头", "潮州")):
        LYH_complete_cards = LYH_cards(LYH_events)
        assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
        for LYH_plan in LYH_complete_cards:
            for LYH_day in LYH_plan["days"]:
                for LYH_item in LYH_day["activities"]:
                    LYH_place = LYH_synthetic_catalogue["records"][LYH_item["LYH_place_id"]]
                    assert LYH_city(LYH_place["district"]) == LYH_expected_city


def test_no_catalogue_entry_keeps_legacy_pipeline(monkeypatch, tmp_path):
    """无目录入口保留旧的三阶段流水线与增量卡片行为。"""
    from ai.prompts import sse_event

    monkeypatch.setenv("LYH_PLACES_DB", str(tmp_path / "missing-catalogue.sqlite3"))

    async def LYH_fake_narration(LYH_params):
        yield sse_event("thinking", label="旧版开场")

    class LYH_LegacyGraph:
        async def astream(self, LYH_state, stream_mode="updates"):
            LYH_plan_id = LYH_state["plan_id"]
            LYH_days = int(LYH_state["days"])
            yield {"orchestrator_plan": {"route_framework": {
                "city_flow": "旧流程骨架",
                "day_themes": [{"day": LYH_day, "theme": "旧主题", "area": "潮州"}
                               for LYH_day in range(1, LYH_days + 1)],
            }}}
            yield {"orchestrator_merge": {"merged_plan": {
                "plan_id": LYH_plan_id,
                "title": f"方案{LYH_plan_id}",
                "theme": LYH_state.get("theme", ""),
                "summary": "旧流程方案",
                "transport": {},
                "hotels": [],
                "days": [
                    {"day": LYH_day, "title": f"第{LYH_day}天", "activities": [
                        {"time": "09:00", "name": "旧流程地点", "type": "scenery"},
                    ]}
                    for LYH_day in range(1, LYH_days + 1)
                ],
                "tips": [],
            }}}

    monkeypatch.setattr(LYH_trip_agent, "LYH_legacy_narration", LYH_fake_narration)
    LYH_module = types.ModuleType("ai.trip_graph")
    LYH_module.get_trip_graph = lambda: LYH_LegacyGraph()
    monkeypatch.setitem(sys.modules, "ai.trip_graph", LYH_module)
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert all(len(LYH_plan["days"]) == 2 for LYH_plan in LYH_complete_cards)
    assert any(LYH_event.get("type") == "trip_card" and not LYH_event["plan"].get("LYH_complete")
               for LYH_event in LYH_events)


def test_candidate_duplicate_place_and_missing_day_fall_back(
    monkeypatch, LYH_synthetic_catalogue
):
    """候选重复地点或缺少日期时按缺项回退目录基线。"""
    LYH_set_fast_settings(monkeypatch)
    LYH_invalid = {
        "A": {"days": [
            {"day": 1, "activities": [
                {"LYH_place_id": "m:food:汕头:1", "period": "午餐", "reason": "重复"},
                {"LYH_place_id": "m:food:汕头:1", "period": "晚餐", "reason": "重复"},
            ]},
            {"day": 2, "activities": [
                {"LYH_place_id": "m:food:汕头:2", "period": "午餐", "reason": "重复"},
            ]},
        ]},
        "B": {"days": [
            {"day": 1, "activities": [
                {"LYH_place_id": "m:food:潮州:1", "period": "午餐", "reason": "缺天"},
            ]},
        ]},
        "C": {"days": [
            {"day": 1, "activities": [
                {"LYH_place_id": "m:food:潮州:1", "period": "午餐", "reason": "缺天"},
            ]},
            {"day": 3, "activities": [
                {"LYH_place_id": "m:food:潮州:2", "period": "午餐", "reason": "越界"},
            ]},
        ]},
    }
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda LYH_theme_id, LYH_prompt: LYH_invalid[LYH_theme_id]))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(LYH_base_params()))
    LYH_complete_cards = LYH_cards(LYH_events)
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"A", "B", "C"}
    assert len(LYH_complete_cards) == 3
    assert not any(LYH_item.get("reason") in {"重复", "缺天", "越界"}
                   for LYH_plan in LYH_complete_cards for LYH_day in LYH_plan["days"]
                   for LYH_item in LYH_day["activities"])


def test_partial_failure_keeps_other_themes_and_reports_theme_id(
    monkeypatch, LYH_synthetic_catalogue
):
    """单套客观失败时其余主题正常完成，失败套 theme_id 等于其 plan_id。"""
    LYH_set_fast_settings(monkeypatch)
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_events = LYH_collect(LYH_trip_agent.generate_trip_plans_stream(
        LYH_base_params(LYH_locks={
            "A": [{"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "missing:lock"}],
        })
    ))
    LYH_complete_cards = LYH_cards(LYH_events)
    LYH_failed = [LYH_event for LYH_event in LYH_events if LYH_event.get("type") == "plan_failed"]
    assert {LYH_plan["plan_id"] for LYH_plan in LYH_complete_cards} == {"B", "C"}
    assert len(LYH_failed) == 1
    assert LYH_failed[0]["theme_id"] == "A"
    assert LYH_failed[0]["error"]
    assert any(LYH_event.get("type") == "token" and "2/3" in LYH_event.get("content", "")
               for LYH_event in LYH_events)


def test_api_stream_ends_with_done_on_fallback_and_failure(
    monkeypatch, LYH_synthetic_catalogue
):
    """SSE 接口在目录回退与全部失败两种结束路径都以 done 结尾。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.trip import router as LYH_trip_router
    from utils.dependencies import get_current_user

    LYH_records = LYH_synthetic_catalogue["records"]
    LYH_set_fast_settings(monkeypatch)
    LYH_install_fake_llm(monkeypatch, LYH_FakeLLM(lambda *LYH_args: RuntimeError("model down")))
    LYH_app = FastAPI()
    LYH_app.include_router(LYH_trip_router, prefix="/api/v1")

    async def LYH_current_user():
        return SimpleNamespace(id=9901)

    LYH_app.dependency_overrides[get_current_user] = LYH_current_user
    LYH_client = TestClient(LYH_app)
    LYH_response = LYH_client.post("/api/v1/trip/plan/stream", json={
        "origin": "广州", "days": 2, "crowd_type": "couple",
        "preferences": ["文化"], "budget": "mid",
    })
    assert LYH_response.status_code == 200
    LYH_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_response.text.splitlines()
                  if LYH_line.startswith("data: ")]
    assert LYH_events[-1]["type"] == "done"
    assert {LYH_event["plan"]["plan_id"] for LYH_event in LYH_events
            if LYH_event["type"] == "trip_card" and LYH_event["plan"].get("LYH_complete")} == {"A", "B", "C"}

    LYH_app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=9902)
    LYH_failure_response = LYH_client.post("/api/v1/trip/plan/stream", json={
        "origin": "广州", "days": 2, "crowd_type": "couple",
        "preferences": ["文化"], "budget": "mid",
        "LYH_brief": "一定去不存在的地方",
    })
    assert LYH_failure_response.status_code == 200
    LYH_failure_events = [json.loads(LYH_line[6:]) for LYH_line in LYH_failure_response.text.splitlines()
                          if LYH_line.startswith("data: ")]
    assert LYH_failure_events[-1]["type"] == "done"
    LYH_failed = [LYH_event for LYH_event in LYH_failure_events if LYH_event["type"] == "plan_failed"]
    assert {LYH_event["theme_id"] for LYH_event in LYH_failed} == {"A", "B", "C"}
