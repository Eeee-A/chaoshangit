"""Build concrete itineraries and bounded previews from the planning catalogue."""

import re
from copy import deepcopy
from math import ceil

from ai.LYH_planning import (
    LYH_REQUIREMENTS, LYH_activity_duration_minutes, LYH_allowed, LYH_apply_budget,
    LYH_apply_place, LYH_city, LYH_duration, LYH_find_place, LYH_minutes, LYH_normalize,
    LYH_open_status, LYH_regular_hours, LYH_overlaps_free, LYH_per_person_budget, LYH_point, LYH_price_hint,
    LYH_MEAL_WINDOWS, LYH_check_dish_coverage, LYH_dish_wishes, LYH_is_meal, LYH_meal_fits, LYH_meal_window,
    LYH_rank_places, LYH_record_text, LYH_select_hotel, LYH_update_geometry,
)
from utils.geo import find_nearest_city, haversine


LYH_THEMES = {"A": "美食寻味", "B": "文化寻根", "C": "全景环游"}
LYH_ALL_KINDS = ("culture", "scenery", "food", "hotel")
LYH_PERIODS = {"上午": (0, 720), "下午": (720, 1080), "晚上": (1080, 1440)}


def LYH_clock(LYH_minute):
    return f"{LYH_minute // 60:02d}:{LYH_minute % 60:02d}"


def LYH_place_city(LYH_place):
    LYH_coords = LYH_point(LYH_place)
    return LYH_city(LYH_place.get("district") or "") or (find_nearest_city(*LYH_coords)[0] if LYH_coords else "")


LYH_activity_duration = LYH_activity_duration_minutes


def LYH_travel(LYH_first, LYH_second):
    return ceil(haversine(*LYH_first, *LYH_second) * 2.5) if LYH_first and LYH_second else 0


def LYH_slot_fits(LYH_place, LYH_start, LYH_day, LYH_slots, LYH_params, *, LYH_check_meals=True):
    if LYH_check_meals and LYH_is_meal(LYH_place) and not LYH_meal_fits(
        LYH_start, (LYH_other for LYH_other, LYH_slot_end, LYH_slot_point, LYH_item in LYH_slots if LYH_is_meal(LYH_item))
    ):
        return False
    LYH_duration_value = LYH_duration(LYH_place)
    LYH_end = LYH_start + LYH_duration_value
    LYH_latest = LYH_minutes(LYH_params.get("LYH_last_return"))
    if LYH_start < 0 or LYH_end > (LYH_latest if LYH_latest is not None else 1440):
        return False
    for LYH_period in LYH_params.get("LYH_free_periods") or []:
        if LYH_period.get("day") == LYH_day and LYH_period.get("period") in LYH_PERIODS:
            LYH_from, LYH_to = LYH_PERIODS[LYH_period["period"]]
            if LYH_start < LYH_to and LYH_end > LYH_from:
                return False
    if not LYH_allowed(LYH_place, LYH_params) or LYH_open_status(LYH_place, LYH_start, LYH_duration_value) is False:
        return False
    LYH_coords = LYH_point(LYH_place)
    for LYH_from, LYH_to, LYH_other_coords, LYH_activity in LYH_slots:
        LYH_gap = LYH_travel(LYH_coords, LYH_other_coords)
        if LYH_end + LYH_gap > LYH_from and LYH_to + LYH_gap > LYH_start:
            return False
    return True


def LYH_add_slot(LYH_slots, LYH_place, LYH_start, LYH_activity=None):
    if LYH_activity is not None:
        LYH_activity = deepcopy(LYH_activity)
        LYH_activity["time"] = LYH_clock(LYH_start)
    else:
        LYH_activity = LYH_apply_place({"name": LYH_place["name"], "type": LYH_place["kind"],
                                       "time": LYH_clock(LYH_start)}, LYH_place)
        LYH_activity["description"] = " · ".join(filter(None, (LYH_place.get("district"), LYH_place.get("category"))))
    LYH_slots.append((LYH_start, LYH_start + LYH_duration(LYH_place), LYH_point(LYH_place), LYH_activity))
    return LYH_activity


