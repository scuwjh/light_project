import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import SessionLocal
from app.models.config import SystemConfig
from app.models.judger import Judger

db = SessionLocal()
try:
    # Get all judger configs
    configs = db.query(SystemConfig).filter(SystemConfig.config_type == "judger").all()
    
    for config in configs:
        # Get judger info
        judger = db.query(Judger).filter(Judger.judger_id == config.config_key).first()
        if judger:
            config.config_value = {
                "display_name": judger.name,
                "description": judger.meta.get("description", "") if judger.meta else "",
                "model": judger.llm_backend.get("model", ""),
                "metadata": {}
            }
            print(f"Updated config for: {judger.name}")
    
    db.commit()
    print("\n✓ Updated all judger configs")
finally:
    db.close()
