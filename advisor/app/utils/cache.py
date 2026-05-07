import json
from fastapi.encoders import jsonable_encoder
from loguru import logger
def get_order_key(order_id: int):
    return f"app:order:{order_id}"

async def set_order_cache(redis, order_obj):
    key = get_order_key(order_obj.id)
    data = json.dumps(jsonable_encoder(order_obj))
    await redis.set(key, data, ex=3600)

async def delete_order_cache(redis, order_obj):
    logger.info("delete order success!")
    key = get_order_key(order_obj.id)
    await redis.delete(key)
