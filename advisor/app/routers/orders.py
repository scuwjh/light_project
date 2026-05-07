
import time
import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from loguru import logger
from typing import List, Optional
from datetime import datetime
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, or_, distinct, delete, and_
from sqlalchemy.orm import selectinload
from app.core.core import get_db
from app.core.redis import get_redis
from app.utils.auth import get_current_user
from app.utils.cache import set_order_cache, delete_order_cache, get_order_key
from app.models.models import User, Advisor, AdvisorService, Gender, ServiceType, AdvisorStatus, Order, StatusType, OrderContent, Review, Transaction, Follow
from app.schemas.schemas import (
    UserOut,
    OrderUserIn,
    OrderOut,
    OrderListQuery,
    OrderListOut,
    OrderAdvisorIn,
    ReviewIn,
    ReviewOut,
    ReviewListIn,
    ReviewListOut,
    UserRewardIn,
) 

router = APIRouter(prefix="/api", tags=["basic api"])
@router.post("/orders/me", response_model=OrderOut)
async def create_order(
    order_data: OrderUserIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis = Depends(get_redis)
):
    # 0. advisor can't create himself' order
    advisor_stmt = select(Advisor).where(order_data.advisor_id == Advisor.id)
    advisor = (await db.execute(advisor_stmt)).scalars().first()
    if advisor.user_id == current_user.id:
        raise HTTPException(
            status_code = status.HTTP_400_BAD_REQUEST,
            detail = "You can't make yourself order."
        )
    # 1.check service exists or not
    stmt = select(AdvisorService).where(order_data.service_id == AdvisorService.id)
    existing_advisor_service = (await db.execute(stmt)).scalars().first()
    if not existing_advisor_service:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The type of service not exists"
        )

    # 2.calculate the price related field
    base_price = existing_advisor_service.price_cents
    expedited_fee = Decimal('0.5') * base_price if order_data.is_expedited else Decimal('0.0')
    total_cost = base_price + expedited_fee

    # 3. begin transaction
    try:
        # 4. lock user line by pessimistic locking(with_for_update)
        stmt = select(User).where(User.id == current_user.id).with_for_update()
        user = (await db.execute(stmt)).scalars().first()
        
        if user.coin < total_cost:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="not sufficient funds"
            )

        # 5. deduction user coin
        user.coin -= total_cost
        
        # 6. make order case
        order = Order(
            user_id=current_user.id,
            advisor_id=order_data.advisor_id,
            services=existing_advisor_service,
            status=StatusType.pending,
            is_expedited=order_data.is_expedited,
            snap_shot_type=existing_advisor_service.service_type,
            snap_shot_price=base_price,
            refunded_amount=0.0,
            actual_paid=total_cost,
            expedited_fee=expedited_fee
        ) 
        db.add(order)
        await db.flush()

        # 7. make order content case
        content = OrderContent(
            order_id=order.id,
            general_situation=order_data.general_situation,
            specific_question=order_data.specific_question,
            reply_content=""
        )
        db.add(content)
        
        # 8. make transaction case
        tran = Transaction(
            user_id = current_user.id,
            detail = existing_advisor_service.service_type + " reading",
            credit = total_cost 
        )
        db.add(tran)

        # stmt = select(Advisor).where(Advisor.id == order_data.advisor_id).with_for_update()
        # advisor = (await db.execute(stmt)).scalars().first()
        # advisor.reading_counts += 1
        await db.commit()
        stmt = (
            select(Order)
            .options(selectinload(Order.content))
            .where(Order.id == order.id)
        )
        order = (await db.execute(stmt)).scalars().first()
        await set_order_cache(redis, order)
        return order
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        ) 

@router.put("/orders/expedit/{order_id}", response_model=OrderOut)
async def expedit_order(
    order_id: int,
    current_user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db),
    redis=Depends(get_redis)
):
    stmt = select(Order).where(Order.id == order_id)
    order = (await db.execute(stmt)).scalars().first()
    if order is None:
        raise HTTPExcetion(
            status_code = status.HTTP_404_NOT_FOUND,
            detail = "This order not exists."
        )
    if order.user_id != current_user.id:
        raise HTTPException(
            status_code = status.HTTP_403_FORBIDDEN,
            detail = "You can't expedit an order which don't belong to you."
        )
    
    if order.status != StatusType.pending:
        raise HTTPException(
            status_code = status.HTTP_400_BAD_REQUEST,
            detail = "This order isn't be cancelled."
        )
    if order.is_expedited:
        raise HTTPException(
            status_code = status.HTTP_400_BAD_REQUEST,
            detail = "This order has been expedited."
        )
    user_stmt = select(User).where(User.id == current_user.id)
    user = (await db.execute(user_stmt)).scalars().first()

    expedited_fee = Decimal('0.5') * order.snap_shot_price
    order.is_expedited = True
    order.expedited_fee += expedited_fee
    order.actual_paid += expedited_fee
    user.coin -= expedited_fee
    tran = Transaction(
        user_id = current_user.id, 
        detail = "Speed Up Order",
        credit =  expedited_fee
    )
    db.add(tran)

    await db.commit()
    stmt = (
        select(Order)
        .options(selectinload(Order.content))
        .where(Order.id == order.id)
    )
    order = (await db.execute(stmt)).scalars().first()
    await delete_order_cache(redis, order)
    return order
