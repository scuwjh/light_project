"""
Script to add more messages to a context's msc_dict for testing
"""
from app.core.database import SessionLocal
from app.models.ctx import Ctx
from sqlalchemy import select

db = SessionLocal()

try:
    # Get the first context
    stmt = select(Ctx).limit(1)
    result = db.execute(stmt)
    ctx = result.scalar_one_or_none()

    if ctx:
        print(f"Found context: {ctx.ctx_id}")
        print(f"Current msc_dict length: {len(ctx.input.get('msc_dict', [])) if isinstance(ctx.input, dict) else 0}")

        # Create a rich conversation with multiple turns
        rich_msc_dict = [
            {
                "text": "你好，我想查询一下我的订单状态。",
                "from_user": True,
                "ts_ms": 1704067200000  # 2024-01-01 10:00:00
            },
            {
                "text": "您好！很高兴为您服务。请提供您的订单号，我来帮您查询。",
                "from_user": False,
                "ts_ms": 1704067205000  # 2024-01-01 10:00:05
            },
            {
                "text": "订单号是 ORD-2024-001234",
                "from_user": True,
                "ts_ms": 1704067215000  # 2024-01-01 10:00:15
            },
            {
                "text": "好的，稍等片刻，我查询一下... 您的订单已经发货了，快递单号是 SF1234567890，预计明天送达。",
                "from_user": False,
                "ts_ms": 1704067220000  # 2024-01-01 10:00:20
            },
            {
                "text": "太好了！不过我想修改一下收货地址，可以吗？",
                "from_user": True,
                "ts_ms": 1704067235000  # 2024-01-01 10:00:35
            },
            {
                "text": "订单已经发货，我们无法直接修改地址。不过您可以：1) 联系快递员修改配送地址 2) 拒收后重新下单。请问您希望选择哪种方式呢？",
                "from_user": False,
                "ts_ms": 1704067245000  # 2024-01-01 10:00:45
            },
            {
                "text": "那我联系快递员试试吧，谢谢！",
                "from_user": True,
                "ts_ms": 1704067260000  # 2024-01-01 10:01:00
            },
            {
                "text": "好的！快递公司客服电话是 95338，您也可以在快递APP上直接联系配送员。还有其他需要帮助的吗？",
                "from_user": False,
                "ts_ms": 1704067265000  # 2024-01-01 10:01:05
            },
            {
                "text": "没有了，非常感谢你的帮助！",
                "from_user": True,
                "ts_ms": 1704067280000  # 2024-01-01 10:01:20
            },
            {
                "text": "不客气！祝您生活愉快，欢迎下次光临！😊",
                "from_user": False,
                "ts_ms": 1704067285000  # 2024-01-01 10:01:25
            }
        ]

        # Update the context - need to modify the dict in place
        if isinstance(ctx.input, dict):
            # Make sure to mark the object as modified
            from sqlalchemy.orm.attributes import flag_modified
            ctx.input['msc_dict'] = rich_msc_dict
            flag_modified(ctx, 'input')
        else:
            ctx.input = {
                'msc_dict': rich_msc_dict,
                'strategy': 'customer_service',
                'order_datetime': '2024-01-01T10:00:00'
            }

        db.commit()
        print(f"Updated context with {len(rich_msc_dict)} messages")
        print(f"Context ID: {ctx.ctx_id}")
    else:
        print("No context found")

finally:
    db.close()
