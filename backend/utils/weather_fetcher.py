"""
气象数据拉取 — 和风天气 API + SMS 清理定时任务。
"""
import logging
import random
import httpx
from datetime import datetime, timedelta
from sqlalchemy import text

from config import get_settings
from database import async_session_factory

logger = logging.getLogger(__name__)


# === 气象数据拉取（和风天气 API）===
QWEATHER_BASE = "https://devapi.qweather.com/v7"

# 潮汕四市 城市 ID（和风天气）
CITY_IDS = {
    "汕头": "101280501",
    "潮州": "101280801",
    "揭阳": "101281101",
    "汕尾": "101281301",
}

WEATHER_DESC_MAP = {
    "100": "晴", "101": "多云", "102": "少云", "103": "晴间多云",
    "104": "阴", "300": "阵雨", "301": "强阵雨", "302": "雷阵雨",
    "303": "强雷阵雨", "304": "雷阵雨伴有冰雹", "305": "小雨", "306": "中雨",
    "307": "大雨", "308": "暴雨", "309": "大暴雨", "310": "特大暴雨",
    "400": "小雪", "401": "中雪", "402": "大雪", "500": "雾", "501": "雾霾",
}


async def fetch_weather_data():
    """
    从和风天气 API 拉取潮汕四市实时气象数据，写入 weather_records 表。
    如果 API Key 未配置，使用模拟数据。
    """
    settings = get_settings()
    api_key = settings.QWEATHER_API_KEY

    async with async_session_factory() as db:
        record_time = datetime.now().replace(minute=0, second=0, microsecond=0)

        # 方案 A：有 API Key → 真实拉取
        if api_key and api_key != "your_key_here":
            await _fetch_real_weather(db, record_time, api_key)
        else:
            # 方案 B：无 API Key → 模拟数据（演示用）
            await _generate_mock_weather(db, record_time)

        # 清理 7 天前的旧气象数据
        cutoff = record_time - timedelta(days=7)
        await db.execute(
            text("DELETE FROM weather_records WHERE record_time < :cutoff"),
            {"cutoff": cutoff},
        )

        await db.commit()


async def _fetch_real_weather(db, record_time: datetime, api_key: str):
    """调用和风天气实时 API。"""
    async with httpx.AsyncClient(timeout=10) as client:
        for region, city_id in CITY_IDS.items():
            try:
                resp = await client.get(
                    f"{QWEATHER_BASE}/weather/now",
                    params={"location": city_id, "key": api_key},
                )
                data = resp.json()
                if data.get("code") == "200":
                    now = data["now"]
                    await db.execute(
                        text(
                            "INSERT INTO weather_records (region, temperature, humidity, weather_desc, wind_level, record_time) "
                            "VALUES (:region, :temp, :humidity, :desc, :wind, :time)"
                        ),
                        {
                            "region": region,
                            "temp": float(now.get("temp", 25)),
                            "humidity": int(now.get("humidity", 70)),
                            "desc": WEATHER_DESC_MAP.get(now.get("icon", "100"), now.get("text", "多云")),
                            "wind": int(now.get("windScale", 2)),
                            "time": record_time,
                        },
                    )
                else:
                    # API 报错 → 该城市用模拟数据
                    await _insert_mock_weather_row(db, region, record_time)
            except Exception:
                await _insert_mock_weather_row(db, region, record_time)


async def _generate_mock_weather(db, record_time: datetime):
    """为所有四市填充 24 小时模拟气象数据。"""
    for region in CITY_IDS:
        for hour_offset in range(24):
            t = record_time - timedelta(hours=hour_offset)
            await _insert_mock_weather_row(db, region, t)


async def _insert_mock_weather_row(db, region: str, record_time: datetime):
    """插入一条模拟气象数据。"""
    base_temp = {"汕头": 29, "潮州": 28, "揭阳": 28, "汕尾": 30}.get(region, 28)
    # 凌晨温度低，午后高
    hour = record_time.hour
    temp_variation = -3 if hour < 6 else (2 if 12 <= hour <= 15 else 0)
    temp = round(base_temp + temp_variation + random.uniform(-1.5, 1.5), 1)
    humidity = random.randint(55, 90)
    weather_desc = random.choice(
        ["晴", "晴", "晴", "多云", "多云", "多云", "阴", "小雨"]
    )
    wind_level = random.randint(0, 4)
    await db.execute(
        text(
            "INSERT INTO weather_records (region, temperature, humidity, weather_desc, wind_level, record_time) "
            "VALUES (:region, :temp, :humidity, :desc, :wind, :time)"
        ),
        {
            "region": region,
            "temp": temp,
            "humidity": humidity,
            "desc": weather_desc,
            "wind": wind_level,
            "time": record_time,
        },
    )


# === SMS 验证码清理 ===

async def cleanup_expired_sms():
    """清理过期的短信验证码记录（保留最近 1 小时）。"""
    async with async_session_factory() as db:
        cutoff = datetime.now() - timedelta(hours=1)
        await db.execute(
            text("DELETE FROM sms_codes WHERE expires_at < :cutoff"),
            {"cutoff": cutoff},
        )
        # 也清理旧的登录尝试记录
        await db.execute(
            text("DELETE FROM login_attempts WHERE created_at < :cutoff"),
            {"cutoff": cutoff},
        )
        await db.commit()


# === 定时任务注册辅助 ===

def register_scheduler_jobs(scheduler):
    """向 APScheduler 注册所有定时任务。"""
    try:
        # 每小时拉取气象数据
        scheduler.add_job(
            fetch_weather_data,
            "interval",
            hours=1,
            id="fetch_weather",
            replace_existing=True,
        )
        # 每小时清理过期 SMS 和登录尝试记录
        scheduler.add_job(
            cleanup_expired_sms,
            "interval",
            hours=1,
            id="cleanup_sms",
            replace_existing=True,
        )
        logger.info("[Scheduler] 定时任务注册完成: 气象拉取 + SMS清理")
    except Exception as e:
        logger.error("[Scheduler] 定时任务注册失败: %s", e)