def LYH_collect_proposals(LYH_plan, LYH_params, LYH_count):
    LYH_proposals = {LYH_day: [] for LYH_day in range(1, LYH_count + 1)}
    LYH_areas = {}
    for LYH_index, LYH_day in enumerate(LYH_plan.get("days") or []):
        if not isinstance(LYH_day, dict):
            continue
        LYH_number = LYH_day.get("day")
        if type(LYH_number) is not int or LYH_number not in LYH_proposals:
            LYH_number = LYH_index + 1
        if LYH_number not in LYH_proposals:
            continue
        LYH_areas[LYH_number] = LYH_city(str(LYH_day.get("area") or LYH_day.get("title") or ""))
        for LYH_activity in LYH_day.get("activities") or []:
            if not isinstance(LYH_activity, dict) or LYH_activity.get("type") in {"transport", "rest", "hotel"}:
                continue
            LYH_place = LYH_find_place(LYH_activity, LYH_params, LYH_ALL_KINDS)
            if LYH_place and LYH_point(LYH_place) and LYH_allowed(LYH_place, LYH_params):
                LYH_proposals[LYH_number].append((LYH_place, LYH_minutes(LYH_activity.get("time"))))
    return LYH_proposals, LYH_areas


def LYH_required_places(LYH_params):
    LYH_requests = {LYH_normalize(LYH_name): {"name": LYH_name}
                    for LYH_name in LYH_params.get("LYH_required") or [] if LYH_normalize(LYH_name)}
    for LYH_waypoint in LYH_params.get("user_waypoints") or []:
        if isinstance(LYH_waypoint, dict) and LYH_waypoint.get("name"):
            LYH_requests[LYH_normalize(LYH_waypoint["name"])] = LYH_waypoint
    LYH_result = {}
    for LYH_name, LYH_request in LYH_requests.items():
        LYH_place = LYH_find_place(LYH_request, LYH_params, LYH_ALL_KINDS)
        if not LYH_place:
            LYH_matches = [LYH_record for LYH_record in LYH_params["LYH_names"].get(LYH_name, [])
                           if LYH_point(LYH_record) and LYH_allowed(LYH_record, LYH_params)]
            if len(LYH_matches) == 1 and not LYH_point(LYH_request):
                LYH_place = LYH_matches[0]
        if not LYH_place and LYH_point(LYH_request):
            LYH_position = LYH_point(LYH_request)
            LYH_place = {"id": f"waypoint:{LYH_name}:{LYH_position[0]:.6f},{LYH_position[1]:.6f}",
                         "name": str(LYH_request["name"]), "lat": LYH_position[0], "lng": LYH_position[1],
                         "kind": "scenery", "district": find_nearest_city(*LYH_position)[0],
                         "category": "指定地点", "source": "用户选定途经点"}
        if not LYH_place or not LYH_point(LYH_place):
            raise ValueError(f"必去点「{LYH_request['name']}」无法唯一定位，请在地图上指定")
        if not LYH_allowed(LYH_place, LYH_params):
            raise ValueError(f"必去点「{LYH_place['name']}」与本次区域或排除条件冲突")
        LYH_result[LYH_place["id"]] = LYH_place
    return LYH_result


def LYH_reserve_required(LYH_required, LYH_proposals, LYH_areas, LYH_slots, LYH_params, LYH_used):
    for LYH_id, LYH_place in LYH_required.items():
        if LYH_id in LYH_used:
            continue
        LYH_proposed = {LYH_day: LYH_time for LYH_day, LYH_items in LYH_proposals.items()
                        for LYH_item, LYH_time in LYH_items if LYH_item["id"] == LYH_id}
        LYH_city_name = LYH_place_city(LYH_place)
        LYH_days = sorted(LYH_slots, key=lambda LYH_day: (
            LYH_day not in LYH_proposed, LYH_areas.get(LYH_day) != LYH_city_name,
            len(LYH_slots[LYH_day]), LYH_day,
        ))
        for LYH_day in LYH_days:
            LYH_wanted = LYH_proposed.get(LYH_day)
            LYH_wanted = LYH_wanted if LYH_wanted is not None else (720 if LYH_place["kind"] == "food" else 600)
            LYH_times = sorted({LYH_wanted, *range(0, 1440, 5)},
                               key=lambda LYH_time: (abs(LYH_time - LYH_wanted), LYH_time))
            LYH_start = next((LYH_time for LYH_time in LYH_times
                              if LYH_slot_fits(LYH_place, LYH_time, LYH_day, LYH_slots[LYH_day], LYH_params)), None)
            if LYH_start is not None:
                LYH_add_slot(LYH_slots[LYH_day], LYH_place, LYH_start)
                LYH_areas[LYH_day] = LYH_city_name or LYH_areas.get(LYH_day, "")
                LYH_used.add(LYH_id)
                break
        else:
            raise ValueError(f"必去点「{LYH_place['name']}」没有符合营业时段和留白要求的日期")


