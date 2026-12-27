"""Publish a complete, authorised set of planning CSVs to the local catalogue."""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path


LYH_BATCH_FILES = {"food": "美食.csv", "scenery": "景点.csv", "hotel": "住宿.csv"}
LYH_DEFAULT_CATALOGUE = Path(__file__).with_name("LYH_places.sqlite3")


def LYH_catalogue_path():
    return Path(os.getenv("LYH_PLACES_DB") or LYH_DEFAULT_CATALOGUE).resolve()


def LYH_normalize(LYH_text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(LYH_text or "")).casefold())


def LYH_number(LYH_value):
    try:
        LYH_result = float(LYH_value)
        return LYH_result if math.isfinite(LYH_result) and LYH_result >= 0 else None
    except (TypeError, ValueError):
        return None


def LYH_point(LYH_item):
    LYH_lat = LYH_number(LYH_item.get("lat"))
    LYH_lng = LYH_number(LYH_item.get("lng"))
    if LYH_lat is not None and LYH_lng is not None and 22.7 <= LYH_lat <= 24.5 and 115.5 <= LYH_lng <= 117.4:
        return LYH_lat, LYH_lng
    return None


def LYH_source_key(LYH_name, LYH_lat, LYH_lng):
    return LYH_normalize(LYH_name), round(float(LYH_lat), 6), round(float(LYH_lng), 6)


def LYH_read_source(LYH_raw_folder):
    LYH_sources = {}
    if not LYH_raw_folder:
        return LYH_sources
    for LYH_file in sorted(LYH_raw_folder.glob("*.json")):
        LYH_document = json.loads(LYH_file.read_text(encoding="utf-8-sig"))
        for LYH_row in LYH_document.get("pois", []):
            LYH_location = str(LYH_row.get("location", "")).split(",")
            if len(LYH_location) != 2:
                continue
            LYH_point_value = LYH_point({"lat": LYH_location[1], "lng": LYH_location[0]})
            if not LYH_point_value or not LYH_row.get("name"):
                continue
            LYH_key = (LYH_file.name.split("_", 1)[0], *LYH_source_key(LYH_row["name"], *LYH_point_value))
            LYH_old = LYH_sources.get(LYH_key, {})
            LYH_biz = LYH_row.get("biz_ext")
            if isinstance(LYH_biz, dict):
                LYH_old.update({LYH_field: LYH_value for LYH_field, LYH_value in LYH_biz.items() if LYH_value})
            if isinstance(LYH_row.get("id"), str) and LYH_row["id"]:
                LYH_old["id"] = LYH_row["id"]
            LYH_sources[LYH_key] = LYH_old
    return LYH_sources


