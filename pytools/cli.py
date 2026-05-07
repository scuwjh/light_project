import click
import functools
import time
import sys
import pdb
import asyncio
import logging

try:
    from . import tools
except ImportError:
    # 当直接运行时，使用绝对导入
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from pytools import tools


class UnderscoreGroup(click.Group):
    """自定义Group类, 自动保持命令名中的下划线"""

    def add_command(self, cmd, name=None, **kwargs):
        if cmd.name and "-" not in cmd.name:
            name = cmd.name
        if name is None and hasattr(cmd, 'callback') and cmd.callback:
            name = cmd.callback.__name__
        return super().add_command(cmd, name)

@click.group(cls=UnderscoreGroup)
def script():
    pass


_original_command = click.Group.command

def custom_command(self, *args, **kwargs):
    def decorator(f):
        def has_time_decorator(func):
            if hasattr(func, '_has_time_decorator'):
                return True
            if hasattr(func, '__wrapped__'):
                return has_time_decorator(func.__wrapped__)
            return False
        
        if not has_time_decorator(f):
            f = time_decorator(f)
            f = with_rich_exception(f)
            f._has_time_decorator = True
        return _original_command(self, *args, **kwargs)(f)
    return decorator

click.Group.command = custom_command

def with_rich_exception(f):
    import pdb
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except pdb.bdb.BdbQuit:
            sys.exit(1)
        except EOFError:
            sys.exit(1)
        except KeyboardInterrupt:
            sys.exit(1)
        except Exception as e:
            tools.console.print_exception(show_locals=False)
            sys.exit(1)
    return wrapper

def time_decorator(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        msg = (f"函数名称: {func.__name__}, 执行时间: {execution_time:.1f}秒")
        try:
            if execution_time > 60:
                tools.send_fs_notify(msg=msg, title=f"{func.__name__} 执行结束")
        except Exception as e:
            logging.exception(e)
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper


if __name__ == "__main__":
    script()