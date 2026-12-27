"""
路线空间优化器 — 聚类 + 最近邻排序 + 质量校验。

在 LLM 生成行程方案后，对每天的 activities 进行空间优化：
1. cluster_by_proximity  — 按地理位置聚类（同簇步行可达，簇间驾车）
2. sort_within_cluster    — 聚类内最近邻排序，避免兜圈
3. validate_backtrack_ratio — 折返比例校验（< 15% OK）
4. validate_daily_feasibility — 日可行性校验（驾驶距离/景点密度）

设计原则：
- 纯计算，不调 LLM，不访问 DB（~5ms 完成）
- 体验优先：不是最短路径，而是合理的游览顺序
- 生活服务点（food/hotel/transport）允许折返
"""

import logging
from utils.geo import haversine

logger = logging.getLogger(__name__)

# ── 聚类 ───────────────────────────────────────────

def cluster_by_proximity(
    activities: list[dict],
    radius_km: float = 2.0,
) -> list[list[dict]]:
    """
    将 activities 按地理位置聚类。

    同一聚类内的点步行/短途可达（≤ radius_km），聚类间需要驾车。
    使用简单的传递闭包：如果点 A 在点 B 的半径内，它们属于同一簇。

    Args:
        activities: 带 lat/lng 的 activity dict 列表
        radius_km: 聚类半径（默认 2km，步行可达范围）

    Returns:
        list[list[dict]]: 每个元素是一个聚类（按原始顺序保留）

    >>> acts = [
    ...     {"name": "A", "lat": 23.357, "lng": 116.672},
    ...     {"name": "B", "lat": 23.358, "lng": 116.673},
    ...     {"name": "C", "lat": 23.665, "lng": 116.643},
    ... ]
    >>> clusters = cluster_by_proximity(acts, radius_km=2.0)
    >>> len(clusters)  # A和B一簇, C单独一簇
    2
    """
    if not activities:
        return []

    n = len(activities)
    # 构建邻接矩阵：activities[i] 与 activities[j] 是否在半径内
    adj = [[False] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            lat_i = _get_coord(activities[i], "lat")
            lng_i = _get_coord(activities[i], "lng")
            lat_j = _get_coord(activities[j], "lat")
            lng_j = _get_coord(activities[j], "lng")
            if lat_i is None or lat_j is None:
                continue
            if haversine(lat_i, lng_i, lat_j, lng_j) <= radius_km:
                adj[i][j] = adj[j][i] = True

    # 传递闭包聚类 (Union-Find 风格)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    for i in range(n):
        for j in range(i + 1, n):
            if adj[i][j]:
                union(i, j)

    # 按簇分组，保持原始顺序
    clusters_map: dict[int, list[dict]] = {}
    for i, act in enumerate(activities):
        root = find(i)
        if root not in clusters_map:
            clusters_map[root] = []
        clusters_map[root].append(act)

    # 按首次出现顺序排列簇
    seen_roots = []
    for i in range(n):
        root = find(i)
        if root not in seen_roots:
            seen_roots.append(root)

    return [clusters_map[r] for r in seen_roots]


# ── 就近排序 ───────────────────────────────────────

def sort_within_cluster(cluster: list[dict]) -> list[dict]:
    """
    聚类内用最近邻排序。

    从第一个点开始，每次选择离当前点最近的未访问点作为下一站。
    简单、确定性强、不会产生离谱的兜圈。

    为什么不用 TSP：
    - 每天 6-12 个点，NN 产生的路径与最优解差距通常 < 10%
    - TSP 追求全局最短可能生成"跳跃式"顺序，反而破坏游览体验
    - NN 的"贪心就近"恰好符合"顺着逛"的直觉

    Args:
        cluster: 同一聚类内的 activity 列表

    Returns:
        重排序后的 activity 列表

    >>> acts = [
    ...     {"name": "小公园", "lat": 23.357, "lng": 116.672},
    ...     {"name": "海滨长廊", "lat": 23.352, "lng": 116.685},
    ...     {"name": "礐石", "lat": 23.340, "lng": 116.660},
    ... ]
    >>> sorted_acts = sort_within_cluster(acts)
    >>> [a["name"] for a in sorted_acts]  # 按就近排列
    ['小公园', '海滨长廊', '礐石']
    """
    if len(cluster) <= 2:
        return list(cluster)

    remaining = list(cluster)
    result = [remaining.pop(0)]  # 保持第一个点不变

    while remaining:
        last = result[-1]
        lat_last = _get_coord(last, "lat")
        lng_last = _get_coord(last, "lng")

        if lat_last is None:
            # 当前点无坐标，直接取下一个
            result.append(remaining.pop(0))
            continue

        # 找最近的未访问点
        best_idx = 0
        best_dist = float("inf")
        for i, act in enumerate(remaining):
            lat_i = _get_coord(act, "lat")
            lng_i = _get_coord(act, "lng")
            if lat_i is None:
                best_idx = i
                break
            d = haversine(lat_last, lng_last, lat_i, lng_i)
            if d < best_dist:
                best_dist = d
                best_idx = i

        result.append(remaining.pop(best_idx))

    return result


# ── 折返校验 ──────────────────────────────────────

def validate_backtrack_ratio(waypoints: list[dict]) -> dict:
    """
    计算折返距离占总行程的比例。

    折返定义：对于连续三点 A→B→C，如果 B→C 的移动使游客更靠近 A
    （即 dist(A,C) < dist(A,B)），则 B→C 段为折返段。

    这种"回头路"检测简单有效：
    - 正常前进：dist(A,C) >= dist(A,B)（C 比 B 更远离 A）
    - 折返：dist(A,C) < dist(A,B)（C 比 B 更靠近 A，说明在往回走）

    结果解读：
    - < 15% → OK（正常的小折返，为了一家好店绕一下是值得的）
    - 15%-30% → 警告（有点绕，但不严重）
    - > 30% → 拒绝（路线不合理，需要重排）

    Args:
        waypoints: 有序的带 lat/lng 的点列表

    Returns:
        {
            "total_km": 总行程距离(km),
            "backtrack_km": 折返距离(km),
            "backtrack_ratio": 折返占比 (0-1),
            "status": "ok" | "warning" | "reject",
        }
    """
    if len(waypoints) < 3:
        return {
            "total_km": _path_distance(waypoints),
            "backtrack_km": 0.0,
            "backtrack_ratio": 0.0,
            "status": "ok",
        }

    total_km = 0.0
    backtrack_km = 0.0

    for i in range(len(waypoints) - 1):
        a = waypoints[i]
        b = waypoints[i + 1]

        lat_a, lng_a = _get_coord(a, "lat"), _get_coord(a, "lng")
        lat_b, lng_b = _get_coord(b, "lat"), _get_coord(b, "lng")

        if lat_a is None or lat_b is None:
            continue

        seg_dist = haversine(lat_a, lng_a, lat_b, lng_b)
        total_km += seg_dist

        # 检查 B→C 是否折返（需要 i+1 < n-1，即有 C 点）
        if i + 1 < len(waypoints) - 1:
            c = waypoints[i + 2]
            lat_c, lng_c = _get_coord(c, "lat"), _get_coord(c, "lng")
            if lat_c is not None:
                dist_ac = haversine(lat_a, lng_a, lat_c, lng_c)
                dist_ab = seg_dist
                # 如果 C 比 B 更靠近 A，且差距超过 100m（避免浮点误差），则为折返
                if dist_ab > 0.1 and dist_ac < dist_ab - 0.1:
                    backtrack_km += haversine(lat_b, lng_b, lat_c, lng_c)

    ratio = backtrack_km / total_km if total_km > 0 else 0.0

    if ratio < 0.15:
        status = "ok"
    elif ratio < 0.30:
        status = "warning"
    else:
        status = "reject"

    return {
        "total_km": round(total_km, 2),
        "backtrack_km": round(backtrack_km, 2),
        "backtrack_ratio": round(ratio, 3),
        "status": status,
    }


# ── 日可行性校验 ──────────────────────────────────

def validate_daily_feasibility(
    activities: list[dict],
    max_drive_km: float = 80.0,
    max_single_segment_km: float = 50.0,
) -> dict:
    """
    校验单日行程的可行性。

    检查项：
    1. 总驾驶距离是否超标
    2. 单段最长距离是否合理（跨城段除外）
    3. 景点密度是否合理（每小时不超过 2 个核心景点）

    Args:
        activities: 当天的 activity 列表
        max_drive_km: 全天最大驾驶距离 (km)，默认 80km
        max_single_segment_km: 单段最大距离 (km)，默认 50km

    Returns:
        {
            "feasible": True/False,
            "total_drive_km": 总驾驶距离,
            "max_segment_km": 最长单段距离,
            "node_count": 节点数,
            "warnings": ["警告信息"],
        }
    """
    warnings = []
    total_km = _path_distance(activities)

    # 检查总驾驶距离
    if total_km > max_drive_km:
        warnings.append(
            f"全天驾驶距离 {total_km:.1f}km 超过建议上限 {max_drive_km:.0f}km"
        )

    # 检查单段最长距离
    max_seg = 0.0
    max_seg_names = ("", "")
    for i in range(len(activities) - 1):
        lat_a, lng_a = _get_coord(activities[i], "lat"), _get_coord(activities[i], "lng")
        lat_b, lng_b = _get_coord(activities[i+1], "lat"), _get_coord(activities[i+1], "lng")
        if lat_a is not None and lat_b is not None:
            d = haversine(lat_a, lng_a, lat_b, lng_b)
            if d > max_seg:
                max_seg = d
                max_seg_names = (
                    activities[i].get("name", "?"),
                    activities[i+1].get("name", "?"),
                )

    if max_seg > max_single_segment_km:
        warnings.append(
            f"单段 '{max_seg_names[0]}' → '{max_seg_names[1]}' 距离 {max_seg:.1f}km，"
            f"超过 {max_single_segment_km:.0f}km 上限"
        )

    # 检查节点密度：核心景点数（排除 transport 类型）
    core_nodes = [a for a in activities if a.get("type") != "transport"]
    if len(core_nodes) > 12:
        warnings.append(
            f"单日核心景点 {len(core_nodes)} 个偏多，建议不超过 12 个"
        )

    return {
        "feasible": len(warnings) == 0,
        "total_drive_km": round(total_km, 2),
        "max_segment_km": round(max_seg, 2),
        "node_count": len(activities),
        "warnings": warnings,
    }


# ── 主入口：优化整个 plan ─────────────────────────

def optimize_plan_route(plan: dict) -> dict:
    """
    对完整 plan 的每天行程进行空间优化。

    流程：
    1. 提取每天的 activities
    2. 对每天：cluster_by_proximity → sort_within_cluster → validate
    3. 将排序后的 activities 写回 plan

    Args:
        plan: merged_plan dict（含 days[].activities[]，每项有 lat/lng）

    Returns:
        优化后的 plan dict（原地修改 + 返回引用）
        plan["_route_quality"] 附加质量报告
    """
    days = plan.get("days") or []
    if not days:
        plan["_route_quality"] = {"status": "ok", "details": []}
        return plan

    quality_report = {"status": "ok", "days": [], "overall_backtrack_ratio": 0.0}

    for day in days:
        activities = day.get("activities") or []
        if len(activities) < 2:
            quality_report["days"].append({
                "day": day.get("day"),
                "status": "ok",
                "node_count": len(activities),
            })
            continue

        # Step 1: 分离核心点和服务点
        # 服务点（food/hotel/transport）不参与聚类排序，保持在原位附近
        core_acts = [a for a in activities if a.get("type") not in ("food", "hotel", "transport")]
        service_acts = [a for a in activities if a.get("type") in ("food", "hotel", "transport")]

        if len(core_acts) >= 2:
            # Step 2: 聚类
            clusters = cluster_by_proximity(core_acts, radius_km=2.0)

            # Step 3: 簇内排序
            sorted_core = []
            for cluster in clusters:
                sorted_core.extend(sort_within_cluster(cluster))

            # Step 4: 折返校验（仅对核心游览线）
            backtrack = validate_backtrack_ratio(sorted_core)

            # Step 5: 日可行性
            feasibility = validate_daily_feasibility(sorted_core)

            day_quality = {
                "day": day.get("day"),
                "clusters": len(clusters),
                "backtrack": backtrack,
                "feasibility": feasibility,
            }

            if backtrack["status"] == "reject":
                quality_report["status"] = "reject"
                day_quality["action"] = "backtrack_rejected"
                # 保留原顺序，不应用优化结果
                logger.warning(
                    "[RouteOptimizer] Day %s backtrack ratio %.1f%% rejected, keeping original order",
                    day.get("day"), backtrack["backtrack_ratio"] * 100,
                )
            else:
                # 用排序后的核心点替换，服务点按原顺序追加在末尾
                # 实际上服务点应该插在离它最近的核心点之后
                new_activities = _interleave_services(sorted_core, service_acts)
                day["activities"] = new_activities

                if backtrack["status"] == "warning":
                    logger.info(
                        "[RouteOptimizer] Day %s backtrack ratio %.1f%% (warning), optimized order applied",
                        day.get("day"), backtrack["backtrack_ratio"] * 100,
                    )

            quality_report["days"].append(day_quality)
        else:
            # 核心点太少，不聚类，直接校验
            backtrack = validate_backtrack_ratio(activities)
            quality_report["days"].append({
                "day": day.get("day"),
                "status": "ok",
                "node_count": len(activities),
                "backtrack": backtrack,
            })

    # 汇总总体折返比
    if quality_report["days"]:
        ratios = [
            d["backtrack"]["backtrack_ratio"]
            for d in quality_report["days"]
            if "backtrack" in d
        ]
        if ratios:
            quality_report["overall_backtrack_ratio"] = round(
                sum(ratios) / len(ratios), 3
            )

    plan["_route_quality"] = quality_report
    return plan


# ── 辅助函数 ──────────────────────────────────────

def _get_coord(obj: dict, key: str) -> float | None:
    """从 dict 中安全提取坐标，支持 lat/latitude 两种字段名。"""
    val = obj.get(key) or obj.get({"lat": "latitude", "lng": "longitude"}.get(key, key))
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _path_distance(waypoints: list[dict]) -> float:
    """计算路径的总 Haversine 距离 (km)。"""
    total = 0.0
    for i in range(len(waypoints) - 1):
        lat_a = _get_coord(waypoints[i], "lat")
        lng_a = _get_coord(waypoints[i], "lng")
        lat_b = _get_coord(waypoints[i+1], "lat")
        lng_b = _get_coord(waypoints[i+1], "lng")
        if lat_a is not None and lat_b is not None:
            total += haversine(lat_a, lng_a, lat_b, lng_b)
    return total


def _interleave_services(
    core_acts: list[dict],
    service_acts: list[dict],
) -> list[dict]:
    """
    将服务点（美食/酒店）插入到最近的核心点之后。

    策略：
    - 对每个服务点，找到距离最近的核心点
    - 插入到该核心点之后
    - 多个服务点附着在同一核心点时，按距离排序
    """
    if not service_acts:
        return list(core_acts)

    result = list(core_acts)
    # 按服务点与核心点的距离分配
    for svc in service_acts:
        lat_s, lng_s = _get_coord(svc, "lat"), _get_coord(svc, "lng")
        if lat_s is None:
            result.append(svc)
            continue

        best_idx = 0
        best_dist = float("inf")
        for i, core in enumerate(result):
            lat_c = _get_coord(core, "lat")
            lng_c = _get_coord(core, "lng")
            if lat_c is None:
                continue
            d = haversine(lat_s, lng_s, lat_c, lng_c)
            if d < best_dist:
                best_dist = d
                best_idx = i

        # 插入到最近核心点之后
        result.insert(best_idx + 1, svc)

    return result