def LYH_publish_places(LYH_folder, LYH_destination, LYH_raw_folder=None):
    LYH_raw = LYH_read_source(LYH_raw_folder)
    LYH_records = {}
    LYH_counts = Counter()
    for LYH_kind, LYH_filename in LYH_BATCH_FILES.items():
        with (LYH_folder / LYH_filename).open(encoding="utf-8-sig", newline="") as LYH_file:
            LYH_reader = csv.DictReader(LYH_file)
            if not {"name", "lng", "lat", "district", "category", "coord_source", "coord_status"} <= set(LYH_reader.fieldnames or []):
                raise ValueError(f"{LYH_filename} 缺少规划数据列")
            for LYH_row in LYH_reader:
                LYH_counts[(LYH_kind, "read")] += 1
                LYH_position = LYH_point(LYH_row)
                if (not LYH_position or LYH_row["coord_status"] != "located_gcj02"
                        or LYH_row["coord_source"] != "GCJ-02" or not LYH_row["name"].strip()
                        or LYH_row.get("status") in {"closed", "withdrawn", "停业", "撤回"}):
                    LYH_counts[(LYH_kind, "excluded")] += 1
                    continue
                LYH_name = LYH_row["name"].strip()
                LYH_key = LYH_source_key(LYH_name, *LYH_position)
                LYH_original = LYH_raw.get((Path(LYH_filename).stem, *LYH_key), {})
                LYH_identity = LYH_row.get("source_id") or LYH_original.get("id") or "|".join(map(str, LYH_key))
                LYH_identifier = f"merchant:{LYH_kind}:" + hashlib.sha256(LYH_identity.encode()).hexdigest()[:24]
                LYH_price = LYH_number(LYH_original.get("cost"))
                LYH_price = LYH_price if LYH_price else None
                LYH_ticket = LYH_number(LYH_row.get("ticket_price"))
                LYH_tags = [LYH_tag.strip() for LYH_tag in (LYH_row.get("tags") or "").split("|") if LYH_tag.strip()]
                LYH_estimate = {"food": LYH_number(LYH_row.get("avg_cost")),
                                "scenery": LYH_ticket, "hotel": LYH_number(LYH_row.get("price_min"))}[LYH_kind]
                if LYH_kind == "scenery":
                    LYH_price = 0.0 if LYH_ticket == 0 and "免费" in LYH_tags else None
                LYH_hours = LYH_original.get("open_time") or LYH_original.get("opentime2")
                LYH_records[LYH_identifier] = {
                    "id": LYH_identifier, "name": LYH_name, "kind": LYH_kind,
                    "lat": LYH_position[0], "lng": LYH_position[1],
                    "district": LYH_row["district"], "category": LYH_row["category"], "tags": LYH_tags,
                    "source": "高德地点数据（比赛批次）", "updated": LYH_row.get("coord_updated_at"),
                    "rating": LYH_number(LYH_row.get("rating")), "hours": LYH_hours if isinstance(LYH_hours, str) else None,
                    "duration": LYH_number(LYH_row.get("duration_min")),
                    "price": LYH_price, "estimate": LYH_estimate if LYH_estimate else None,
                    "estimate_max": LYH_number(LYH_row.get("price_max")),
                    "reservation": "预约条件待核" if LYH_row.get("reservation_required") == "1" else None,
                }
    if any(not LYH_counts[(LYH_kind, "read")] for LYH_kind in LYH_BATCH_FILES):
        raise ValueError("完整发布要求三类文件均包含数据")
    LYH_serialized = [(LYH_id, LYH_record["kind"], json.dumps(LYH_record, ensure_ascii=False, sort_keys=True))
                      for LYH_id, LYH_record in sorted(LYH_records.items())]
    LYH_version = hashlib.sha256(json.dumps(LYH_serialized, ensure_ascii=False).encode()).hexdigest()[:16]
    LYH_destination.parent.mkdir(parents=True, exist_ok=True)
    LYH_fd, LYH_filename = tempfile.mkstemp(suffix=".sqlite3", dir=LYH_destination.parent)
    os.close(LYH_fd)
    LYH_temp = Path(LYH_filename)
    try:
        with closing(sqlite3.connect(LYH_temp)) as LYH_connection, LYH_connection:
            LYH_connection.execute("CREATE TABLE places (id TEXT PRIMARY KEY, kind TEXT, record TEXT, version TEXT)")
            LYH_connection.executemany("INSERT INTO places VALUES (?, ?, ?, ?)",
                                       [(LYH_id, LYH_kind, LYH_json, LYH_version)
                                        for LYH_id, LYH_kind, LYH_json in LYH_serialized])
        os.replace(LYH_temp, LYH_destination)
    finally:
        LYH_temp.unlink(missing_ok=True)
    return {"version": LYH_version, "read": sum(LYH_v for (LYH_kind, LYH_metric), LYH_v in LYH_counts.items() if LYH_metric == "read"),
            "published": dict(Counter(LYH_row["kind"] for LYH_row in LYH_records.values())),
            "excluded": {LYH_kind: LYH_counts[(LYH_kind, "excluded")] for LYH_kind in LYH_BATCH_FILES}}


def LYH_main():
    LYH_parser = argparse.ArgumentParser(description=__doc__)
    LYH_parser.add_argument("folder", type=Path)
    LYH_parser.add_argument("--raw-source", type=Path, help="高德原始响应，仅用于字段溯源")
    LYH_parser.add_argument("--output", type=Path, default=LYH_catalogue_path())
    LYH_arguments = LYH_parser.parse_args()
    print(json.dumps(LYH_publish_places(LYH_arguments.folder, LYH_arguments.output, LYH_arguments.raw_source),
                     ensure_ascii=False))


if __name__ == "__main__":
    LYH_main()
