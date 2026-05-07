import json
import asyncio

from .base import create_client
import logging
from pydantic import BaseModel
import logging
logging.getLogger("botocore").setLevel(logging.INFO)
logging.getLogger("aiobotocore").setLevel(logging.INFO)

class CloudWatch:
    @classmethod
    @create_client(resource="cloudwatch")
    async def put_metric_data(cls, metric_data, namespace, client=None):
        response = await client.put_metric_data(
            MetricData=metric_data,
            Namespace=namespace
        )
        return response



class CloudWatchMessage(BaseModel):
    type: str
    api: str = ""
    cost: float = ""

class Singleton(type):
    _instances = {}
    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


class ToolManager(metaclass=Singleton):

    def __init__(self, env="default"):
        self.send_queue = None
        self.env = env

    async def send_cloudwatch(self):
        metric_data = []
        message = await self.send_queue.get()
        if message.type == "success":
            metric_data.append({
                'MetricName': 'UserProfile',
                'Dimensions': [
                    {
                        'Name': 'Env',
                        'Value': self.env,
                    },
                    {
                        'Name': 'Api',
                        'Value': message.api,
                    }
                ],
                'Unit': 'Seconds',
                'Value': message.cost,
                }
            )
        if message.type == "error":
            metric_data.append({
                'MetricName': 'ErrorCount',
                'Dimensions': [
                    {
                        'Name': 'Env',
                        'Value': self.env,
                    },
                    {
                        'Name': 'Api',
                        'Value': message.api,
                    },
                ],
                'Unit': 'Count',
                'Value': 1,
            })
        if len(metric_data)==0:
            return
        response = await CloudWatch.put_metric_data(
            metric_data,
            'AlgSvrMonitor'
        )
        logging.debug(f"send cloudwatch response: {response}, metric_data: {metric_data}")


async def put_monitor_data(tool_mgr,msg_type,api,cost):
    monitor_data = CloudWatchMessage(
        type = msg_type,
        api  = api,
        cost = cost
    )
    await tool_mgr.send_queue.put(monitor_data)