def LYH_meal_options(LYH_time):
    LYH_window = LYH_meal_window(LYH_time) or min(
        LYH_MEAL_WINDOWS, key=lambda LYH_item: min(abs(LYH_time - LYH_item[0]), abs(LYH_time - LYH_item[1] + 1))
    )
    LYH_open, LYH_close, LYH_typical = LYH_window
    LYH_preferred = LYH_time if LYH_open <= LYH_time < LYH_close else LYH_typical
    return sorted({LYH_preferred, *range(LYH_open, LYH_close, 15)},
                  key=lambda LYH_option: (abs(LYH_option - LYH_preferred), abs(LYH_option - LYH_typical)))


def LYH_prefer_known(LYH_choices):
    return sorted(LYH_choices, key=lambda LYH_p: LYH_regular_hours(LYH_p.get("hours") or "") is None)


def LYH_food_times(LYH_place, LYH_times, LYH_day, LYH_slots, LYH_params):
    # 靠近收档时间时先前移，尽量留足转场浮动时间，同时保留可行的临界时刻。
    LYH_ok = None
    for LYH_t in LYH_times:
        if not LYH_slot_fits(LYH_place, LYH_t, LYH_day, LYH_slots, LYH_params):
            continue
        if LYH_ok is None:
            LYH_ok = LYH_t
        if LYH_open_status(LYH_place, LYH_t, LYH_duration(LYH_place) + 15) is not False:
            return LYH_t
    return LYH_ok


def LYH_reserve_dishes(LYH_params, LYH_theme, LYH_areas, LYH_slots, LYH_used):
    LYH_wishes = LYH_dish_wishes(LYH_params.get("LYH_brief"))
    LYH_cap = LYH_per_person_budget(LYH_params)
    for LYH_dish in LYH_wishes:
        if any(LYH_normalize(LYH_dish) in LYH_record_text(LYH_params["LYH_places"][LYH_id])
               for LYH_id in LYH_used if LYH_id in LYH_params["LYH_places"]
               and LYH_params["LYH_places"][LYH_id]["kind"] == "food"):
            continue
        for LYH_day, LYH_day_slots in LYH_slots.items():
            if len(LYH_day_slots) >= 5:
                continue
            LYH_region = LYH_params.get("LYH_region") or LYH_areas[LYH_day]
            LYH_anchor = LYH_day_slots[0][2] if LYH_day_slots else None
            LYH_options = LYH_rank_places(LYH_params, ("food",), LYH_theme, LYH_region, LYH_anchor,
                                           LYH_limit=60, LYH_dishes=(LYH_dish,))
            LYH_options = [LYH_place for LYH_place in LYH_options if LYH_place["id"] not in LYH_used
                           and (LYH_cap is None or LYH_place.get("price") is None or LYH_place["price"] <= LYH_cap)]
            LYH_options = LYH_prefer_known(LYH_options)
            LYH_match = next(((LYH_place, LYH_time) for LYH_time in [*LYH_meal_options(720), *LYH_meal_options(1080), *LYH_meal_options(480)]
                              for LYH_place in LYH_options
                              if LYH_slot_fits(LYH_place, LYH_time, LYH_day, LYH_day_slots, LYH_params)), None)
            if LYH_match:
                LYH_place, LYH_time = LYH_match
                LYH_add_slot(LYH_day_slots, LYH_place, LYH_time)
                LYH_used.add(LYH_place["id"])
                break


def LYH_food_priority(LYH_choices, LYH_slots):
    """优先完整营业的本地菜，重复菜系仅在同日缺替代时再选。"""
    LYH_eaten = [LYH_slot[3] for LYH_slot in LYH_slots if LYH_is_meal(LYH_slot[3])]

    def LYH_brand(LYH_place):
        return re.split(r"[(（]", LYH_place.get("name") or "", 1)[0].strip()

    LYH_brands = {LYH_brand(LYH_item) for LYH_item in LYH_eaten}
    LYH_types = {LYH_item.get("LYH_place_info", {}).get("category") for LYH_item in LYH_eaten}

    def LYH_priority(LYH_place):
        return (LYH_regular_hours(LYH_place.get("hours") or "") is None,
                bool(re.search("肯德基|麦当劳|必胜客|汉堡王", LYH_place["name"])),
                LYH_brand(LYH_place) in LYH_brands,
                LYH_place.get("category") in LYH_types)

    return sorted(LYH_choices, key=LYH_priority)


