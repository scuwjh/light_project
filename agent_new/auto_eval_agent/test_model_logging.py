"""
Test script to verify model and temperature logging in judge node.
"""

import logging
from langchain_openai import ChatOpenAI
from src.agent.judge import JudgeRunner
from src.agent.config import get_config

# Set up logging to see the output
logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')

# Create test models with different configurations
cfg = get_config()

model1 = ChatOpenAI(
    model="openai/gpt-4",
    temperature=0.7,
    api_key=cfg.api_key,
    base_url=cfg.api_base,
)

model2 = ChatOpenAI(
    model="openai/gpt-3.5-turbo",
    temperature=0.3,
    api_key=cfg.api_key,
    base_url=cfg.api_base,
)

# Test with per-rule models
rule_models = {
    "rush_order": model1,
    "time_frame": model2,
}

print("=" * 60)
print("Testing Model and Temperature Logging")
print("=" * 60)
print()
print("Expected log format:")
print("[Judge] Raw output saved: model=openai/gpt-4 temperature=0.7 /path/to/file")
print()
print("Model configurations:")
print(f"  rush_order: model={model1.model_name}, temperature={model1.temperature}")
print(f"  time_frame: model={model2.model_name}, temperature={model2.temperature}")
print()
print("=" * 60)
print()
print("Note: To see actual logs, run an evaluation with configured rules.")
print("Example: python single_judge_agent.py \"用催单规则评估healux文件，评估1次\"")
