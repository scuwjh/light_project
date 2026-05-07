import os, sys
import toml
import time
import json
import random
import asyncio
import logging
import requests

# 添加项目根目录到 Python 路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from typing import List, Optional, Dict
from collections import namedtuple
from easydict import EasyDict as edict
from pydantic import BaseModel
from fastapi import Depends, FastAPI, HTTPException, Request, Response, APIRouter, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from src.snowflake import generator


from src.t5_user_profile import T5UserProfile, StructResp
from pyutil.regist_exception import register_exception
from utils.aws.cloudwatch import ToolManager, put_monitor_data


def setup_logger(save_dir, name=None, log_level=logging.DEBUG):
    if not name:
        logger = logging.getLogger()
        name = 'api_svr'
    else:
        logger = logging.getLogger(name=name)
    logger.setLevel(log_level)

    ch = logging.StreamHandler(stream=sys.stdout)
    ch.setLevel(log_level)
    formatter = logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s")
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    if save_dir:
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
        fh = logging.FileHandler(os.path.join(save_dir, "api_log.txt"), mode='a+')
        fh.setLevel(log_level)
        fh.setFormatter(formatter)
        logger.addHandler(fh)

    return logger


id_gen = generator(1, 1)
config_path =  os.environ.get("CONF_FILE") or './configs/extract.conf'
conf = toml.load(config_path)
print('server config: %s' % conf)
conf = edict(conf)
setup_logger(conf.main.log_dir, log_level=conf.main.log_level)
logging.info('conf: %s', conf)
tool_mgr = ToolManager(env=conf.main.env)

load_start = time.time()


app = FastAPI()

origins = [
    "*",
]


async def monitor_loop():
    logging.info("[start monitor loop]")
    while True:
        try:
            await tool_mgr.send_cloudwatch()
        except Exception as err:
           logging.exception(err)


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Message(BaseModel):
    from_user: bool
    msg: Optional[str] = None
    text: Optional[str] = None
    ts_ms: Optional[int] = 0

class MessageIn(BaseModel):
    from_user: bool
    text: str
    ts_ms: Optional[int] = 0

class UserProfileExtractReq(BaseModel):
    log_id: Optional[str] = None
    engine: Optional[str] = None
    user_name: Optional[str] = None
    user_id: Optional[str] = ""
    star_id: Optional[str] = None
    gender: Optional[int] = 0
    history: List[Message]
    channel: Optional[str] = "unknown"

class UserProfileReqV1(BaseModel):
    log_id: Optional[str] = None
    engine: Optional[str] = None
    user_id: Optional[str] = ""
    star_id: Optional[str] = None
    msgs: List[MessageIn]
    channel: Optional[str] = "unknown"


class UserProfileRsp(BaseModel):
    log_id: Optional[str] = None
    dob: Optional[Dict]
    age: Optional[int]
    name: Optional[str]
    age_confidence: Optional[float]
    name_confidence: Optional[float]
    other_dobs: Optional[Dict]
    other_names: Optional[Dict]



def _normalize_history(history: List[Dict]) -> List[Dict]:
    normalized = []
    for message in history:
        ts_ms = message.get("ts_ms")
        normalized.append(
            {
                "from_user": bool(message.get("from_user", False)),
                "msg": message.get("msg"),
                "text": message.get("text"),
                "ts_ms": ts_ms if ts_ms is not None else 0,
            }
        )
    return normalized


t5_extractor = T5UserProfile(conf.main.ckpt_path, conf.main.device)
user_profile_api = FastAPI()


@user_profile_api.post("/", response_model=UserProfileRsp)
def user_profile_extract(req: UserProfileExtractReq, background_task:BackgroundTasks):
    log_id = req.log_id or f'{next(id_gen):x}'
    raw_hist = _normalize_history(jsonable_encoder(req.history))

    if len(raw_hist) > 0 and raw_hist[0]['ts_ms'] != 0:
        raw_hist = sorted(raw_hist, key=lambda x:x['ts_ms'], reverse=False)

    start = time.time()

    user_profile, others_profile = t5_extractor.struct(raw_hist)

    user_dob = None
    if user_profile.dob != "" and user_profile.dob != "none":
        try:
            year, month, day = user_profile.dob.split("-")
            user_dob = dict(year=year, month=month, day=day)
        except Exception as e:
            logging.error("parse dob (%s) error %s", user_profile.dob, e)

    other_dobs = {}
    other_names = {}
    for idx, item in enumerate(others_profile):
        other_dobs[str(idx)] = item.dob
        other_names[str(idx)] = item.name
    rsp = UserProfileRsp(
            log_id=log_id,
            name=user_profile.name,
            age=user_profile.age if user_profile.age != 0 else None,
            dob=user_dob if user_dob else dict(year=None, month=None, day=None),
            age_confidence=1.0,
            name_confidence=1.0,
            other_dobs=other_dobs,
            other_names=other_names,
            )
    cost = time.time() - start
    background_task.add_task(put_monitor_data, tool_mgr, "success", "user_profile_bert", cost)
    logging.info('(%s) (channel: %s): %s <-> %s ,cost:%.3f ms', req.log_id, req.channel, raw_hist, rsp, cost*1000)
    return rsp

@user_profile_api.get("/healthy", response_model=str)
async def healthy():
    return "I'm OK"

t5_profile_api = FastAPI()
@t5_profile_api.post("/", response_model=StructResp)
def advanced_extract(req: UserProfileExtractReq, background_task:BackgroundTasks):
    log_id = req.log_id or f'{next(id_gen):x}'
    raw_hist = _normalize_history(jsonable_encoder(req.history))
    if len(raw_hist) > 0 and raw_hist[0]['ts_ms'] != 0:
        raw_hist = sorted(raw_hist, key=lambda x:x['ts_ms'], reverse=False)

    start = time.time()

    user_profile, others_profile = t5_extractor.struct(raw_hist)

    cost = time.time() - start
    resp = StructResp(
        user_info=user_profile,
        others_info=others_profile,
    )
    logging.debug('profile_v1 (%s) req body: %s', log_id, req)
    # background_task.add_task(put_monitor_data, tool_mgr, "success", "user_profile_t5", cost)
    logging.info(
        'profile_v1 (%s): %s <-> %s ,cost:%.3f ms',
        log_id, raw_hist, resp, cost*1000
    )
    return resp


@t5_profile_api.get("/healthy", response_model=str)
async def healthy():
    return "I'm OK"


@app.get("/healthy", response_model=str)
async def healthy():
    return "I'm OK"


@app.on_event("startup")
async def set_default_executor():
    from anyio.lowlevel import RunVar
    from anyio import CapacityLimiter
    logging.getLogger().setLevel(conf.main.log_level)

    thread_num = 1
    RunVar("_default_thread_limiter").set(CapacityLimiter(thread_num))
    logging.info('set default thread pool size %s', thread_num)

    tool_mgr.send_queue=asyncio.Queue()
    asyncio.create_task(monitor_loop())

app.mount('/api/v0/user_profile', user_profile_api)
app.mount('/api/v1/user_profile', t5_profile_api)
register_exception(user_profile_api)
register_exception(t5_profile_api)

if __name__ == "__main__":
    # start uvicorn server
    import uvicorn
    logging.getLogger().setLevel(logging.INFO)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8280
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info", workers=1)
