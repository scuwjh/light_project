"""
Script to delete manually added judgers (those with Unknown model)
"""
from app.core.database import SessionLocal
from app.models.config import SystemConfig

db = SessionLocal()

print("=" * 80)
print("DELETING MANUALLY ADDED JUDGERS")
print("=" * 80)

try:
    # Get all judgers
    all_judgers = db.query(SystemConfig).filter(
        SystemConfig.config_type == 'judger'
    ).all()

    print(f"\nTotal judgers before deletion: {len(all_judgers)}")

    # Find manually added judgers (those with Unknown model)
    manual_judgers = []
    for judger in all_judgers:
        if judger.config_value and isinstance(judger.config_value, dict):
            llm_backend = judger.config_value.get('llm_backend', {})
            if isinstance(llm_backend, dict):
                model = llm_backend.get('model')
                if not model or model == 'Unknown':
                    manual_judgers.append(judger)

    print(f"\nManually added judgers found: {len(manual_judgers)}")
    for judger in manual_judgers:
        display_name = judger.config_value.get('display_name', 'Unknown')
        print(f"  - {display_name} (config_id: {judger.config_id})")

    if len(manual_judgers) == 0:
        print("\n✓ No manually added judgers to delete.")
    else:
        # Confirm deletion
        print(f"\nDeleting {len(manual_judgers)} manually added judgers...")

        for judger in manual_judgers:
            display_name = judger.config_value.get('display_name', 'Unknown')
            db.delete(judger)
            print(f"  ✓ Deleted: {display_name}")

        db.commit()
        print(f"\n✓ Successfully deleted {len(manual_judgers)} judgers")

    # Verify final count
    final_count = db.query(SystemConfig).filter(
        SystemConfig.config_type == 'judger'
    ).count()

    print(f"\nTotal judgers after deletion: {final_count}")

except Exception as e:
    db.rollback()
    print(f"\n✗ Error: {e}")
    raise
finally:
    db.close()

print("\n" + "=" * 80)
print("DONE")
print("=" * 80)
