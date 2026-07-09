"""
认证路由 — 注册/登录/验证码（占位实现，短信发送为 mock）。
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.user import User, SmsCode, LoginAttempt
from schemas.auth import (
    SendCodeRequest, RegisterRequest, LoginRequest,
    ResetPasswordRequest, AuthOut,
)
from utils.security import hash_password, verify_password, create_access_token, generate_sms_code, mask_phone
from utils.response import success
from utils.dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/send-code")
async def send_code(req: SendCodeRequest, db: AsyncSession = Depends(get_db)):
    """发送短信验证码。比赛阶段跳过真实 SMS，验证码固定 123456 或打印到日志。"""
    # 检查频率 — 60 秒内仅 1 次
    recent = (await db.execute(
        select(SmsCode).where(
            SmsCode.phone == req.phone,
            SmsCode.created_at > datetime.now(timezone.utc) - timedelta(seconds=60),
        )
    )).scalar()
    if recent:
        raise HTTPException(status_code=429, detail="请60秒后再试")

    # 生成验证码（比赛阶段固定 123456 方便调试）
    code = "123456"  # generate_sms_code()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

    sms = SmsCode(phone=req.phone, code=code, purpose=req.purpose, expires_at=expires_at)
    db.add(sms)
    await db.flush()

    print(f"[SMS] 手机号 {req.phone} 验证码: {code}")  # 开发阶段打印到控制台
    return success({"expire_seconds": 300}, "验证码已发送")


@router.post("/register")
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """手机号注册。"""
    # 校验手机号未注册
    existing = (await db.execute(select(User).where(User.phone == req.phone))).scalar()
    if existing:
        raise HTTPException(status_code=400, detail="手机号已注册")

    # 校验验证码
    sms = (await db.execute(
        select(SmsCode).where(
            SmsCode.phone == req.phone,
            SmsCode.code == req.code,
            SmsCode.purpose == "register",
            SmsCode.used == False,
            SmsCode.expires_at > datetime.now(timezone.utc),
        ).order_by(SmsCode.created_at.desc())
    )).scalar()
    if not sms:
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    sms.used = True

    user = User(
        phone=req.phone,
        password_hash=hash_password(req.password),
        nickname=req.nickname,
    )
    db.add(user)
    await db.flush()

    token = create_access_token({"user_id": user.id, "role": user.role})
    return success({
        "token": token,
        "user": {
            "id": user.id, "phone": mask_phone(user.phone),
            "nickname": user.nickname, "avatar_url": user.avatar_url,
            "persona_type": user.persona_type,
        }
    })


@router.post("/login")
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    """手机号 + 密码登录。"""
    # 检查锁定
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
    fail_count = (await db.execute(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.phone == req.phone,
            LoginAttempt.success == False,
            LoginAttempt.created_at > cutoff,
        )
    )).scalar()
    if fail_count and fail_count >= 5:
        raise HTTPException(status_code=429, detail="账号已临时锁定，请15分钟后再试")

    user = (await db.execute(select(User).where(User.phone == req.phone))).scalar()
    if not user or not verify_password(req.password, user.password_hash):
        db.add(LoginAttempt(phone=req.phone, success=False))
        await db.flush()
        raise HTTPException(status_code=401, detail="手机号或密码错误")

    db.add(LoginAttempt(phone=req.phone, success=True))
    token = create_access_token({"user_id": user.id, "role": user.role})
    return success({
        "token": token,
        "user": {
            "id": user.id, "phone": mask_phone(user.phone),
            "nickname": user.nickname, "avatar_url": user.avatar_url,
            "persona_type": user.persona_type,
        }
    })


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """忘记密码 — 验证短信验证码后重置密码。"""
    # 校验手机号已注册
    user = (await db.execute(select(User).where(User.phone == req.phone))).scalar()
    if not user:
        raise HTTPException(status_code=400, detail="该手机号未注册")

    # 校验验证码
    sms = (await db.execute(
        select(SmsCode).where(
            SmsCode.phone == req.phone,
            SmsCode.code == req.code,
            SmsCode.purpose == "reset_password",
            SmsCode.used == False,
            SmsCode.expires_at > datetime.now(timezone.utc),
        ).order_by(SmsCode.created_at.desc())
    )).scalar()
    if not sms:
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    sms.used = True

    # 更新密码
    user.password_hash = hash_password(req.new_password)
    await db.flush()

    return success(message="密码重置成功")


@router.post("/logout")
async def logout(current_user=Depends(get_current_user)):
    """登出 — 客户端删除 JWT token 即可。服务端标记完成。"""
    return success(message="已登出")

