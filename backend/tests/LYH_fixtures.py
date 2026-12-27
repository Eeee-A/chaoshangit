"""RP-001 可共享的虚拟目录与行程夹具（不包含真实商家或高德原始数据）。"""

import json
import sqlite3
from copy import deepcopy

LYH_TEST_VERSION = "rp001-test-catalogue-v1"

LYH_TEST_PLACES = {
    "merchant:culture:guangjiqiao": {
        "id": "merchant:culture:guangjiqiao", "name": "广济桥", "kind": "culture",
        "lat": 23.6647, "lng": 116.6484, "district": "潮州湘桥", "category": "古桥",
        "tags": ["古桥", "非遗"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.8, "hours": "09:00-17:30", "duration": 45, "price": 20,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:culture:paifangjie": {
        "id": "merchant:culture:paifangjie", "name": "牌坊街", "kind": "culture",
        "lat": 23.6650, "lng": 116.6430, "district": "潮州湘桥", "category": "街区",
        "tags": ["古城", "非遗"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.7, "hours": "全天开放", "duration": 45, "price": 0,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:culture:kaiyuansi": {
        "id": "merchant:culture:kaiyuansi", "name": "开元寺", "kind": "culture",
        "lat": 23.6655, "lng": 116.6440, "district": "潮州湘桥", "category": "寺庙",
        "tags": ["古寺"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.6, "hours": "08:00-17:00", "duration": 45, "price": 0,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:culture:hanwengongci": {
        "id": "merchant:culture:hanwengongci", "name": "韩文公祠", "kind": "culture",
        "lat": 23.6670, "lng": 116.6560, "district": "潮州湘桥", "category": "祠堂",
        "tags": ["历史"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.6, "hours": "08:30-17:00", "duration": 45, "price": 0,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:culture:longhuguzhai": {
        "id": "merchant:culture:longhuguzhai", "name": "龙湖古寨", "kind": "culture",
        "lat": 23.6100, "lng": 116.6900, "district": "潮州潮安", "category": "古寨",
        "tags": ["古建筑"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.5, "hours": "08:30-17:30", "duration": 60, "price": 30,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:gongfucha": {
        "id": "merchant:food:gongfucha", "name": "潮州工夫茶", "kind": "food",
        "lat": 23.6652, "lng": 116.6445, "district": "潮州湘桥", "category": "美食",
        "tags": ["工夫茶", "非遗"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.7, "hours": "10:00-22:00", "duration": 60, "price": 30,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:niurouhuoguo": {
        "id": "merchant:food:niurouhuoguo", "name": "潮州牛肉火锅", "kind": "food",
        "lat": 23.6640, "lng": 116.6435, "district": "潮州湘桥", "category": "美食",
        "tags": ["牛肉火锅"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.7, "hours": "10:00-22:00", "duration": 60, "price": 60,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:guotiao": {
        "id": "merchant:food:guotiao", "name": "潮州粿条", "kind": "food",
        "lat": 23.6638, "lng": 116.6425, "district": "潮州湘桥", "category": "美食",
        "tags": ["粿条"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.5, "hours": "07:00-21:00", "duration": 45, "price": 25,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:lue": {
        "id": "merchant:food:lue", "name": "潮州卤鹅", "kind": "food",
        "lat": 23.6635, "lng": 116.6420, "district": "潮州湘桥", "category": "美食",
        "tags": ["卤鹅"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.6, "hours": "10:00-21:00", "duration": 50, "price": 45,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:haolao": {
        "id": "merchant:food:haolao", "name": "潮州蚝烙", "kind": "food",
        "lat": 23.6648, "lng": 116.6438, "district": "潮州湘桥", "category": "美食",
        "tags": ["蚝烙"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.6, "hours": "10:00-21:00", "duration": 45, "price": 35,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:hotel:kezhan": {
        "id": "merchant:hotel:kezhan", "name": "潮州客栈", "kind": "hotel",
        "lat": 23.6645, "lng": 116.6432, "district": "潮州湘桥", "category": "住宿",
        "tags": ["古城"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.5, "hours": "24小时营业", "duration": None, "price": 300,
        "estimate": 320, "estimate_max": None, "reservation": None,
    },
    "merchant:scenery:xiaogongyuan": {
        "id": "merchant:scenery:xiaogongyuan", "name": "汕头小公园", "kind": "scenery",
        "lat": 23.3570, "lng": 116.6720, "district": "汕头金平", "category": "景点",
        "tags": ["骑楼"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.5, "hours": "全天开放", "duration": 45, "price": 0,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:food:shantouhuoguo": {
        "id": "merchant:food:shantouhuoguo", "name": "汕头牛肉火锅", "kind": "food",
        "lat": 23.3572, "lng": 116.6725, "district": "汕头金平", "category": "美食",
        "tags": ["牛肉火锅"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.6, "hours": "10:00-22:00", "duration": 60, "price": 70,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
    "merchant:culture:jieyangxuegong": {
        "id": "merchant:culture:jieyangxuegong", "name": "揭阳学宫", "kind": "culture",
        "lat": 23.5480, "lng": 116.3700, "district": "揭阳榕城", "category": "学宫",
        "tags": ["古建筑"], "source": "测试目录", "updated": "2026-01-01",
        "rating": 4.5, "hours": "08:30-17:00", "duration": 45, "price": 0,
        "estimate": None, "estimate_max": None, "reservation": None,
    },
}


def LYH_write_catalogue(LYH_path):
    LYH_connection = sqlite3.connect(LYH_path)
    try:
        LYH_connection.execute("CREATE TABLE places (id TEXT PRIMARY KEY, kind TEXT, record TEXT, version TEXT)")
        LYH_connection.executemany(
            "INSERT INTO places VALUES (?, ?, ?, ?)",
            [(LYH_place["id"], LYH_place["kind"], json.dumps(LYH_place, ensure_ascii=False), LYH_TEST_VERSION)
             for LYH_place in LYH_TEST_PLACES.values()],
        )
        LYH_connection.commit()
    finally:
        LYH_connection.close()
    return LYH_path


def LYH_test_activity(LYH_place_id, LYH_time):
    from ai.LYH_planning import LYH_apply_place

    LYH_place = LYH_TEST_PLACES[LYH_place_id]
    return LYH_apply_place({"name": LYH_place["name"], "type": LYH_place["kind"], "time": LYH_time}, LYH_place)


def LYH_plan_b():
    from ai.LYH_planning import LYH_apply_place, LYH_update_geometry

    LYH_plan = {
        "plan_id": "B",
        "title": "潮州3天 · 文化寻根",
        "theme": "文化寻根",
        "summary": "潮州3天 · 文化寻根",
        "days": [
            {"day": 1, "title": "潮州古城", "area": "潮州", "activities": [
                LYH_test_activity("merchant:culture:paifangjie", "09:00"),
                LYH_test_activity("merchant:food:niurouhuoguo", "11:30"),
                LYH_test_activity("merchant:culture:kaiyuansi", "14:00"),
                LYH_test_activity("merchant:culture:hanwengongci", "16:00"),
            ]},
            {"day": 2, "title": "潮州非遗", "area": "潮州", "activities": [
                LYH_test_activity("merchant:culture:guangjiqiao", "09:00"),
                LYH_test_activity("merchant:food:gongfucha", "10:30"),
                LYH_test_activity("merchant:food:lue", "18:30"),
            ]},
            {"day": 3, "title": "潮州潮安", "area": "潮州", "activities": [
                LYH_test_activity("merchant:culture:longhuguzhai", "09:30"),
                LYH_test_activity("merchant:food:guotiao", "12:00"),
            ]},
        ],
        "hotels": [
            LYH_apply_place(
                {"level": "comfort", "LYH_stay_after_days": [1, 2], "LYH_stay_nights": 2},
                LYH_TEST_PLACES["merchant:hotel:kezhan"],
            )
        ],
        "transport": {},
        "tips": ["开放安排、票价和预约状态以景点及商家当天公告为准。"],
        "enrichment": {"marker": "old-enrichment"},
        "LYH_locked_activities": [
            {"LYH_day": 1, "LYH_time": "09:00", "LYH_place_id": "merchant:culture:paifangjie"},
            {"LYH_day": 2, "LYH_time": "09:00", "LYH_place_id": "merchant:culture:guangjiqiao"},
        ],
        "LYH_requirements": {
            "LYH_brief": "只在潮州，一定去广济桥，第二天下午留空",
            "LYH_required": ["广济桥"],
            "LYH_free_periods": [{"day": 2, "period": "下午"}],
            "LYH_region": "潮州",
            "user_waypoints": [],
        },
        "LYH_catalogue_version": LYH_TEST_VERSION,
        "LYH_complete": True,
    }
    LYH_plan["days"][0]["title"] = "潮州古城"
    LYH_plan["days"][1]["title"] = "潮州非遗"
    LYH_plan["days"][2]["title"] = "潮州慢游"
    LYH_plan["title"] = "潮州3天 · 文化寻根"
    LYH_plan["summary"] = "潮州3天 · 文化寻根。安排包括牌坊街、潮州牛肉火锅、开元寺、韩文公祠。"
    LYH_update_geometry(LYH_plan)
    return LYH_plan


def LYH_copy(value):
    return deepcopy(value)
