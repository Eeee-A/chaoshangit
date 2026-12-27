"""
简易内存速率限制器 — 基于 IP + 时间窗口。
生产环境建议替换为 Redis 方案。
"""
import time
import asyncio
from collections import defaultdict


class RateLimiter:
    """滑动窗口速率限制器。

    用法:
        limiter = RateLimiter(max_requests=20, window_seconds=3600)
        if not limiter.allow("192.168.1.1"):
            raise HTTPException(429, "请求过于频繁")
    """

    def __init__(self, max_requests: int = 20, window_seconds: int = 3600):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._store: dict[str, list[float]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def allow(self, key: str) -> bool:
        """检查 key 是否允许通过。key 通常为 IP 地址或 user_id。"""
        now = time.time()
        async with self._lock:
            timestamps = self._store[key]
            # 清理过期记录
            cutoff = now - self.window_seconds
            while timestamps and timestamps[0] < cutoff:
                timestamps.pop(0)
            # 清理空键，防止无限制增长
            if not timestamps:
                del self._store[key]
            if len(timestamps) >= self.max_requests:
                return False
            timestamps.append(now)
            return True

    async def remaining(self, key: str) -> int:
        """返回剩余可用请求数。"""
        now = time.time()
        async with self._lock:
            timestamps = self._store[key]
            cutoff = now - self.window_seconds
            while timestamps and timestamps[0] < cutoff:
                timestamps.pop(0)
            if not timestamps:
                del self._store[key]
            return max(0, self.max_requests - len(timestamps))


# 全局实例
ai_limiter = RateLimiter(max_requests=60, window_seconds=3600)     # 60次/小时
ai_anon_limiter = RateLimiter(max_requests=20, window_seconds=3600)  # 匿名 20次/小时
upload_limiter = RateLimiter(max_requests=30, window_seconds=3600)   # 30次/小时
