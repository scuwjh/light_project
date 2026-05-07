import os
import json
import atexit
from functools import wraps

def cache_with_key(cache_key_param, cache_file, retry_val=None,save_threshold=100):
    """
    基于特定参数进行缓存的装饰器
    
    Args:
        cache_key_param: 用作缓存键的参数名
        cache_file: 缓存文件路径
        save_threshold: 触发保存的阈值
    """
    def decorator(func):
        # 初始化缓存相关的变量
        cache_data = {}
        prev_cache_size = 0
        
        # 加载已有缓存
        if os.path.exists(cache_file):
            try:
                with open(cache_file, 'r') as f:
                    cache_data.update(json.load(f))
                    prev_cache_size = len(cache_data)
            except:
                pass
        
        # 保存缓存的函数
        def save_cache():
            if len(cache_data) - prev_cache_size > save_threshold:
                with open(cache_file, 'w') as f:
                    json.dump(cache_data, f)
                print(f"Cache saved to {cache_file}")
        
        # 注册程序退出时的保存操作
        atexit.register(save_cache)
        
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 获取缓存键的值
            if cache_key_param in kwargs:
                cache_key = kwargs[cache_key_param]
            else:
                # 通过函数的参数签名找到对应位置的参数值
                import inspect
                sig = inspect.signature(func)
                params = list(sig.parameters.keys())
                try:
                    key_idx = params.index(cache_key_param)
                    if key_idx < len(args):
                        cache_key = args[key_idx]
                    else:
                        raise ValueError(f"Cannot find cache key parameter: {cache_key_param}")
                except ValueError:
                    raise ValueError(f"Cannot find cache key parameter: {cache_key_param}")
            
            # 如果缓存中存在，直接返回
            if cache_key in cache_data and cache_data[cache_key] != retry_val:
                return cache_data[cache_key]
            
            # 执行原函数
            result = func(*args, **kwargs)
            
            # 保存到缓存
            cache_data[cache_key] = result
            
            return result
            
        return wrapper
    return decorator