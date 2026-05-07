import os
import logging
import traceback

import httpx
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.types import Message
from starlette.background import BackgroundTask


async def set_body(request: Request, body: bytes):
    async def receive() -> Message:
        return {"type": "http.request", "body": body}

    request._receive = receive


async def get_body(request: Request) -> bytes:
    body = await request.body()
    await set_body(request, body)
    return body


fs_token = os.environ.get("fs_token", "e66940d8-8cdd-4fe2-9647-80cbd793205d")


async def send_fs_notify(msg: str):
    async with httpx.AsyncClient(verify=False, timeout=None) as client:
        url = "https://feishu.light-do.com/robot/markdown"
        data = dict(
            token=fs_token,
            title="Alg Service ERROR",
            content_md=msg,
        )
        rsp = await client.post(url, json=data)
        if rsp.status_code != 200:
            logging.error(
                "send fs notify error. error code: %s",
                rsp.status_code
            )
        else:
            logging.info("send fs notify success")


def register_exception(app: FastAPI):
    @app.middleware("http")
    async def errors_handling(request: Request, call_next):
        body = await request.body()
        try:
            await set_body(request, await request.body())
            return await call_next(request)
        except Exception as exc:
            logging.debug(f"{traceback.format_exc()}")
            msg = f"Url:{request.url}\nrequest_data:{body}\nHeaders:{request.headers}\nException:{traceback.format_exc()}\n"
            logging.error(msg)
            task = BackgroundTask(send_fs_notify, msg)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=jsonable_encoder(
                    {
                        "code": 500,
                        "msg": str(exc),
                        # "body": body,
                    }
                ),
                background=task,
            )


if __name__ == "__main__":
    import asyncio
    asyncio.run(send_fs_notify("test send msg"))
