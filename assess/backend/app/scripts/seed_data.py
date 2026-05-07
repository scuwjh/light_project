"""
Seed sample data for testing

Run this script after database migration:
    python -m app.scripts.seed_data
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
from app.core.database import SessionLocal
from app.models import Task, Ctx, Response, Judger, Evaluation
from app.utils import generate_uuid


def seed_data():
    db = SessionLocal()

    try:
        # Create a sample task
        task = Task(
            task_id=generate_uuid(),
            name="Sample Evaluation Task",
            desc="A sample task for testing the annotation workflow",
            ctx_ids=[],  # Will be populated with created contexts
            judger_ids=[],
            default_judger_id=None,
            judge_output_spec={
                "schema_version": "v1",
                "json_schema": {},
                "grade_field_path": "$.grade",
                "grade_type": "int",
                "grade_scale": "1-5",
                "notes": "1=Poor, 2=Fair, 3=Good, 4=Very Good, 5=Excellent"
            },
            meta={"created_at": int(datetime.utcnow().timestamp())},
            tags=["demo", "test"]
        )
        db.add(task)
        db.flush()

        print(f"✓ Created task: {task.name} (ID: {task.task_id})")

        # Create sample contexts
        contexts = []
        for i in range(3):
            ctx = Ctx(
                ctx_id=generate_uuid(),
                msc_prompt=f"Evaluate the response quality for customer inquiry {i+1}",
                input={
                    "msc_dict": [
                        {
                            "from_user": True,
                            "text": f"Hello, I have a question about product {i+1}",
                            "ts_ms": int(datetime.utcnow().timestamp() * 1000)
                        },
                        {
                            "from_user": False,
                            "text": "I'd be happy to help you with that!",
                            "ts_ms": int(datetime.utcnow().timestamp() * 1000) + 1000
                        }
                    ],
                    "strategy": "customer_service",
                    "order_datetime": "2024-12-22T10:00:00Z"
                },
                note="Sample context for testing",
                tags=["customer_service", "product_inquiry"],
                meta={
                    "source": "人工造case",
                    "created_at": int(datetime.utcnow().timestamp())
                }
            )
            db.add(ctx)
            contexts.append(ctx)
            print(f"  ✓ Created context {i+1} (ID: {ctx.ctx_id})")

        db.flush()

        # Update task with context IDs
        task.ctx_ids = [ctx.ctx_id for ctx in contexts]

        # Create sample responses
        for ctx in contexts:
            for j in range(2):
                resp = Response(
                    resp_id=generate_uuid(),
                    ctx_id=ctx.ctx_id,
                    content=f"This is a sample response {j+1} for context. It provides helpful information about the product inquiry.",
                    producer={
                        "model": "gpt-4",
                        "model_version": "2024-01-01",
                        "prompt_version": "v1",
                        "decoding": {"temperature": 0.7, "top_p": 0.9}
                    },
                    meta={"created_at": int(datetime.utcnow().timestamp())}
                )
                db.add(resp)
                print(f"    ✓ Created response {j+1} for context {contexts.index(ctx)+1} (ID: {resp.resp_id})")

        # Create a sample judger
        judger = Judger(
            judger_id=generate_uuid(),
            name="GPT-4 Quality Judge",
            llm_backend={
                "model": "gpt-4",
                "params": {"temperature": 0.0, "top_p": 1.0}
            },
            prompt_template="""You are an expert evaluator for customer service responses.

{% if fewshots %}
Here are some examples:
{% for shot in fewshots %}
Context: {{ shot.ctx.msc_prompt }}
Response: {{ shot.response.content }}
Grade: {{ shot.grade }}
{% endfor %}
{% endif %}

Now evaluate:
Context: {{ ctx.msc_prompt }}
Response: {{ response.content }}

Provide your evaluation as JSON:
{
  "grade": <int 1-5>,
  "reasoning": "<explanation>"
}""",
            meta={
                "created_at": int(datetime.utcnow().timestamp()),
                "description": "Sample judger for testing"
            }
        )
        db.add(judger)
        db.flush()

        task.judger_ids = [judger.judger_id]
        task.default_judger_id = judger.judger_id

        print(f"✓ Created judger: {judger.name} (ID: {judger.judger_id})")

        db.commit()
        print("\n✅ Sample data seeded successfully!")
        print(f"\nTask ID: {task.task_id}")
        print("You can now use the frontend to annotate the sample data.")

    except Exception as e:
        db.rollback()
        print(f"\n❌ Error seeding data: {str(e)}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print("Seeding sample data...\n")
    seed_data()
