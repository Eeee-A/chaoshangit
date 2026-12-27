"""RP-001 微调链路测试夹具：合成地点目录 + 虚拟行程。"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

# 在导入 ai.* 之前设置测试环境，避免依赖真实密钥和目录。
os.environ.setdefault("JWT_SECRET", "rp001-test-secret")
os.environ["ENABLE_ROUTE_ENRICHER"] = "false"

CATALOGUE_PATH = Path(tempfile.mkdtemp(prefix="rp001-")) / "places.sqlite3"
os.environ["LYH_PLACES_DB"] = str(CATALOGUE_PATH)


def build_catalogue():
    records = {}

    def add(pid, name, kind, lat, lng, district, category, tags, hours, price, duration=45):
        records[pid] = {
            "id": pid, "name": name, "kind": kind, "lat": lat, "lng": lng,
            "district": district, "category": category, "tags": tags,
            "source": "synthetic", "rating": 4.5, "hours": hours, "duration": duration,
            "price": price, "estimate": price,
        }

    add("m:scenery:guangji", "广济桥", "scenery", 23.6647, 116.6484, "潮州湘桥区", "景点",
        ["古城", "非遗"], "09:00-17:30", 20, 45)
    add("m:culture:paifang", "牌坊街", "culture", 23.6650, 116.6430, "潮州湘桥区", "街区",
        ["古城", "美食"], "全天开放", 0, 60)
    add("m:culture:kaiyuan", "开元寺", "culture", 23.6655, 116.6440, "潮州湘桥区", "寺庙",
        ["古城", "非遗"], "08:00-17:00", 0, 45)
    add("m:culture:hanwen", "韩文公祠", "culture", 23.6670, 116.6560, "潮州湘桥区", "祠堂",
        ["文化"], "08:30-17:00", 0, 45)
    add("m:culture:longhu", "龙湖古寨", "culture", 23.6100, 116.6900, "潮州潮安区", "古寨",
        ["文化"], "08:00-18:00", 0, 60)
    add("m:culture:jilue", "己略黄公祠", "culture", 23.6640, 116.6420, "潮州湘桥区", "祠堂",
        ["非遗"], "08:30-17:30", 0, 45)
    add("m:food:lue1", "卤鹅老店", "food", 23.6642, 116.6451, "潮州湘桥区", "潮州菜",
        ["卤鹅", "美食"], "10:00-21:00", 60, 50)
    add("m:food:lue2", "牌坊卤鹅", "food", 23.6653, 116.6425, "潮州湘桥区", "潮州菜",
        ["卤鹅", "美食"], "10:00-21:00", 75, 50)
    add("m:food:tea", "工夫茶馆", "food", 23.6651, 116.6460, "潮州湘桥区", "茶饮",
        ["工夫茶", "美食"], "09:00-22:00", 40, 40)
    add("m:food:noodle", "粿条小店", "food", 23.6648, 116.6438, "潮州湘桥区", "小吃",
        ["粿条", "美食"], "07:00-20:00", 25, 40)
    add("m:food:beef", "潮州牛肉火锅", "food", 23.6658, 116.6470, "潮州湘桥区", "火锅",
        ["牛肉", "美食"], "11:00-22:00", 90, 60)
    add("m:food:porridge", "砂锅粥店", "food", 23.6645, 116.6468, "潮州湘桥区", "粥品",
        ["砂锅粥", "美食"], "10:00-22:00", 55, 45)
    add("m:food:dessert", "潮州糖水铺", "food", 23.6652, 116.6446, "潮州湘桥区", "甜品",
        ["糖水", "美食"], "10:00-22:00", 20, 35)
    add("m:food:springroll", "春卷小店", "food", 23.6649, 116.6455, "潮州湘桥区", "小吃",
        ["春卷", "美食"], "09:00-20:00", 18, 35)
    add("m:food:goose", "古城卤味馆", "food", 23.6656, 116.6432, "潮州湘桥区", "潮州菜",
        ["卤味", "美食"], "10:00-21:00", 68, 50)
    add("m:hotel:gucheng", "潮州古城客栈", "hotel", 23.6650, 116.6445, "潮州湘桥区", "住宿",
        ["古城"], "全天", 220, 0)
    add("m:hotel:xiangqiao", "湘桥酒店", "hotel", 23.6654, 116.6455, "潮州湘桥区", "住宿",
        ["古城"], "全天", 320, 0)

    if not CATALOGUE_PATH.exists():
        CATALOGUE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(CATALOGUE_PATH) as conn:
            conn.execute("CREATE TABLE places (id TEXT PRIMARY KEY, kind TEXT, record TEXT, version TEXT)")
            for pid, record in records.items():
                conn.execute(
                    "INSERT INTO places VALUES (?, ?, ?, ?)",
                    (pid, "v1", json.dumps(record, ensure_ascii=False), "v1"),
                )
    return records


PLACES = build_catalogue()


def activity(pid, time):
    place = PLACES[pid]
    return {
        "time": time,
        "name": place["name"],
        "type": place["kind"],
        "LYH_place_id": pid,
        "lat": place["lat"],
        "lng": place["lng"],
        "description": "原方案描述",
        "duration": f"约 {place['duration']} 分钟",
    }


def make_plan():
    return {
        "plan_id": "B",
        "title": "潮州三日文化游",
        "theme": "文化寻根",
        "summary": "旧方案简介",
        "days": [
            {"day": 1, "title": "古城初探", "area": "潮州", "activities": [
                activity("m:scenery:guangji", "09:00"),
                activity("m:food:lue1", "11:30"),
                activity("m:culture:paifang", "14:00"),
                activity("m:food:tea", "16:30"),
            ]},
            {"day": 2, "title": "古寺与留白", "area": "潮州", "activities": [
                activity("m:culture:kaiyuan", "09:00"),
                activity("m:food:noodle", "10:30"),
                activity("m:food:beef", "18:30"),
            ]},
            {"day": 3, "title": "古寨漫步", "area": "潮州", "activities": [
                activity("m:culture:longhu", "09:30"),
                activity("m:food:porridge", "12:00"),
                activity("m:culture:jilue", "14:30"),
            ]},
        ],
        "hotels": [], "transport": {}, "tips": [],
        "LYH_locked_activities": [
            {"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "m:scenery:guangji"},
            {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "m:culture:kaiyuan"},
        ],
        "LYH_requirements": {
            "LYH_brief": "只在潮州，一定去广济桥，第二天下午留空",
            "LYH_required": ["广济桥"],
            "LYH_region": "潮州",
            "LYH_free_periods": [{"day": 2, "period": "下午"}],
        },
    }


def draft_from(plan, mutate=None):
    draft = {
        "days": [
            {
                "day": day["day"],
                "title": day.get("title"),
                "activities": [
                    {key: item.get(key) for key in ("time", "name", "type", "LYH_place_id")}
                    for item in day.get("activities", [])
                ],
            }
            for day in plan["days"]
        ]
    }
    if mutate:
        mutate(draft)
    return draft


class FakeLLM:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    async def ainvoke(self, prompt):
        self.calls += 1
        return type("FakeResponse", (), {"content": json.dumps(self.payload, ensure_ascii=False)})()


@pytest.fixture
def plan():
    return make_plan()


# ── 远端 RP-001 测试夹具兼容（tests/LYH_fixtures.py）──
import sys
from pathlib import Path as _LYH_Path

LYH_BACKEND_DIR = _LYH_Path(__file__).resolve().parents[1]
if str(LYH_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(LYH_BACKEND_DIR))
os.environ.setdefault("LLM_PROVIDER", "zhipu")
os.environ.setdefault("ENABLE_ROUTE_OPTIMIZER", "false")


@pytest.fixture
def LYH_catalogue_db(tmp_path, monkeypatch):
    from tests.LYH_fixtures import LYH_write_catalogue

    LYH_catalogue_file = tmp_path / "rp001_catalogue.sqlite3"
    LYH_write_catalogue(str(LYH_catalogue_file))
    monkeypatch.setenv("LYH_PLACES_DB", str(LYH_catalogue_file))
    yield LYH_catalogue_file


@pytest.fixture(autouse=True)
def LYH_stub_platform_places(monkeypatch):
    import ai.LYH_planning as LYH_planning_module

    async def LYH_empty_platform_places(LYH_places, LYH_user):
        return []

    monkeypatch.setattr(LYH_planning_module, "LYH_platform_places", LYH_empty_platform_places)
    yield
