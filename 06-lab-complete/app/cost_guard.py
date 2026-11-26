"""
Cost guard (tiêu chí 8) — Theo dõi và giới hạn chi phí LLM bằng Redis.
"""
from datetime import datetime, timezone

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_cost_key() -> str:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"cost:daily:{day}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    budget = min(settings.daily_budget_usd, settings.monthly_budget_usd)
    try:
        current = float(r.get(_daily_cost_key()) or 0.0)
    except redis.RedisError:
        raise HTTPException(
            status_code=503,
            detail="Cost guard temporarily unavailable (Redis error)",
        )

    if current >= budget:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "Budget exceeded",
                "used_usd": round(current, 6),
                "budget_usd": budget,
            },
        )


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng trong Redis."""
    cost = (
        (input_tokens / 1000.0) * PRICE_INPUT_PER_1K
        + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    )
    key = _daily_cost_key()
    try:
        r.incrbyfloat(key, cost)
        r.expire(key, 48 * 3600)
    except redis.RedisError:
        pass
    return cost