@router.get("/orders", response_model=OrderListOut)
async def list_order(
    list_data: OrderListQuery,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    # get list of advisor
    stmt = select(Order).options(selectinload(Order.content)).where(Order.user_id == current_user.id)
    # stmt = stmt.outerjoin(OrderContent, Order.id == OrderContent.order_id)
    if list_data.service_type:
        stmt = stmt.where(Order.snap_shot_type == list_data.service_type)

    if list_data.keyword:
        like_patern = f"%{list_data.keyword}"
        stmt = stmt.where(
            or_(
                OrderContent.general_situation.ilike(like_patern),
                OrderContent.specific_question.ilike(like_patern),
                OrderContent.reply_content.ilike(like_patern)
            )
        )
    
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0
    # divide page
    offset = (list_data.page - 1) * list_data.page_size
    stmt = (
        stmt.order_by(desc(Order.created_at))
        .offset(offset)
        .limit(list_data.page_size)
    )
    result = await db.execute(stmt)
    orders = result.scalars().all()
    
    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "order_list": orders
    }
    # return orders 

@router.put("/order/advisor", response_model=OrderOut)
async def answer_order(
    order_data: OrderAdvisorIn,
    current_user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db),
    redis=Depends(get_db) 
):
    if not current_user.is_advisor:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not advisor"
        )
    try:
        # 1.lock order:select actual paid coin and update status
        stmt = select(Order).where(Order.id == order_data.id).with_for_update()
        order = (await db.execute(stmt)).scalars().first()
        if not order:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = "Order not exists"
            )
        
        if order.status != StatusType.pending:
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "The order can't be replied"
            )
       
        stmt = select(Advisor).where(order.advisor_id == Advisor.id)
        advisor = (await db.execute(stmt)).scalars().first()
        if advisor.user_id != current_user.id:
            raise HTTPException(
                status_code = status.HTTP_403_FORBIDDEN,
                detail = "You can't reply this order"
            )
        order.status = StatusType.completed
        order.replied_at = datetime.now()
        coin = Decimal('0.9') * order.actual_paid

        # 2.lock user:update coin
        stmt = select(User).where(User.id == current_user.id).with_for_update()
        user = (await db.execute(stmt)).scalars().first()
        user.coin += coin

        #2.5 update advisor's complete_counts and on_time rate
        stmt = select(Advisor).where(Advisor.id == order.advisor_id)
        advisor = (await db.execute(stmt)).scalars().first()
        total_hours = float(advisor.response_hours * advisor.complete_counts)
        response_hours = (datetime.now() - order.created_at).total_seconds() / 3600.0
        total_hours += response_hours 
        advisor.complete_counts += 1
        advisor.reading_counts += 1
        on_time_rate = advisor.complete_counts / advisor.reading_counts
        advisor.on_time_rate = round(on_time_rate, 2)
        advisor.response_hours = round(total_hours / advisor.complete_counts, 2)

        # 3.lock order content:update reply content
        stmt = select(OrderContent).where(order.id == OrderContent.order_id).with_for_update()
        content = (await db.execute(stmt)).scalars().first()
        content.reply_content = order_data.reply_content
        await db.commit()
        stmt = select(Order).options(selectinload(Order.content)).where(Order.id == order.id)
        order = (await db.execute(stmt)).scalars().first()

        await delete_order_cache(redis, order)
        return order
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
@router.post("/order/review", response_model=ReviewOut)
async def create_review(
    request: Request,
    review_data: ReviewIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="users")
    log_ctx.info("Review operation begins.")

    stmt = select(Order).where(Order.id == review_data.order_id)
    order = (await db.execute(stmt)).scalars().first()
    if not order:
        log_ctx.warning("The order not exists.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The order isn't existing"
        ) 
    if order.user_id != current_user.id:
        log_ctx.warning("The order's user_id not equal to current_id.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can't review this order"
        )
    if order.status != StatusType.completed:
        log_ctx.warning("The order has not been completed.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The order hasn't been completed."
        )
    stmt = select(Review).where(order.id == Review.order_id)
    existing_review = (await db.execute(stmt)).scalars().first()
    if existing_review:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You has reviewed this order."
        )
    log_ctx.info("Create review case.")
    review = Review (
        order_id = order.id ,
        review_content = review_data.review_content,
        rating = review_data.rating,
        service_type = order.snap_shot_type,
        review_at = datetime.now()
    )
    stmt = select(Advisor).where(order.advisor_id == Advisor.id)
    advisor = (await db.execute(stmt)).scalars().first()
    comment_counts = advisor.comment_counts
    average_rating = (advisor.rating * comment_counts + review_data.rating) / (comment_counts + 1)
    advisor.rating = format(average_rating, ".2f")
    advisor.comment_counts += 1
    try:
        db.add(review)
        await db.commit()
        await db.flush()
        await db.refresh(review)
    except Exception as e:
        log_ctx.error(f"Review fail:{str(e)}")
        await db.rollback()
        raise e
    log_ctx.info("Put a user_name field.")
    review.user_name = current_user.name
    log_ctx.success("Review successful.")
    return review

