"""RP-001 公开 API 契约验证：POST /api/v1/trip/plan/refine SSE 字段保持兼容。"""
import copy
import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import FakeLLM, draft_from

import ai.refine_agent as refine_agent
from routers.trip import router as trip_router
from utils.dependencies import get_current_user


def build_client():
    app = FastAPI()
    app.include_router(trip_router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    return TestClient(app)


def parse_sse(text):
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def test_refine_endpoint_returns_compatible_sse_preview(monkeypatch, plan):
    draft = draft_from(plan, lambda d: (
        d["days"][0]["activities"].__setitem__(
            0, {"time": "10:00", "name": "牌坊街", "type": "culture", "LYH_place_id": "m:culture:paifang"}
        ),
        d["days"][1]["activities"].__setitem__(
            1, {"time": "10:30", "name": "牌坊卤鹅", "type": "food", "LYH_place_id": "m:food:lue2"}
        ),
    ))
    fake = FakeLLM(draft)
    monkeypatch.setattr(refine_agent, "get_llm", lambda *args, **kwargs: fake)

    response = build_client().post("/api/v1/trip/plan/refine", json={
        "plan": copy.deepcopy(plan),
        "request": "把第二天的午餐换成别的地方",
        "scope": {"day": 2},
    })
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    types = [event["type"] for event in events]
    assert types[0] == "thinking"
    assert "trip_card" in types
    assert types[-1] == "done"
    assert "error" not in types
    card = next(event["plan"] for event in events if event["type"] == "trip_card")
    assert card["plan_id"] == "B"
    assert card["LYH_complete"] is True
    assert card["_refined"] is True
    assert card["days"][1]["activities"][1]["name"] == "牌坊卤鹅"
    assert card["days"][0] == plan["days"][0]
    assert card["days"][2] == plan["days"][2]


def test_refine_endpoint_reports_error_without_trip_card(monkeypatch, plan):
    draft = draft_from(plan, lambda d: d["days"].pop())
    fake = FakeLLM(draft)
    monkeypatch.setattr(refine_agent, "get_llm", lambda *args, **kwargs: fake)

    response = build_client().post("/api/v1/trip/plan/refine", json={
        "plan": copy.deepcopy(plan),
        "request": "把行程延长到四天",
        "constraints": {"days": 4},
    })
    assert response.status_code == 200
    events = parse_sse(response.text)
    types = [event["type"] for event in events]
    assert "trip_card" not in types
    assert types[-1] == "done"
    error = next(event for event in events if event["type"] == "error")
    assert "天数不完整" in error["message"]
    assert "原方案已保留" in error["message"]
