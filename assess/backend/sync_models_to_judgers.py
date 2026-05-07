"""
Script to fetch available models from OpenAI API and sync them to SystemConfig as judgers
"""
import os
from openai import OpenAI
from dotenv import load_dotenv
from app.core.database import SessionLocal
from app.models.config import SystemConfig
from app.utils.uuid_generator import generate_uuid
import json

# Load environment variables
load_dotenv('.env.dev')

# Initialize OpenAI client
API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_API_BASE", "http://192.168.12.226:7000/v1/")

client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL,
)

print("=" * 80)
print("FETCHING AVAILABLE MODELS FROM API")
print("=" * 80)
print(f"API Base: {BASE_URL}")
print(f"API Key: {API_KEY[:20]}...")
print()

try:
    # Fetch available models
    models_response = client.models.list()
    models = []

    for model in models_response.data:
        models.append({
            'id': model.id,
            'created': model.created,
            'owned_by': getattr(model, 'owned_by', 'unknown')
        })

    print(f"✓ Found {len(models)} available models:")
    for i, model in enumerate(models, 1):
        print(f"  {i}. {model['id']} (owned by: {model['owned_by']})")

except Exception as e:
    print(f"✗ Failed to fetch models: {e}")
    print("\nPlease check:")
    print("  1. API key is valid")
    print("  2. API endpoint is accessible")
    print("  3. Network connection is working")
    exit(1)

print("\n" + "=" * 80)
print("SYNCING MODELS TO DATABASE AS JUDGERS")
print("=" * 80)

db = SessionLocal()

try:
    # Get existing judgers
    existing_judgers = db.query(SystemConfig).filter(
        SystemConfig.config_type == 'judger'
    ).all()

    existing_model_ids = set()
    for judger in existing_judgers:
        if judger.config_value and isinstance(judger.config_value, dict):
            llm_backend = judger.config_value.get('llm_backend', {})
            if isinstance(llm_backend, dict):
                model_id = llm_backend.get('model')
                if model_id:
                    existing_model_ids.add(model_id)

    print(f"\nExisting judgers in database: {len(existing_judgers)}")
    print(f"Existing model IDs: {existing_model_ids}")

    # Sync new models
    added_count = 0
    skipped_count = 0

    for model in models:
        model_id = model['id']

        if model_id in existing_model_ids:
            print(f"  ⊙ Skipping {model_id} (already exists)")
            skipped_count += 1
            continue

        # Create new judger config
        judger_id = generate_uuid()
        config_value = {
            "judger_id": judger_id,
            "display_name": f"{model_id}",
            "llm_backend": {
                "model": model_id,
                "api_base": BASE_URL,
                "params": {
                    "temperature": 0.7,
                    "max_tokens": 2000
                }
            },
            "prompt_template": """You are an expert evaluator for conversational AI responses.

Given the conversation history and a candidate response, evaluate the response quality.

Conversation:
{conversation}

Candidate Response:
{response}

Evaluate this response and provide:
1. A score from 1-5 (1=very poor, 5=excellent)
2. Brief reasoning for your score

Output in JSON format:
{
    "score": <1-5>,
    "reasoning": "<your explanation>"
}"""
        }

        from datetime import datetime

        new_judger = SystemConfig(
            config_id=generate_uuid(),
            config_type='judger',
            config_key=judger_id,
            config_value=config_value,
            is_active=True,
            meta={
                "description": f"Auto-synced judger for model {model_id}",
                "created_at": int(datetime.utcnow().timestamp()),
                "source": "auto_sync"
            }
        )

        db.add(new_judger)
        print(f"  + Added judger: {model_id}")
        added_count += 1

    db.commit()

    print(f"\n✓ Sync completed:")
    print(f"  - Added: {added_count} new judgers")
    print(f"  - Skipped: {skipped_count} existing judgers")
    print(f"  - Total judgers: {len(existing_judgers) + added_count}")

except Exception as e:
    db.rollback()
    print(f"\n✗ Database error: {e}")
    raise
finally:
    db.close()

print("\n" + "=" * 80)
print("VERIFICATION")
print("=" * 80)

# Verify the sync
db = SessionLocal()
try:
    all_judgers = db.query(SystemConfig).filter(
        SystemConfig.config_type == 'judger'
    ).all()

    print(f"\nAll judgers in database ({len(all_judgers)}):")
    for judger in all_judgers:
        if judger.config_value and isinstance(judger.config_value, dict):
            display_name = judger.config_value.get('display_name', 'Unknown')
            llm_backend = judger.config_value.get('llm_backend', {})
            model = llm_backend.get('model', 'Unknown') if isinstance(llm_backend, dict) else 'Unknown'
            print(f"  • {display_name} (model: {model})")
finally:
    db.close()

print("\n✓ Done! Judgers are now available in Create Task dialog.")
