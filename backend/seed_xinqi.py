"""
新溪街道特色点位种子数据。
幂等：已存在同名点位则跳过。
运行方式: cd backend && python seed_xinqi.py
"""
import asyncio
import json
from pathlib import Path
from sqlalchemy import text
from database import async_session_factory


SPOTS = [
    {
        "name": "星旅居",
        "category": "乡村旅游",
        "description_key": "一、上三合星旅居",
        "image_url": "/uploads/images/xinqi/星旅居/01.jpg",
        "address": "汕头市龙湖区新溪街道上三合村",
        "sort_order": 1,
    },
    {
        "name": "星旅庄园",
        "category": "农旅综合体",
        "description_key": "二、星旅庄园",
        "image_url": "/uploads/images/xinqi/星旅庄园/01.jpg",
        "address": "汕头市龙湖区新溪街道",
        "sort_order": 2,
    },
    {
        "name": "北中种养农民专业合作社",
        "category": "农业合作社",
        "description_key": "三、北中种养农民专业合作社",
        "image_url": "/uploads/images/xinqi/北中种养农民专业合作社/01.jpg",
        "address": "汕头市龙湖区新溪街道北中村",
        "sort_order": 3,
    },
    {
        "name": "新溪文化中心",
        "category": "文化中心",
        "description_key": "四、新溪文化中心",
        "image_url": "/uploads/images/xinqi/新溪文化中心/01.jpg",
        "address": "汕头市龙湖区新溪街道",
        "sort_order": 4,
    },
    {
        "name": "星希里",
        "category": "餐饮休闲",
        "description_key": "五、星希里",
        "image_url": "/uploads/images/xinqi/星希里/01.jpg",
        "address": "汕头市龙湖区新溪街道远东工业园",
        "sort_order": 5,
    },
]


async def seed_xinqi():
    # 读取描述文件
    desc_path = Path(__file__).parent.parent / "data" / "xinqi_descriptions.json"
    with open(desc_path, "r", encoding="utf-8") as f:
        descriptions = json.load(f)

    inserted = 0
    skipped = 0

    async with async_session_factory() as db:
        for spot in SPOTS:
            # 幂等检查
            result = await db.execute(
                text("SELECT COUNT(*) FROM xinqi_spots WHERE name = :name"),
                {"name": spot["name"]},
            )
            if result.scalar() > 0:
                print(f"  [SKIP] {spot['name']} (already exists)")
                skipped += 1
                continue

            desc = descriptions.get(spot["description_key"], "")

            await db.execute(
                text(
                    "INSERT INTO xinqi_spots (name, category, description, image_url, address, sort_order, view_count) "
                    "VALUES (:name, :category, :description, :image_url, :address, :sort_order, :view_count)"
                ),
                {
                    "name": spot["name"],
                    "category": spot["category"],
                    "description": desc,
                    "image_url": spot["image_url"],
                    "address": spot["address"],
                    "sort_order": spot["sort_order"],
                    "view_count": 0,
                },
            )
            print(f"  [OK] {spot['name']}")
            inserted += 1

        await db.commit()

    print(f"\nSeed xinqi_spots: {inserted} inserted, {skipped} skipped")
    return inserted


if __name__ == "__main__":
    asyncio.run(seed_xinqi())
