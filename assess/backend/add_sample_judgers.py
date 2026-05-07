#!/usr/bin/env python3
"""
Add sample judgers to the database
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import SessionLocal
from app.models.judger import Judger
from app.models.config import SystemConfig
import uuid

def create_sample_judgers():
    db = SessionLocal()
    try:
        # Sample judgers
        judgers = [
            {
                "judger_id": str(uuid.uuid4()),
                "name": "gpt-4-judge-v1",
                "llm_backend": {
                    "model": "gpt-4",
                    "params": {
                        "temperature": 0.0,
                        "max_tokens": 1000
                    }
                },
                "prompt_template": """You are an expert evaluator. Please evaluate the following assistant response based on the user's query.

User Query: {{ user_query }}
Assistant Response: {{ assistant_response }}

Please provide your evaluation in the following JSON format:
{
  "grade": <int 1-5>,
  "reasoning": "<your detailed reasoning>"
}""",
                "meta": {
                    "description": "GPT-4 based evaluator with detailed reasoning",
                    "created_at": "2024-12-23"
                }
            },
            {
                "judger_id": str(uuid.uuid4()),
                "name": "claude-judge-v1",
                "llm_backend": {
                    "model": "claude-3-sonnet-20240229",
                    "params": {
                        "temperature": 0.0,
                        "max_tokens": 1000
                    }
                },
                "prompt_template": """Evaluate the assistant's response quality.

User: {{ user_query }}
Assistant: {{ assistant_response }}

Return JSON:
{
  "grade": <1-5>,
  "verdict": "<pass/fail>",
  "reasoning": "<explanation>"
}""",
                "meta": {
                    "description": "Claude-based evaluator",
                    "created_at": "2024-12-23"
                }
            },
            {
                "judger_id": str(uuid.uuid4()),
                "name": "simple-judge-v1",
                "llm_backend": {
                    "model": "gpt-3.5-turbo",
                    "params": {
                        "temperature": 0.0
                    }
                },
                "prompt_template": """Rate this response 1-5.

Query: {{ user_query }}
Response: {{ assistant_response }}

JSON format: {"grade": <1-5>, "reasoning": "..."}""",
                "meta": {
                    "description": "Simple GPT-3.5 based evaluator",
                    "created_at": "2024-12-23"
                }
            }
        ]

        created_count = 0
        for judger_data in judgers:
            # Check if judger with same name already exists
            existing = db.query(Judger).filter(Judger.name == judger_data["name"]).first()
            if existing:
                print(f"Judger '{judger_data['name']}' already exists, skipping...")
                continue

            judger = Judger(**judger_data)
            db.add(judger)
            created_count += 1
            print(f"Created judger: {judger_data['name']} ({judger_data['judger_id']})")

        db.commit()
        print(f"\n✓ Created {created_count} judgers")

        # Now update SystemConfig to add these judgers as options
        all_judgers = db.query(Judger).all()

        for judger in all_judgers:
            # Check if config already exists
            existing_config = db.query(SystemConfig).filter(
                SystemConfig.config_type == "judger",
                SystemConfig.config_key == judger.judger_id
            ).first()

            if existing_config:
                print(f"Config for judger '{judger.name}' already exists")
                continue

            config = SystemConfig(
                config_id=str(uuid.uuid4()),
                config_type="judger",
                config_key=judger.judger_id,
                config_value={
                    "display_name": judger.name,
                    "description": judger.meta.get("description", "") if judger.meta else "",
                    "model": judger.llm_backend.get("model", ""),
                    "metadata": {}
                },
                is_active=True,
                meta={
                    "created_by": "system",
                    "created_at": "2024-12-23"
                }
            )
            db.add(config)
            print(f"Added config for judger: {judger.name}")

        db.commit()
        print(f"\n✓ Updated SystemConfig with {len(all_judgers)} judgers")

    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    create_sample_judgers()
