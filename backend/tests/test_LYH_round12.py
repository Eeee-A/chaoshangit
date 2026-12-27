"""第十二轮 · 营业窗口与短编号模型契约。测试不调用外部服务。"""
import json

import pytest

import ai.LYH_itinerary as LYH_it
from ai.LYH_planning import LYH_open_status, LYH_regular_hours
from ai.LYH_parallel import LYH_short_request, LYH_expand_reply


@pytest.mark.parametrize("LYH_text,LYH_at,LYH_length,LYH_result", [
    ("周一至周日 07:00-13:30 2026-02-17至2026-02-17 周二 全天关闭", 1080, 50, False),
    ("周一至周日 07:00-13:30 2026-02-17至2026-02-17 周二 全天关闭", 760, 50, True),
    ("周一至周日 07:00-13:30 2026-02-17至2026-02-17 周二 全天关闭", 761, 50, False),
    ("10:00-13:30，17:00至21:00", 800, 30, False),
    ("周一至周四 10:00–22:00；周五至周日 10:00～21:00", 1220, 50, False),
    ("17:00-02:00", 30, 50, True),
    ("17:00-02:00", 75, 50, False),
    ("暂停营业", 1080, 1, False),
    ("时间以门店为准", 1080, 1, None),
    ("09:00-17:00 16:00停止入场", 961, 10, False),
    ("09:00-17:00 最晚进入16:00", 960, 60, True),
    ("10:00-15:00 10-01至10-07 周一至周日 10:00-21:30", 1080, 30, False),
])
def LYH_test_window(LYH_text, LYH_at, LYH_length, LYH_result):
    assert LYH_open_status({"hours":LYH_text}, LYH_at, LYH_length) is LYH_result


def LYH_food(LYH_key, LYH_hours):
    return dict(id=LYH_key, name=LYH_key, kind="food", district="金平区", category="粿品",
                hours=LYH_hours, lat=23.35, lng=116.70, duration=50, price=20)


@pytest.mark.parametrize("LYH_hours,LYH_expected", [
    ("周一至周日 07:00-13:30 2026-02-17至2026-02-17 周二 全天关闭", "替代店"),
    ("周一到周日 17:00-18:30", "原店"),
])
def LYH_test_early_or_replace(LYH_hours, LYH_expected, monkeypatch):
    LYH_original = LYH_food("原店", LYH_hours)
    LYH_late = LYH_food("替代店", "17:00-22:00")
    monkeypatch.setattr(LYH_it, "LYH_rank_places", lambda *LYH_a, **LYH_kw: [LYH_food("未知", None), LYH_late])
    LYH_slots = []
    LYH_it.LYH_fill_day(LYH_slots, 1, "", "A", [(LYH_original,1080)], {}, set(), LYH_fill_defaults=False)
    assert len(LYH_slots) == 1
    LYH_time, LYH_end, LYH_coord, LYH_item = LYH_slots[0]
    assert LYH_item["name"] == LYH_expected
    assert LYH_open_status(LYH_item["LYH_place_info"], LYH_time, LYH_end-LYH_time)
    assert LYH_item["LYH_hours_change"]["action"] == ("move" if LYH_expected=="原店" else "replace")


def LYH_test_required():
    LYH_slots={1:[]}
    LYH_it.LYH_reserve_required({"A":LYH_food("A", "每天 07:00-13:30")}, {1:[]}, {}, LYH_slots, {}, set())
    assert LYH_slots[1][0][1] <= 810
    with pytest.raises(ValueError,match="必去点"):
        LYH_it.LYH_reserve_required({"B":LYH_food("B", "暂停营业")}, {1:[]}, {}, {1:[]}, {}, set())


