import time
import asyncio
from fastapi import APIRouter
from loguru import logger
router = APIRouter(prefix="/api", tags=["basic api"])

@router.get("/block_test")
async def blocking_endpoint():
    logger.info("Block task begin.")
    time.sleep(5)
    logger.info("Block task end.")
    return {"message": "This is a block task."}

@router.get("/async_test")
async def async_endpoint():
    logger.info("Async task begin.")
    await asyncio.sleep(5)
    logger.info("Async task end.")
    return {"message": "This is a async task."}
