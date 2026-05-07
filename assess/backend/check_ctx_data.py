"""
Check context data structure
"""
from app.core.database import SessionLocal
from app.models.ctx import Ctx
from sqlalchemy import select
import json

db = SessionLocal()

# Get the context we just updated
stmt = select(Ctx).where(Ctx.ctx_id == '02915c4b-93c1-4e6e-9319-a21fe75be939')
result = db.execute(stmt)
ctx = result.scalar_one_or_none()

if ctx:
    print(f"Context ID: {ctx.ctx_id}")
    print(f"\nInput type: {type(ctx.input)}")
    print(f"\nInput content:")
    print(json.dumps(ctx.input, indent=2, ensure_ascii=False))

    if isinstance(ctx.input, dict) and 'msc_dict' in ctx.input:
        print(f"\nmsc_dict length: {len(ctx.input['msc_dict'])}")
        print(f"\nFirst message:")
        print(json.dumps(ctx.input['msc_dict'][0], indent=2, ensure_ascii=False))
else:
    print("Context not found")

db.close()
