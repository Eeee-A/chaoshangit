"""短时合并同一账号同一份已存行程的驾车请求。只在当前进程内存保留。"""
import asyncio
import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.trip import TripPlan
from models.user import User
from utils.dependencies import get_current_user

LYH_router = APIRouter()
LYH_coord = tuple[Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]]


class LYH_Road(BaseModel):
    path: list[LYH_coord] = Field(min_length=2, max_length=10000)
    meters: int = Field(gt=0, le=3000000)
    seconds: int = Field(gt=0, le=604800)


class LYH_Ask(BaseModel):
    draft: int = Field(gt=0)
    key: str = Field(pattern=r"^[0-9a-f]{64}$")
    page: str = Field(pattern=r"^[0-9a-f-]{36}$")
    lease: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    road: LYH_Road | None = None


@dataclass
class LYH_Entry:
    owner: str
    lease: str
    future: asyncio.Future
    timer: asyncio.TimerHandle | None = None


LYH_entries: dict[tuple, LYH_Entry] = {}


def LYH_expire(LYH_key, LYH_entry):
    if LYH_entries.get(LYH_key) is not LYH_entry:
        return
    LYH_entries.pop(LYH_key)
    LYH_entry.timer.cancel()
    if not LYH_entry.future.done():
        LYH_entry.future.set_result(None)


async def LYH_exchange(LYH_account, LYH_ask):
    LYH_key = (LYH_account, LYH_ask.draft, LYH_ask.key)
    LYH_entry = LYH_entries.get(LYH_key)
    LYH_loop = asyncio.get_running_loop()
    if LYH_ask.lease:
        if (not LYH_entry or LYH_entry.owner != LYH_ask.page or LYH_entry.future.done()
                or not secrets.compare_digest(LYH_entry.lease, LYH_ask.lease)):
            return {"mode": "ignored"}
        if not LYH_ask.road:
            LYH_expire(LYH_key, LYH_entry)
        else:
            LYH_entry.future.set_result(LYH_ask.road)
            LYH_entry.timer.cancel()
            LYH_entry.timer = LYH_loop.call_later(3, LYH_expire, LYH_key, LYH_entry)
        return {"mode": "received"}
    if LYH_entry and LYH_entry.owner == LYH_ask.page:
        return {"mode": "direct"}
    if LYH_entry:
        # 单个等待者取消时不能使其他等待者失败。
        LYH_result = await asyncio.shield(LYH_entry.future)
        return {"mode": "shared", "road": LYH_result} if LYH_result else {"mode": "direct"}
    if len(LYH_entries) >= 256 or sum(LYH_k[0] == LYH_account for LYH_k in LYH_entries) >= 24:
        return {"mode": "direct"}
    LYH_entry = LYH_Entry(LYH_ask.page, secrets.token_hex(16), LYH_loop.create_future())
    LYH_entries[LYH_key] = LYH_entry
    LYH_entry.timer = LYH_loop.call_later(5, LYH_expire, LYH_key, LYH_entry)
    return {"mode": "lead", "lease": LYH_entry.lease}


@LYH_router.post("/road-window")
async def LYH_window(LYH_ask: LYH_Ask, LYH_response: Response,
                     LYH_user: User = Depends(get_current_user), LYH_db: AsyncSession = Depends(get_db)):
    LYH_response.headers["Cache-Control"] = "no-store"
    LYH_account = (LYH_user.id, LYH_user.token_version)
    LYH_owned = await LYH_db.scalar(select(TripPlan.id).where(
        TripPlan.id == LYH_ask.draft, TripPlan.user_id == LYH_user.id))
    # 进入等待前归还连接，避免查询慢时阻塞其他页面。
    await LYH_db.close()
    if not LYH_owned:
        return {"mode": "direct"}
    return await LYH_exchange(LYH_account, LYH_ask)