def LYH_fill_day(LYH_slots, LYH_day, LYH_area, LYH_theme, LYH_proposals, LYH_params, LYH_used,
                 LYH_fill_defaults=True):
    LYH_defaults = (("scenery", 540), ("food", 720), ("culture", 870), ("food", 1080))
    LYH_templates = []
    for LYH_index, (LYH_place, LYH_time) in enumerate(LYH_proposals[:6]):
        LYH_type = LYH_place["kind"]
        LYH_fallback = (720 if LYH_index <= 1 else 1080) if LYH_type == "food" else min(570 + 120 * LYH_index, 990)
        LYH_templates.append((LYH_type, LYH_time if LYH_time is not None else LYH_fallback, LYH_place))
    if LYH_fill_defaults:
        # 先留午晚餐名额，五站上限内再补空档。必去点、锁定活动、指定菜品已提前入表。
        LYH_templates.extend((LYH_kind, LYH_time, None) for LYH_kind, LYH_time in LYH_defaults)
        LYH_templates.sort(key=lambda LYH_row: 0 if LYH_row[0] == "food"
                           and LYH_meal_window(LYH_row[1]) in LYH_MEAL_WINDOWS[1:] else 1)
    LYH_cap = LYH_per_person_budget(LYH_params)
    LYH_repeat = set(LYH_params.get("LYH_previous_ids") or [])
    for LYH_kind, LYH_time, LYH_hint in LYH_templates:
        if len(LYH_slots) >= 5:
            break
        if (LYH_kind == "food" and LYH_meal_window(LYH_time) and any(
                LYH_is_meal(LYH_entry[3]) and LYH_meal_window(LYH_entry[0]) == LYH_meal_window(LYH_time)
                for LYH_entry in LYH_slots)):
            continue
        LYH_kinds = ("culture", "scenery") if LYH_kind in {"scenery", "culture"} else (LYH_kind,)
        LYH_before = max((LYH_entry for LYH_entry in LYH_slots if LYH_entry[0] < LYH_time), default=None, key=lambda LYH_entry: LYH_entry[0])
        LYH_after = min((LYH_entry for LYH_entry in LYH_slots if LYH_entry[0] >= LYH_time), default=None, key=lambda LYH_entry: LYH_entry[0])
        LYH_choices = LYH_rank_places(LYH_params, LYH_kinds, LYH_theme, LYH_area,
                                      LYH_before[2] if LYH_before else None, LYH_after[2] if LYH_after else None,
                                      LYH_limit=40)
        if (LYH_hint and LYH_hint["id"] not in LYH_repeat
                and (not LYH_area or LYH_city(LYH_area) == LYH_place_city(LYH_hint))):
            LYH_choices = [LYH_hint, *LYH_choices]
        LYH_refreshment = LYH_kind == "food" and LYH_hint is not None and not LYH_is_meal(LYH_hint)
        if LYH_refreshment and LYH_meal_window(LYH_time):
            # 普通候选中的饮品不占用正餐时段。
            LYH_refreshment = False
            LYH_hint = None
        if LYH_refreshment:
            LYH_choices = [] if LYH_hint["id"] in LYH_repeat else [LYH_hint]
        elif LYH_kind == "food":
            LYH_choices = [LYH_option for LYH_option in LYH_choices if LYH_is_meal(LYH_option)]
        if LYH_kind == "food":
            LYH_choices = LYH_food_priority(LYH_choices, LYH_slots)
        LYH_times = (LYH_meal_options(LYH_time) if LYH_kind == "food" and not LYH_refreshment else
                     [LYH_time, *(LYH_time + LYH_delta for LYH_delta in (15, -15, 30, -30, 45, -45))])
        for LYH_place in LYH_choices:
            if LYH_place["id"] in LYH_used:
                continue
            LYH_price = LYH_place.get("price")
            if LYH_cap is not None and LYH_price is not None and LYH_price > LYH_cap:
                continue
            if LYH_kind == "food":
                LYH_start = LYH_food_times(LYH_place, LYH_times, LYH_day, LYH_slots, LYH_params)
            else:
                LYH_start = next((LYH_t for LYH_t in LYH_times
                                  if LYH_slot_fits(LYH_place, LYH_t, LYH_day, LYH_slots, LYH_params)), None)
            if LYH_start is not None:
                LYH_add_slot(LYH_slots, LYH_place, LYH_start)
                if (LYH_kind == "food" and LYH_hint and LYH_hint["id"] not in LYH_used
                        and (not LYH_area or LYH_city(LYH_area) == LYH_place_city(LYH_hint))
                        and LYH_open_status(LYH_hint, LYH_time, LYH_duration(LYH_hint)) is False):
                    LYH_slots[-1][3]["LYH_hours_change"] = {
                        "name": LYH_hint["name"], "time": LYH_clock(LYH_time),
                        "action": "move" if LYH_hint["id"] == LYH_place["id"] else "replace",
                    }
                LYH_used.add(LYH_place["id"])
                break


