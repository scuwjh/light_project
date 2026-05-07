from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.models.models import Order, StatusType, User, Transaction, Advisor
from sqlalchemy import select, func, desc, or_, distinct, delete, and_
from sqlalchemy.orm import selectinload
from typing import List, Optional
from app.core.core import AsyncSessionLocal
from loguru import logger
from app.utils.cache import delete_order_cache
from app.core.redis import pool
from fastapi import Depends
import redis.asyncio as aioredis
async def check_expired_orders():
    async with AsyncSessionLocal() as db:
        redis_client = aioredis.Redis(connection_pool=pool)
        try:
            # expedited 1 hour
            now = datetime.now() 
            one_hour_ago = now - timedelta(hours=1)
            stmt_expedited = select(Order).where( 
                Order.is_expedited == True,
                Order.status == StatusType.pending,
                Order.refunded_amount == 0.00,
                Order.created_at < one_hour_ago
            )
            result_expedited = await db.execute(stmt_expedited)
            expedited_orders = result_expedited.scalars().all()
            for order in expedited_orders:
                stmt_user = select(User).where(order.user_id == User.id).with_for_update()
                await delete_order_cache(redis_client, order)
                result_user = await db.execute(stmt_user)
                user = result_user.scalars().first()
                if user:
                    coin = order.expedited_fee
                    order.refunded_amount += coin
                    user.coin += coin
                    order.actual_paid -= coin
                    order.expedited_fee = 0.00
                    logger.info(f"order {order.id} no reply within 1 hour, return expedited fee")
                    tran = Transaction(
                        user_id = user.id,
                        detail = "Speed-up Expired Refund",
                        credit = coin
                    )
                    db.add(tran)
            # 24 hours expire
            twenty_four_hour_ago = now - timedelta(hours=24)
            stmt_expired = select(Order).where(
                Order.status == StatusType.pending,
                Order.created_at < twenty_four_hour_ago,
            )
            result_expired = await db.execute(stmt_expired)
            expired_orders = result_expired.scalars().all()
            for order in expired_orders:
                await delete_order_cache(redis_client, order)
                coin =  order.actual_paid
                stmt_user = select(User).where(order.user_id == User.id).with_for_update()
                user = (await db.execute(stmt_user)).scalars().first()

                if user:
                    user.coin += coin
                    order.refunded_amount += coin
                    order.actual_paid -= coin
                    order.status = StatusType.expired
                    logger.info(f"order {order.id} no reply within 24 hours, return all cost")

                    tran = Transaction(
                        user_id = user.id,
                        detail = "Order Expired Refund",
                        credit = coin
                    )
                    db.add(tran)
                stmt_advisor = select(Advisor).where(order.advisor_id == Advisor.id)
                advisor = (await db.execute(stmt_advisor)).scalars().first()
                advisor.reading_counts += 1
                advisor.on_time_rate = round(advisor.complete_counts / advisor.reading_counts, 2)
            await db.commit()
        except Exception as e:
            await db.rollback()
            raise e 
        finally:
            await redis_client.close()