@router.get("/order/reviewList", response_model=ReviewListOut)
async def get_review_list(
    list_data: ReviewListIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    logger.info(list_data)
    # get list of review
    base_join = (Order, Review.order_id == Order.id)
    filter_condition = (Order.advisor_id == list_data.advisor_id)
    count_stmt = (
        select(func.count())
        .select_from(Review)
        .join(*base_join)
        .where(filter_condition)
    )
    total = await db.scalar(count_stmt) or 0
    offset = (list_data.page - 1) * list_data.page_size

    stmt = (
        select(Review)
        .join(*base_join)
        .where(filter_condition)
        .order_by(Review.review_at.desc())
        .offset(offset)
        .limit(list_data.page_size)
    )
    result = await db.execute(stmt)
    reviews = result.scalars().all()
    
    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "review_list": reviews
    }

@router.put("/order/reward", response_model=UserOut)
async def reward_advisor(
    reward_data: UserRewardIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Order).where(reward_data.order_id == Order.id)
    result = await db.execute(stmt)
    order = result.scalars().first()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The order isn't existing"
        )
    if order.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can't tip this order"
        )
    if order.status != StatusType.completed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You can't tip not completed order."
        )
    try:     
        tip_amount = Decimal(str(reward_data.tip_coin))
        payer_stmt = select(User).where(current_user.id == User.id).with_for_update()
        payer = (await db.execute(payer_stmt)).scalars().first()
        if payer.coin < tip_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No sufficient funds."
            )

        receiver_stmt = (
            select(User)
            .join(Advisor, Advisor.user_id == User.id)
            .where(Advisor.id == order.advisor_id)
        )
        receiver = (await db.execute(receiver_stmt)).scalars().first()
        if not receiver:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Advisor user account not found"
            )
        payer.coin -= tip_amount
        receiver.coin += tip_amount
        tran = Transaction(
            user_id = current_user.id,
            detail = "Tip",
            credit = reward_data.tip_coin 
        )
        db.add(tran)
        await db.commit()
        stmt = select(User).where(current_user.id == User.id)
        payer = (await db.execute(stmt)).scalars().first()
        return payer
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(          
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Transaction failed:{str(e)}'
         )


@router.get("/order/{order_id}", response_model=OrderOut)
async def get_order_by_id(
    order_id: int,
    current_user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db),
    redis=Depends(get_redis)
):
    key = get_order_key(order_id)
    cached_data = await redis.get(key)
    if cached_data:
        logger.info("get orders from cache")
        return json.loads(cached_data)

    stmt = select(Order).options(selectinload(Order.content)).where(Order.id == order_id)
    order = (await db.execute(stmt)).scalars().first()
    if not order:
        raise HTTPException (
            status_code = status.HTTP_404_NOT_FOUND,
            detail = "订单不存在"
        )
    if order.user_id != current_user.id:
        raise HTTPException( 
            status_code = status.HTTP_403_FORBIDDEN,
            detail = "You can't get this order."
        )
    await set_order_cache(redis, order)
    return order


@router.put("/order/{order_id}", response_model=OrderOut)
async def cancell_order(
    order_id: int,
    current_user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db),
    redis=Depends(get_redis)
):
    try: 
        stmt = select(Order).where(Order.id == order_id)
        order = (await db.execute(stmt)).scalars().first()
        if not order:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = "This order not exists"
            )
        if order.status != StatusType.pending:
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "This order isn't be cancelled."
            )
        if order.user_id != current_user.id:
            raise HTTPException(
                status_code = status.HTTP_403_FORBIDDEN,
                detail = "You can't cancelled this order."
            )
        user_stmt = select(User).where(User.id == current_user.id)
        user = (await db.execute(user_stmt)).scalars().first()
        order.status = StatusType.cancelled
        tran = Transaction(
            user_id = current_user.id, 
            detail = "Cancelled order refund",
            credit =  order.actual_paid
        )
        db.add(tran)
        if order.is_expedited:
            user.coin += order.expedited_fee
            order.refunded_amount += order.expedited_fee
            order.actual_paid -= order.expedited_fee
            order.expedited_fee = 0
        user.coin += order.actual_paid
        order.refunded_amount += order.actual_paid
        order.actual_paid = 0

        # stmt = select(Advisor).where(Advisor.id == order.advisor_id)
        # advisor = (await db.execute(stmt)).first().scalars()
        # advisor.reading_counts -= 1
        await db.commit()
        stmt = (
            select(Order)
            .options(selectinload(Order.content))
            .where(Order.id == order.id)
        )
        order = (await db.execute(stmt)).scalars().first()
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        raise e
    await delete_order_cache(redis, order)
    return order

