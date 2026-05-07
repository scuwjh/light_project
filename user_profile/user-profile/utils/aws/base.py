import os
from functools import wraps
from aiobotocore.session import get_session

session = get_session()

def create_client(resource='s3', region='us-east-1'):
    def wrapper(func):
        @wraps(func)
        async def decorator(*args, **kwargs):
            client = kwargs.get('client')
            if not client:
                async with session.create_client(
                    resource, 
                    region_name=region, 
                    aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
                    aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY")
                ) as client:
                    kwargs['client'] = client
                    r = await func(*args, **kwargs)
            else:
                r = await func(*args, **kwargs)
            return r
        return decorator
    return wrapper

