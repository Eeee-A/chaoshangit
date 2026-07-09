"""
认证业务逻辑 — 注册/登录/验证码/密码重置。
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User, SmsCode, LoginAttempt
from utils.security import (
    hash_password, verify_password,
    create_access_token, generate_sms_code, mask_phone,
)


# --- 验证码 ---

async def send_sms_code(
    db: AsyncSession, phone: str, purpose: str = "register",
) -> tuple[str, int]:
    """发送短信验证码。比赛阶段固定 123456，返回 (code, expire_seconds)。"""
    # 频率检查 — 60 秒内仅 1 次
    recent = (await db.execute(
        select(SmsCode).where(
            SmsCode.phone == phone,
            SmsCode.created_at > datetime.now(timezone.utc) - timedelta(seconds=60),
        )
    )).scalar()
    if recent:
        raise ValueError("请60秒后再试")

    code = "123456"  # generate_sms_code() — 比赛阶段固定
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

    sms = SmsCode(phone=phone, code=code, purpose=purpose, expires_at=expires_at)
    db.add(sms)
    await db.flush()

    print(f"[SMS] 手机号 {phone} 验证码: {code}")
    return code, 300


async def verify_sms_code(
    db: AsyncSession, phone: str, code: str, purpose: str,
) -> SmsCode:
    """校验验证码并标记已使用。不合法时 raise ValueError。"""
    sms = (await db.execute(
        select(SmsCode).where(
            SmsCode.phone == phone,
            SmsCode.code == code,
            SmsCode.purpose == purpose,
            SmsCode.used == False,
            SmsCode.expires_at > datetime.now(timezone.utc),
        ).order_by(SmsCode.created_at.desc())
    )).scalar()
    if not sms:
        raise ValueError("验证码错误或已过期")
    sms.used = True
    return sms


# --- 用户注册/登录 ---

async def register_user(
    db: AsyncSession,
    phone: str, code: str, password: str, nickname: str,
) -> tuple[User, str]:
    """注册新用户。返回 (user, jwt_token)。"""
    # 检查手机号
    existing = (await db.execute(
        select(User).where(User.phone == phone)
    )).scalar()
    if existing:
        raise ValueError("手机号已注册")

    await verify_sms_code(db, phone, code, purpose="register")

    user = User(
        phone=phone,
        password_hash=hash_password(password),
        nickname=nickname or f"用户{phone[-4:]}",
    )
    db.add(user)
    await db.flush()

    token = create_access_token({"user_id": user.id, "role": user.role})
    return user, token


async def login_user(
    db: AsyncSession, phone: str, password: str, client_ip: str = "",
) -> tuple[User, str]:
    """登录。检查锁定、校验密码、记录登录尝试。返回 (user, jwt_token)。"""
    # 检查锁定
    fifteen_min_ago = datetime.now(timezone.utc) - timedelta(minutes=15)
    failed_count = (await db.execute(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.phone == phone,
            LoginAttempt.success == False,
            LoginAttempt.created_at > fifteen_min_ago,
        )
    )).scalar()
    if failed_count and failed_count >= 5:
        raise PermissionError("账号已临时锁定，请15分钟后再试")

    user = (await db.execute(
        select(User).where(User.phone == phone)
    )).scalar()
    if not user or not verify_password(password, user.password_hash):
        # 记录失败
        db.add(LoginAttempt(phone=phone, ip_address=client_ip, success=False))
        await db.flush()
        raise ValueError("手机号或密码错误")

    if user.is_disabled:
        raise PermissionError("账号已被禁用")

    # 记录成功
    db.add(LoginAttempt(phone=phone, ip_address=client_ip, success=True))
    await db.flush()

    token = create_access_token({"user_id": user.id, "role": user.role})
    return user, token


async def reset_password(
    db: AsyncSession, phone: str, code: str, new_password: str,
) -> None:
    """忘记密码 — 验证短信验证码后重置密码。"""
    user = (await db.execute(
        select(User).where(User.phone == phone)
    )).scalar()
    if not user:
        raise ValueError("该手机号未注册")

    await verify_sms_code(db, phone, code, purpose="reset_password")
    user.password_hash = hash_password(new_password)
    await db.flush()


def logout_user() -> None:
    """JWT 无状态登出 — 客户端删除 token 即可。"""
    pass  # 比赛阶段无 token 黑名单
