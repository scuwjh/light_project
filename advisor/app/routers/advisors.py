from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, or_, distinct, delete, and_
from sqlalchemy.orm import selectinload
from app.core.core import get_db
from app.core.redis import get_redis
from app.utils.auth import get_current_user
from app.utils.cache import set_order_cache, delete_order_cache, get_order_key
from app.models.models import User, Advisor, AdvisorService, AdvisorStatus, Follow
from app.schemas.schemas import (
    AdvisorRegisterIn,
    AdvisorOut,
    AdvisorUpdateIn,
    AdvisorIdIn,
    AdvisorListQuery,
    FollowerListIn,
    FollowerListOut,
    AdvisorListOut
) 

router = APIRouter(prefix="/api", tags=["basic api"])
@router.get("/advisor/followerList", response_model=FollowerListOut)
async def get_follower_list(
    list_data: FollowerListIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Advisor).where(Advisor.user_id == current_user.id)
    advisor = (await db.execute(stmt)).scalars().first()
    if advisor is None:
        raise HTTPException(
            status_code= status.HTTP_403_FORBIDDEN,
            detail= "You are not advisor."
        )

    # get list of follower 
    base_join = (User, Follow.user_id == User.id)
    filter_condition = and_(Follow.advisor_id == advisor.id, Follow.is_active == True)
    count_stmt = (
        select(func.count())
        .select_from(Follow)
        .where(filter_condition)
    )
    total = await db.scalar(count_stmt) or 0
    offset = (list_data.page - 1) * list_data.page_size

    stmt = (
        select(Follow)
        .join(*base_join)
        .where(filter_condition)
        .options(selectinload(Follow.user))
        .order_by(Follow.updated_at.desc())
        .offset(offset)
        .limit(list_data.page_size)
    )
    result = await db.execute(stmt)
    followers = result.scalars().all()
    follower_list = []
    for item in followers:
        if item.user:
            follower_list.append({
                "user_id": item.user_id,
                "avatar_url": item.user.avatar_url or "default avatar url",
                "name": item.user.name,
                "bio": item.user.bio or "hello"
            })
    
    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "follower_list": follower_list
    }

@router.post("/advisors/register", response_model=AdvisorOut, status_code=status.HTTP_201_CREATED)
async def register_advisor(
    advisor_data: AdvisorRegisterIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    if current_user.is_advisor:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user has been advisor"
        )

    # check display_name was used or not
    stmt = select(Advisor).where(Advisor.display_name == advisor_data.display_name)
    result = await db.execute(stmt)
    existing_advisor = result.scalars().first()
    if existing_advisor:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="display name has been used"
        )

    # make advisor case
    advisor = Advisor(
        user_id=current_user.id,
        display_name=advisor_data.display_name,
        headline=advisor_data.headline,
        about_me=advisor_data.about_me,
        work_experience_year=advisor_data.work_experience_year or 0,
        status=AdvisorStatus.out_of_service
    )
    if advisor_data.services:
        advisor.services = [
            AdvisorService( 
                service_type = s.service_type,
                is_enabled = s.is_enabled,
                price_cents = s.price_cents
             ) for s in advisor_data.services
        ]

    # update user status
    current_user.is_advisor = True
    db.add(advisor)
    db.add(current_user)
    await db.commit()
    # add advisor service

    stmt = (
        select(Advisor)
        .options(selectinload(Advisor.services))
        .where(Advisor.id == advisor.id)
    )
    result = await db.execute(stmt)
    refreshed_advisor = result.scalars().first()
    return refreshed_advisor


@router.get("/advisors/me", response_model=AdvisorOut)
async def get_current_advisor_info(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not current_user.is_advisor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="the user isnt advisor"
         )
    advisor = (await db.execute(select(Advisor).where(Advisor.user_id == current_user.id))).scalars().first()
    if not advisor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUNS,
            detail="advisor not exist"
        )

@router.put("/advisor/me", response_model=AdvisorOut)
async def update_current_advisor_info(
    advisor_data: AdvisorUpdateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    
    if not current_user.is_advisor:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user isnt advisor"
        )

    advisor = (await db.execute(select(Advisor).where(Advisor.user_id == current_user.id))).scalars().first()
    if not advisor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="advisor not exist"
        )
    try:
        # just update part fields
        update_data = advisor_data.model_dump(exclude_unset=True, exclude={"services"})

        for field, value in update_data.items():
            setattr(advisor, field, value)

        if advisor_data.services is not None:
            del_stmt = delete(AdvisorService).where(AdvisorService.advisor_id == advisor.id)
            await db.execute(del_stmt)
            new_services = []
            for service_data in advisor_data.services:
                new_service = AdvisorService(
                    advisor_id=advisor.id,
                    service_type=service_data.service_type,
                    is_enabled=service_data.is_enabled,
                    price_cents=service_data.price_cents
                )
                new_services.append(new_service)
            if new_services:
                db.add_all(new_services)
        await db.commit()

        stmt = (
            select(Advisor)
            .options(selectinload(Advisor.services))
            .where(Advisor.id == advisor.id)
        )
        result = await db.execute(stmt)
        refreshed_advisor = result.scalars().first()
        return refreshed_advisor
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update advisor info: {str(e)}"
        )
@router.get("/advisors", response_model=AdvisorListOut)
async def list_advisor(
    list_data: AdvisorListQuery,
    db: AsyncSession = Depends(get_db)
):

    # get list of advisor
    stmt = select(Advisor).options(selectinload(Advisor.services))
    logger.info(f"status是：{list_data.status}")
    if list_data.status:
        stmt = stmt.where(Advisor.status == list_data.status)

    if list_data.keyword:
        like_patern = f"%{list_data.keyword}"
        stmt = stmt.where(
            or_(
                Advisor.display_name.ilike(like_patern),
                Advisor.headline.ilike(like_patern),
                Advisor.about_me.ilike(like_patern)
            )
        )
    if list_data.service_type:
        stmt = (
            stmt.join(AdvisorService)
            .where(
                AdvisorService.service_type == list_data.service_type,
                AdvisorService.is_enabled == True
            )
            .distinct()
        ) 

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0
    # divide page
    offset = (list_data.page - 1) * list_data.page_size
    stmt = (
        stmt.order_by(desc(Advisor.created_at))
        .offset(offset)
        .limit(list_data.page_size)
    )
    logger.info(f"查询条件{stmt}")     
    result = await db.execute(stmt)
    advisors = result.scalars().all()

    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "advisor_list": advisors
    }