def LYH_test_short_ids():
    LYH_item = dict(LYH_food("粿汁店","07:00-13:30"), LYH_place_id="merchant:food:123456789")
    LYH_prompt, LYH_ids = LYH_short_request({"prompt":"方案A\n## 地点目录候选\n"+json.dumps(LYH_item)},1)
    assert "merchant:" not in LYH_prompt and "07:00-13:30" in LYH_prompt
    LYH_reply = LYH_expand_reply('{"days":[[[1,"午餐","早市尝粿汁"]]]}',LYH_ids)
    assert json.loads(LYH_reply)["days"][0]["activities"][0]["LYH_place_id"]==LYH_item["LYH_place_id"]
    for LYH_bad in ("true", "0", "2", "-1"):
        assert LYH_expand_reply('{"days":[[['+LYH_bad+',"午餐","越界"]]]}',LYH_ids) is None
    assert LYH_expand_reply('{"days":[{"day":1}]}',LYH_ids)=='{"days":[{"day":1}]}'



def LYH_test_short_repeats():
    LYH_first = [["1", "上午", "听潮"]]
    LYH_reply = LYH_expand_reply(json.dumps({"days":[LYH_first, LYH_first + [[2,"12:15","午餐"]]]}), ["a","b"])
    assert json.loads(LYH_reply)["days"][1]["activities"] == [
        {"LYH_place_id":"b", "time":"12:15", "period":"12:15", "reason":"午餐"}]
    for LYH_bad in (LYH_first, [[2,"随便","午餐"]], [[2,"下午",""]]):
        assert LYH_expand_reply(json.dumps({"days":[LYH_first, LYH_bad]}), ["a","b"]) is None

def LYH_test_dinner_choices(monkeypatch):
    LYH_drink = dict(LYH_food("鄰里·手打柠檬茶(砲台店)", "10:00-22:00"), category="其他")
    LYH_lunch = LYH_food("粿店(总店)", "10:00-21:30")
    LYH_repeat = LYH_food("粿店(旗舰店)", "10:00-21:30")
    LYH_local = dict(LYH_food("卤鹅铺", "10:00-20:30"), category="卤鹅")
    LYH_options = [LYH_drink, LYH_repeat, LYH_local]
    monkeypatch.setattr(LYH_it, "LYH_rank_places", lambda *LYH_a, **LYH_kw: LYH_options)
    LYH_slots = []
    LYH_it.LYH_add_slot(LYH_slots, LYH_lunch, 720)
    LYH_it.LYH_fill_day(LYH_slots, 1, "", "A", [(LYH_drink,1080)], {}, {"午餐"}, LYH_fill_defaults=False)
    assert LYH_slots[-1][3]["name"] == "卤鹅铺"
    assert not LYH_it.LYH_is_meal(LYH_drink)

@pytest.mark.parametrize("LYH_has_backup", [True, False])
def LYH_test_backup_budget(monkeypatch, LYH_has_backup):
    import asyncio
    from types import SimpleNamespace
    import ai.model_selector as LYH_selector

    LYH_calls = []
    monkeypatch.setattr(LYH_selector, "settings", SimpleNamespace(
        MODEL_CHAIN_HIGH="qwen:first,deepseek:second",
        QWEN_API_KEY="local-test", DEEPSEEK_API_KEY="local-test" if LYH_has_backup else ""))
    monkeypatch.setattr(LYH_selector, "_ensure_factories", lambda: None)

    def LYH_factory(LYH_model, **LYH_options):
        LYH_calls.append((LYH_model, LYH_options["request_timeout"]))

        async def LYH_call(LYH_prompt):
            if LYH_model == "first":
                raise TimeoutError("simulated")
            return SimpleNamespace(content="ok")

        return SimpleNamespace(ainvoke=LYH_call)

    monkeypatch.setattr(LYH_selector, "_PROVIDER_FACTORIES", {"qwen": LYH_factory, "deepseek": LYH_factory})

    async def LYH_run():
        LYH_client = LYH_selector.LYH_route_llm(set(), "high", .4, 12, 1024, {},
                                               asyncio.get_running_loop().time() + 15)
        if LYH_has_backup:
            assert (await LYH_client.ainvoke("test")).content == "ok"
            assert 10 <= LYH_calls[0][1] <= 10.5
            assert LYH_calls[1][0] == "second"
        else:
            with pytest.raises(LYH_selector.LYH_RouteModelsUnavailable):
                await LYH_client.ainvoke("test")
            assert LYH_calls == [("first", 12.0)]

    asyncio.run(LYH_run())