def LYH_describe_plan(LYH_plan, LYH_update_day_titles=True):
    LYH_cities = {}
    LYH_examples = []
    for LYH_day in LYH_plan["days"]:
        LYH_places = [LYH_item for LYH_item in LYH_day["activities"] if LYH_point(LYH_item)]
        LYH_day_cities = dict.fromkeys(filter(None, (
            LYH_place_city({**LYH_item, **(LYH_item.get("LYH_place_info") or {})}) for LYH_item in LYH_places
        )))
        LYH_cities.update(LYH_day_cities)
        if LYH_update_day_titles:
            LYH_day["title"] = "、".join(LYH_day_cities) or "自由活动"
        LYH_examples.extend(LYH_item["name"] for LYH_item in LYH_places)
    LYH_theme = LYH_THEMES.get(LYH_plan.get("plan_id"), "潮汕行程")
    LYH_plan["theme"] = LYH_theme
    LYH_plan["title"] = f"{'、'.join(LYH_cities) or '潮汕'}{len(LYH_plan['days'])}天 · {LYH_theme}"
    LYH_plan["summary"] = LYH_plan["title"] + ("。安排包括" + "、".join(list(dict.fromkeys(LYH_examples))[:4]) + "。" if LYH_examples else "。")


def LYH_describe_itinerary(LYH_plan):
    return LYH_describe_plan(LYH_plan, LYH_update_day_titles=True)


def LYH_refresh_plan_summary(LYH_plan):
    return LYH_describe_plan(LYH_plan, LYH_update_day_titles=False)


def LYH_preserve_untouched(LYH_plan, LYH_old_plan, LYH_draft_days, LYH_params):
    """整套微调后还原草案未涉及的日期和活动（保留原对象与锁定信息）。"""
    if not LYH_old_plan or not LYH_draft_days:
        return {}
    LYH_old_days = {LYH_day.get("day"): LYH_day for LYH_day in LYH_old_plan.get("days", [])
                    if isinstance(LYH_day, dict)}
    LYH_draft_days_by_num = {LYH_day.get("day"): LYH_day for LYH_day in LYH_draft_days
                             if isinstance(LYH_day, dict)}
    LYH_locks_by_day = {}
    for LYH_lock in LYH_old_plan.get("LYH_locked_activities") or []:
        LYH_locks_by_day.setdefault(LYH_lock.get("LYH_day"), []).append(LYH_lock)
    LYH_required = {LYH_normalize(LYH_name) for LYH_name in LYH_params.get("LYH_required") or [] if LYH_normalize(LYH_name)}
    for LYH_waypoint in LYH_params.get("user_waypoints") or []:
        if isinstance(LYH_waypoint, dict) and LYH_waypoint.get("name"):
            LYH_required.add(LYH_normalize(LYH_waypoint["name"]))
    LYH_preserved_titles = {}
    for LYH_day in LYH_plan.get("days", []):
        if not isinstance(LYH_day, dict):
            continue
        LYH_day_num = LYH_day.get("day")
        LYH_old_day = LYH_old_days.get(LYH_day_num)
        LYH_draft_day = LYH_draft_days_by_num.get(LYH_day_num)
        if not LYH_old_day or not LYH_draft_day:
            continue
        LYH_old_sig = [(LYH_normalize(LYH_item.get("name")), LYH_minutes(LYH_item.get("time")))
                       for LYH_item in LYH_old_day.get("activities", []) if isinstance(LYH_item, dict)]
        LYH_draft_sig = [(LYH_normalize(LYH_item.get("name")), LYH_minutes(LYH_item.get("time")))
                         for LYH_item in LYH_draft_day.get("activities", []) if isinstance(LYH_item, dict)]
        LYH_free_ok = not any(LYH_overlaps_free(LYH_item, LYH_day_num, LYH_params)
                              for LYH_item in LYH_old_day.get("activities", []) if isinstance(LYH_item, dict))
        LYH_locks_ok = all(any(
            LYH_minutes(LYH_item.get("time")) == LYH_minutes(LYH_lock.get("LYH_time"))
            and LYH_item.get("LYH_place_id") == LYH_lock.get("LYH_place_id")
            for LYH_item in LYH_old_day.get("activities", []) if isinstance(LYH_item, dict)
        ) for LYH_lock in LYH_locks_by_day.get(LYH_day_num, []))
        LYH_built_required = {LYH_normalize(LYH_item.get("name"))
                              for LYH_item in LYH_day.get("activities", [])
                              if LYH_normalize(LYH_item.get("name")) in LYH_required}
        LYH_old_required = {LYH_normalize(LYH_item.get("name"))
                            for LYH_item in LYH_old_day.get("activities", [])
                            if LYH_normalize(LYH_item.get("name")) in LYH_required}
        if LYH_old_sig == LYH_draft_sig and LYH_free_ok and LYH_locks_ok and LYH_built_required <= LYH_old_required:
            LYH_day.clear()
            LYH_day.update(deepcopy(LYH_old_day))
            if LYH_old_day.get("title"):
                LYH_preserved_titles[LYH_day_num] = LYH_old_day["title"]
            continue
        LYH_old_acts = [LYH_item for LYH_item in LYH_old_day.get("activities", []) if isinstance(LYH_item, dict)]
        for LYH_item in LYH_day.get("activities", []):
            if not isinstance(LYH_item, dict):
                continue
            for LYH_old_item in LYH_old_acts:
                if (LYH_normalize(LYH_item.get("name")) == LYH_normalize(LYH_old_item.get("name"))
                        and LYH_minutes(LYH_item.get("time")) == LYH_minutes(LYH_old_item.get("time"))):
                    LYH_merged = deepcopy(LYH_old_item)
                    LYH_item.clear()
                    LYH_item.update(LYH_merged)
                    break
    return LYH_preserved_titles


