"""状态缓存管理 - 基于 order_id 的状态缓存，支持 TTL"""

import time
from dataclasses import dataclass


@dataclass
class CachedState:
    """缓存的状态数据"""

    user_intent: str
    user_intent_reason: str
    update_intent_user_msg_cnt: int
    expire_at: float  # Unix timestamp


class StateCache:
    """
    状态缓存管理器

    按 order_id 缓存用户意图相关状态，支持 TTL 自动过期
    """

    def __init__(self, ttl_seconds: int = 180):
        """
        初始化缓存管理器

        Args:
            ttl_seconds: 缓存过期时间（秒），默认 180 秒（3 分钟）
        """
        self._cache: dict[str, CachedState] = {}
        self._ttl_seconds = ttl_seconds

    def get(self, order_id: str) -> CachedState | None:
        """
        获取缓存的状态

        Args:
            order_id: 订单 ID

        Returns:
            CachedState 如果存在且未过期，否则 None
        """
        # 惰性清理过期条目
        self._cleanup_expired()

        cached = self._cache.get(order_id)
        if cached is None:
            return None

        # 检查是否过期
        if cached.expire_at < time.time():
            del self._cache[order_id]
            return None

        return cached

    def set(
        self,
        order_id: str,
        user_intent: str,
        user_intent_reason: str,
        update_intent_user_msg_cnt: int,
    ) -> None:
        """
        设置缓存状态

        Args:
            order_id: 订单 ID
            user_intent: 用户意图分类
            user_intent_reason: 分类原因
            update_intent_user_msg_cnt: 更新时的用户消息数量
        """
        expire_at = time.time() + self._ttl_seconds
        self._cache[order_id] = CachedState(
            user_intent=user_intent,
            user_intent_reason=user_intent_reason,
            update_intent_user_msg_cnt=update_intent_user_msg_cnt,
            expire_at=expire_at,
        )

    def _cleanup_expired(self) -> None:
        """惰性清理过期条目"""
        now = time.time()
        expired_keys = [
            order_id
            for order_id, cached in self._cache.items()
            if cached.expire_at < now
        ]
        for key in expired_keys:
            del self._cache[key]

    def clear(self) -> None:
        """清空所有缓存（用于测试）"""
        self._cache.clear()

    def size(self) -> int:
        """返回当前缓存条目数量"""
        self._cleanup_expired()
        return len(self._cache)


# 全局单例实例
_state_cache_instance: StateCache | None = None


def get_state_cache() -> StateCache:
    """获取全局 StateCache 单例"""
    global _state_cache_instance
    if _state_cache_instance is None:
        _state_cache_instance = StateCache(ttl_seconds=180)
    return _state_cache_instance
