"""配置加载器"""
import os
from pathlib import Path

import toml
from easydict import EasyDict as edict


def load_config():
    """加载配置文件，支持环境变量覆盖"""
    config_path = os.environ.get("CONF_FILE") or "./api_config/api.conf"

    if not Path(config_path).exists():
        # 使用默认配置
        return edict(
            {
                "main": {
                    "env": "production",
                    "log_dir": "./logs",
                    "log_level": "INFO",
                    "log_file": "api_log.txt",
                },
                "api": {
                    "title": "Psychic Agent Bot API",
                    "version": "0.1.0",
                    "host": "0.0.0.0",
                    "port": 8000,
                    "workers": 4,
                },
                "logging": {"enable_report": False, "report_url": ""},
            }
        )

    conf = toml.load(config_path)
    conf = edict(conf)

    # 环境变量替换
    if "llm" in conf:
        conf.llm.api_base = os.getenv("API_BASE", conf.llm.get("api_base", ""))
        conf.llm.api_key = os.getenv("API_KEY", conf.llm.get("api_key", ""))

    return conf


config = load_config()