def LYH_finish_itinerary(LYH_plan, LYH_params):
    LYH_plan["LYH_catalogue_version"] = LYH_params.get("LYH_version")
    LYH_plan["LYH_requirements"] = {LYH_key: LYH_params[LYH_key] for LYH_key in LYH_REQUIREMENTS
                                    if LYH_params.get(LYH_key) is not None}
    LYH_plan["LYH_requirements"]["user_waypoints"] = LYH_params.get("user_waypoints") or []
    LYH_plan["LYH_timing_status"] = "站间时间按直线距离粗估，路况和节假日营业时间待核"
    LYH_check_dish_coverage(LYH_plan, LYH_params)
    LYH_apply_budget(LYH_plan, LYH_params)
    LYH_update_geometry(LYH_plan)


def LYH_build_itinerary(LYH_plan, LYH_params, LYH_old_plan=None):
    LYH_count = int(LYH_params.get("days") or 1)
    LYH_theme = LYH_plan.get("plan_id", "C")
    LYH_draft_days = deepcopy(LYH_plan.get("days") or [])
    LYH_slots = {LYH_day: [] for LYH_day in range(1, LYH_count + 1)}
    LYH_proposals, LYH_areas = LYH_collect_proposals(LYH_plan, LYH_params, LYH_count)
    LYH_required = LYH_required_places(LYH_params)
    LYH_used = set()
    LYH_locks = ((LYH_old_plan or {}).get("LYH_locked_activities") or
                 (LYH_params.get("LYH_locks") or {}).get(LYH_theme, []))
    LYH_old_days = {LYH_day.get("day"): LYH_day for LYH_day in (LYH_old_plan or {}).get("days", [])
                    if isinstance(LYH_day, dict)}
    for LYH_lock in LYH_locks:
        LYH_day = LYH_lock.get("LYH_day")
        LYH_record = LYH_params["LYH_places"].get(LYH_lock.get("LYH_place_id"))
        LYH_start = LYH_minutes(LYH_lock.get("LYH_time"))
        LYH_old_activity = next((LYH_item for LYH_item in (LYH_old_days.get(LYH_day) or {}).get("activities", [])
                                 if LYH_minutes(LYH_item.get("time")) == LYH_start
                                 and LYH_item.get("LYH_place_id") == LYH_lock.get("LYH_place_id")), None)
        LYH_lock_name = ((LYH_old_activity or {}).get("name") or (LYH_record or {}).get("name") or "锁定活动")
        if (not LYH_record or LYH_day not in LYH_slots or LYH_start is None
                or not LYH_slot_fits(LYH_record, LYH_start, LYH_day, LYH_slots[LYH_day], LYH_params, LYH_check_meals=False)):
            if LYH_old_plan:
                raise ValueError(
                    f"本次调整无法保留锁定活动「{LYH_lock_name}」（第 {LYH_day} 天 {LYH_lock.get('LYH_time')}），原方案已保留"
                )
            raise ValueError("已锁定活动与新日期或时段冲突，请先调整锁定条件")
        if LYH_old_activity and LYH_normalize(LYH_old_activity.get("name")) == LYH_normalize(LYH_record["name"]):
            LYH_add_slot(LYH_slots[LYH_day], LYH_record, LYH_start, LYH_old_activity)
        else:
            LYH_add_slot(LYH_slots[LYH_day], LYH_record, LYH_start)
        LYH_used.add(LYH_record["id"])
    LYH_reserve_required(LYH_required, LYH_proposals, LYH_areas, LYH_slots, LYH_params, LYH_used)
    for LYH_day in LYH_slots:
        LYH_areas[LYH_day] = LYH_params.get("LYH_region") or LYH_areas.get(LYH_day) or (
            "潮州" if LYH_theme == "B" else "汕头" if LYH_theme == "A" or LYH_day % 2 else "揭阳"
        )
    if LYH_old_plan is None:
        LYH_reserve_dishes(LYH_params, LYH_theme, LYH_areas, LYH_slots, LYH_used)
    for LYH_day, LYH_day_slots in LYH_slots.items():
        LYH_area = LYH_areas[LYH_day]
        LYH_fill_day(LYH_day_slots, LYH_day, LYH_area, LYH_theme, LYH_proposals[LYH_day], LYH_params, LYH_used,
                     LYH_fill_defaults=LYH_old_plan is None)
    if not LYH_used:
        raise ValueError("当前条件下没有可核对的路线地点" + ("，原方案已保留" if LYH_old_plan else ""))
    LYH_plan["days"] = [{"day": LYH_day, "activities": [LYH_entry[3] for LYH_entry in sorted(LYH_day_slots, key=lambda LYH_entry: LYH_entry[0])]}
                        for LYH_day, LYH_day_slots in LYH_slots.items()]
    LYH_preserved_titles = LYH_preserve_untouched(LYH_plan, LYH_old_plan, LYH_draft_days, LYH_params)
    LYH_describe_itinerary(LYH_plan)
    for LYH_day in LYH_plan["days"]:
        if LYH_day.get("day") in LYH_preserved_titles:
            LYH_day["title"] = LYH_preserved_titles[LYH_day["day"]]
    LYH_plan["transport"] = {}
    LYH_plan["tips"] = ["开放安排、票价和预约状态以景点及商家当天公告为准。"]
    LYH_plan["LYH_locked_activities"] = LYH_locks
    LYH_points = [(LYH_day.get("day"), LYH_point(LYH_item)) for LYH_day in LYH_plan["days"]
                  for LYH_item in LYH_day.get("activities", []) if LYH_point(LYH_item) and LYH_item.get("name")]
    LYH_select_hotel(LYH_plan, LYH_params, LYH_points)
    LYH_finish_itinerary(LYH_plan, LYH_params)
    if LYH_preserved_titles:
        LYH_refresh_plan_summary(LYH_plan)
    return LYH_plan


