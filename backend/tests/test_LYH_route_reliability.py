import asyncio
from types import SimpleNamespace

import httpx
import pytest
from openai import RateLimitError

from ai import model_selector
from ai.LYH_planning import LYH_check_dish_coverage, LYH_dish_wishes, LYH_meal_fits


def LYH_test_quota_failure_skips_retries_and_reuses_backup():
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_calls = []
        LYH_choices = []

        def LYH_make_client(LYH_model, **LYH_options):
            LYH_choices.append((LYH_model, LYH_options["max_retries"]))

            async def LYH_invoke(LYH_prompt):
                LYH_calls.append((LYH_model, LYH_prompt))
                if LYH_model == "qwen-plus":
                    LYH_request = httpx.Request("POST", "https://model.example.invalid")
                    raise RateLimitError("quota", response=httpx.Response(429, request=LYH_request),
                                         body={"error": {"code": "1113"}})
                return SimpleNamespace(content='{"ok":true}')

            return SimpleNamespace(ainvoke=LYH_invoke)

        LYH_patch.setattr(model_selector.settings, "MODEL_CHAIN_HIGH", "qwen:qwen-plus,deepseek:deepseek-flash")
        LYH_patch.setattr(model_selector.settings, "QWEN_API_KEY", "local-fixture")
        LYH_patch.setattr(model_selector.settings, "DEEPSEEK_API_KEY", "local-fixture")
        LYH_patch.setattr(model_selector, "_PROVIDER_FACTORIES", {"qwen": LYH_make_client, "deepseek": LYH_make_client})
        LYH_rejected = set()

        async def LYH_run():
            for LYH_prompt in ("first", "second"):
                LYH_llm = model_selector.LYH_route_llm(LYH_rejected, "high", 0.2, 2, 10, None)
                assert (await LYH_llm.ainvoke(LYH_prompt)).content == '{"ok":true}'

        asyncio.run(LYH_run())
        assert LYH_calls == [("qwen-plus", "first"), ("deepseek-flash", "first"), ("deepseek-flash", "second")]
        assert LYH_choices == [("qwen-plus", 0), ("deepseek-flash", 0), ("deepseek-flash", 0)]
        assert LYH_rejected == {("qwen", "qwen-plus")}


def LYH_test_model_exhaustion_returns_control_to_catalogue():
    with pytest.MonkeyPatch.context() as LYH_patch:
        LYH_patch.setattr(model_selector.settings, "MODEL_CHAIN_HIGH", "qwen:qwen-plus,deepseek:deepseek-flash")
        LYH_patch.setattr(model_selector.settings, "QWEN_API_KEY", "")
        LYH_patch.setattr(model_selector.settings, "DEEPSEEK_API_KEY", "")
        LYH_llm = model_selector.LYH_route_llm(set(), "high", 0.2, 2, 10, None)

        with pytest.raises(model_selector.LYH_RouteModelsUnavailable):
            asyncio.run(LYH_llm.ainvoke("plan"))


def LYH_test_meal_windows_and_confirmed_dish_coverage():
    assert not LYH_meal_fits(645, [])
    assert not LYH_meal_fits(780, [720])
    assert not LYH_meal_fits(660, [600])
    assert LYH_meal_fits(690, [480, 1065])
    assert LYH_dish_wishes("不想吃生腌，只想吃卤鹅和牛肉丸。") == ["卤鹅", "牛肉丸"]
    LYH_plan = {"days": [{"activities": [
        {"type": "food", "LYH_place_id": "lue"}, {"type": "scenery", "LYH_place_id": "culture"},
    ]}]}
    LYH_params = {"LYH_brief": "想吃卤鹅和牛肉丸", "LYH_places": {
        "lue": {"name": "非遗卤鹅店", "kind": "food"},
        "culture": {"name": "牛肉丸制作技艺展馆", "kind": "culture"},
    }}
    LYH_check_dish_coverage(LYH_plan, LYH_params)
    assert LYH_plan["LYH_unmet_dishes"] == ["牛肉丸"]
