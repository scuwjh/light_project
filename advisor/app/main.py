import os
import uuid
import time
import uvicorn 
from loguru import logger
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.utils.schedule import check_expired_orders
from app.routers import users, orders, advisors, tests

# config loguru
logger.add(
    "logs/api_{time:YYYY-MM-DD}.log",
    rotation="00:00",
    retention="7 days",
    enqueue=True,
    encoding="utf-8"
)

# make application
app = FastAPI(
    title = "advisor application",
    description = "its a fastAPI demo",
    version = "1.0.0"
)

# resquest and response
@app.middleware("http")
async def log_requests(request:Request, call_next):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    response = await call_next(request)
    process_time = (time.time() - start_time) *1000
    
    logger.info(f"ReqID: {request_id} | Path: {request.url.path} | Lost: {process_time:.2f}ms")
    response.headers["X-Request-ID"] = request_id
    return response

# exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request:Request, exc: Exception):
    req_id = getattr(request.state, "req_id", "unknown_req")
    method = request.method
    url = request.url.path
    client_host = request.client.host
    logger.bind(req_id==req_id).exception(
        f"system error | {method}{url} | Client: {client_host} | Error: {exc}"
    )
    return JSONResponse(
        status_code = 500,
        content = {
            "code": 500,
            "message": "Internal Server Error",
            "request_id": req_id
        }
    )

# configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=[ "*"],
)

# register routers
app.include_router(users.router)
app.include_router(advisors.router)
app.include_router(orders.router)
app.include_router(tests.router)

@app.get("/")
async def read_root():
    return {
        "message": "hello, fastAPI!",
        "version": "1.0.0",
        "docs": "/docs"
    } 

# make scheduler
scheduler = AsyncIOScheduler()
@app.on_event("startup")
async def start_scheduler():
    scheduler.add_job(check_expired_orders, 'interval', minutes=1)
    scheduler.start()
    logger.info("schedule task begins")
@app.on_event("shutdown")
async def stop_scheduler():
    scheduler.shutdown()
    logger.info("schedule task ends")
if __name__ == "__main__":
    port = int(os.getenv("PORT", "8002"))
    uvicorn.run(app, host="0.0.0.0", port=port)