def LYH_preview_activity(LYH_plan, LYH_params, LYH_scope, LYH_request):
    LYH_result = deepcopy(LYH_plan)
    LYH_day = next((LYH_item for LYH_item in LYH_result.get("days", []) if LYH_item.get("day") == LYH_scope.get("day")), None)
    if not LYH_day:
        raise ValueError("找不到要调整的日期")
    LYH_activities = LYH_day["activities"]
    LYH_matches = [LYH_index for LYH_index, LYH_activity in enumerate(LYH_activities)
                   if LYH_activity.get("name") == LYH_scope.get("activity_name")]
    if len(LYH_matches) != 1:
        raise ValueError(f"第 {LYH_day['day']} 天找不到唯一的目标活动，请在行程中重新选择")
    LYH_index = LYH_matches[0]
    LYH_old = LYH_activities[LYH_index]
    LYH_kind = LYH_old.get("type")
    LYH_kinds = ("scenery", "culture") if LYH_kind in {"scenery", "culture"} else (LYH_kind,)
    LYH_record = LYH_find_place(LYH_old, LYH_params, LYH_kinds)
    LYH_required = LYH_required_places(LYH_params)
    LYH_required_names = {LYH_normalize(LYH_item["name"]) for LYH_item in LYH_required.values()}
    LYH_keep = LYH_normalize(LYH_old["name"]) in LYH_required_names
    LYH_start = LYH_minutes(LYH_old.get("time"))
    if LYH_start is None:
        raise ValueError(f"第 {LYH_day['day']} 天原活动没有有效开始时刻，请先调整整天")
    LYH_requested_time = re.search(r"\d{1,2}:\d{2}", LYH_request)
    LYH_time = LYH_minutes(LYH_requested_time[0]) if LYH_requested_time else LYH_start
    if LYH_time is None:
        raise ValueError(f"第 {LYH_day['day']} 天请输入有效的 24 小时制时间")
    if LYH_time == LYH_start and LYH_keep:
        raise ValueError(f"本次调整无法保留必去点{LYH_old['name']}（第 {LYH_day['day']} 天），原方案已保留")
    LYH_slots = [(LYH_minutes(LYH_item.get("time")), LYH_minutes(LYH_item.get("time")) + LYH_activity_duration(LYH_item),
                  LYH_point(LYH_item), LYH_item)
                 for LYH_i, LYH_item in enumerate(LYH_activities) if LYH_i != LYH_index
                 and LYH_item.get("type") != "rest" and LYH_minutes(LYH_item.get("time")) is not None]
    LYH_before = max((LYH_entry for LYH_entry in LYH_slots if LYH_entry[0] < LYH_time), default=None, key=lambda LYH_entry: LYH_entry[0])
    LYH_after = min((LYH_entry for LYH_entry in LYH_slots if LYH_entry[0] >= LYH_time), default=None, key=lambda LYH_entry: LYH_entry[0])
    LYH_area = LYH_params.get("LYH_region") or LYH_place_city({**LYH_old, **(LYH_old.get("LYH_place_info") or {})})
    LYH_dishes = LYH_dish_wishes(LYH_request) if LYH_kind == "food" else ()
    LYH_choices = LYH_rank_places(LYH_params, LYH_kinds, LYH_plan["plan_id"], LYH_area,
                                  LYH_before[2] if LYH_before else LYH_point(LYH_old), LYH_after[2] if LYH_after else None,
                                  LYH_limit=100, LYH_dishes=LYH_dishes)
    if LYH_requested_time and not any(LYH_word in LYH_request for LYH_word in ("换", "替换", "便宜")):
        LYH_choices = [LYH_record] if LYH_record else []
    else:
        LYH_used = {LYH_item.get("LYH_place_id") for LYH_entry in LYH_result["days"] for LYH_item in LYH_entry["activities"]}
        LYH_choices = [LYH_option for LYH_option in LYH_choices if LYH_option["id"] not in LYH_used
                       and LYH_normalize(LYH_option["name"]) != LYH_normalize(LYH_old["name"])]
    if LYH_params.get("LYH_cheaper"):
        LYH_old_price = LYH_price_hint(LYH_record) if LYH_record else None
        if LYH_old_price is None:
            raise ValueError(f"第 {LYH_day['day']} 天原活动没有可比价格，无法判断替换后是否更便宜")
        LYH_choices = [LYH_option for LYH_option in LYH_choices if LYH_price_hint(LYH_option) is not None
                       and LYH_price_hint(LYH_option) < LYH_old_price]
    LYH_existing_meal_time = LYH_kind == "food" and LYH_time == LYH_start
    LYH_available = [
        LYH_option for LYH_option in LYH_choices
        if LYH_slot_fits(LYH_option, LYH_time, LYH_day["day"], LYH_slots, LYH_params,
                         LYH_check_meals=not LYH_existing_meal_time)
    ]
    if not LYH_available:
        if LYH_dishes:
            raise ValueError(f"第 {LYH_day['day']} 天没有在所选用餐时段可安排的{'、'.join(LYH_dishes)}商家，原方案已保留")
        if LYH_keep:
            raise ValueError(f"本次调整无法保留必去点{LYH_old['name']}（第 {LYH_day['day']} 天，所选时间与营业时段或相邻行程冲突），原方案已保留")
        raise ValueError(f"第 {LYH_day['day']} 天当前时段没有能衔接相邻活动的候选地点，原方案已保留，请改时间或扩大调整范围")
    LYH_place = next((LYH_option for LYH_option in LYH_available
                      if LYH_open_status(LYH_option, LYH_time, LYH_duration(LYH_option)) is True), LYH_available[0])
    if LYH_keep and LYH_normalize(LYH_place["name"]) != LYH_normalize(LYH_old["name"]):
        raise ValueError(f"本次调整无法保留必去点{LYH_old['name']}（第 {LYH_day['day']} 天），原方案已保留")
    LYH_activities[LYH_index] = LYH_add_slot([], LYH_place, LYH_time)
    LYH_activities.sort(key=lambda LYH_item: LYH_minutes(LYH_item.get("time")) or 0)
    LYH_locks = [LYH_lock for LYH_lock in (LYH_result.get("LYH_locked_activities") or [])
                 if (LYH_lock.get("LYH_day"), LYH_lock.get("LYH_place_id")) != (LYH_day["day"], LYH_old.get("LYH_place_id"))]
    LYH_result["LYH_locked_activities"] = [*LYH_locks, {"LYH_day": LYH_day["day"], "LYH_time": LYH_clock(LYH_time), "LYH_place_id": LYH_place["id"]}]
    LYH_result.pop("enrichment", None)
    LYH_refresh_plan_summary(LYH_result)
    LYH_result["LYH_preview_summary"] = f"第 {LYH_day['day']} 天 {LYH_clock(LYH_start)} {LYH_old['name']} → {LYH_clock(LYH_time)} {LYH_place['name']}"
    LYH_finish_itinerary(LYH_result, LYH_params)
    LYH_result["LYH_requirements"] = deepcopy(LYH_plan.get("LYH_requirements") or LYH_result["LYH_requirements"])
    return LYH_result
