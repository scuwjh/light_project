from fastapi import APIRouter, Depends, HTTPException, status, Request
from loguru import logger
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, or_, distinct, delete, and_
from sqlalchemy.orm import selectinload
from app.core.core import get_db
from app.core.redis import get_redis
from app.utils.auth import hash_password, verify_password, create_access_token, get_current_user
from app.models.models import User, Advisor, AdvisorService, Gender, ServiceType, Transaction, Follow
from app.schemas.schemas import (
    UserOut,
    UserRegisterIn,
    UserUpdateIn,
    UserLoginIn,
    UserCoinIn,
    UserCoinOut,
    UserTranIn,
    UserTranOut,
    TokenOut,
    UserRewardIn,
    FollowIn,
    FollowListIn,
    FollowOut,
    FollowListOut,
    AdvisorOut,
    AdvisorIdIn
) 
# make basic routers
router = APIRouter(prefix="/api", tags=["basic api"])

@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserRegisterIn,
    request: Request,
    db: AsyncSession=Depends(get_db),
):
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="register")
    log_ctx.info("Register operation begins")
    # check email used or not
    log_ctx.info("Check email.")
    if user_data.email:
        stmt = select(User).where(User.email == user_data.email)
        result = await db.execute(stmt)
        existing_email = result.scalars().first()
        if existing_email:
            log_ctx.warning("Email has been used.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="email has been used"
            )

    # check phone used or not
    log_ctx.info("Check phone number.")
    if user_data.phone:
        stmt = select(User).where(User.phone == user_data.phone)
        result = await db.execute(stmt)
        existing_phone = result.scalars().first()
        if existing_phone:
            log_ctx.warning("Phone number has been used.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="phone has been used."
            )
    log_ctx.info("Create a user case.")
    user = User(
        email=user_data.email,
        phone=user_data.phone,
        password_hash=hash_password(user_data.password),
        name=user_data.name,
        gender=Gender.unspecified
    )
    db.add(user)
    try:
        await db.commit()
        await db.refresh(user)
    except Exception as e:
        await db.rollback()
        log_ctx.error(f"Register fails:{e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

    log_ctx.success("Create user successful.")
    return user

@router.post("/auth/login", response_model=TokenOut)
async def login(login_data:UserLoginIn, request: Request, db: AsyncSession=Depends(get_db),):
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="login")
    log_ctx.info("Login operation begins.")
    stmt = select(User).where(User.phone == login_data.phone, User.is_active == True)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if user is None:
        log_ctx.warning("User not exists")
        raise HTTPException(
            status_code=statux.HTTP_NOT_FOUND,
            detail="User not exists."
        )
    if not verify_password(login_data.password, user.password_hash):
        log_ctx.warning("Wrong phone or password.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="wrong phone or password"
        )
    access_token = create_access_token(str(user.id))
    log_ctx.success("Login successful.")
    return TokenOut(accessToken=access_token)

@router.get("/user/me", response_model=UserOut)
async def get_current_user_info(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="users")
    log_ctx.info("Get current user info operation begins.")
    return current_user


@router.put("/user/me", response_model=UserOut, )
async def update_current_user_info(
    request: Request,
    user_data: UserUpdateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
):
    
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="users")
    log_ctx.info("Update current user info operation begins.")

    # just update part fields
    update_data = user_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(current_user, field, value)

    try:
        await db.commit()
        await db.refresh(current_user)
    except Exception as e:
        log_ctx.error(f"Update error:{str(e)}")
        await db.rollback()
        raise e
    log_ctx.success("Update user successful.")
    return current_user

@router.get("/user/advisor", response_model=AdvisorOut)
async def get_advisor_by_id(
    request: Request,
    advisor_data: AdvisorIdIn = Depends(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    
    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="users")
    log_ctx.info("Get advisor by id operation begins.")

    stmt = select(Advisor).options(selectinload(Advisor.services)).where(Advisor.id == advisor_data.id)
    result = await db.execute(stmt)
    advisor = result.scalars().first()
    if advisor is None:
        log_ctx.warning("Advisor not exists.")
        raise HTTPException (
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Advisor with id{advisor_data.id} isnt found"
        )
    return advisor

@router.put("/user/deposit", response_model=UserCoinOut)
async def deposit_coin(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    paid_data: UserCoinIn = Depends()
):

    req_id = getattr(request.state, "req_id", "unknown")
    log_ctx = logger.bind(req_id=req_id, tag="users")
    log_ctx.info("Deposit operation begins.")
    try:
        stmt = select(User).where(current_user.id == User.id)
        user = (await db.execute(stmt)).scalars().first()
        if paid_data.is_paid:
            log_ctx.info("Paid successful and deposit.")
            user.coin += Decimal(str(paid_data.number))
        else:
            log_ctx.warning("Paid fails.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="paid fail, please retry"
            )
        log_ctx.info("Store transaction info.")
        tran = Transaction(
            user_id = current_user.id,
            detail = "deposit",
            credit = paid_data.number
        )
        db.add(tran)
        log_ctx.success("Store transaction successful.")
        await db.commit()
        await db.refresh(user)
    except HTTPException:
        log_ctx.error("There are some exception about http.")
        await db.rollback()
        raise
    except Exception as e:
        log_ctx.error(f"Deposit fails:{str(e)}")
        await db.rollback()
        raise e
    return user


@router.post("/user/follow")
async def follow_advisor(
    follow_data: FollowIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db), 
):
    stmt = select(Advisor).where(Advisor.id == follow_data.advisor_id)
    advisor = (await db.execute(stmt)).scalars().first()
    
    if advisor is None:
        raise HTTPException(
            status_code = status.HTTP_404_NOT_FOUND,
            detail = "The advisor not exists"
        )
    if advisor.user_id == current_user.id:
        raise HTTPException(
            status_code = status.HTTP_400_BAD_REQUEST,
            detail = "You can't follow yourself."
        )


    follow_stmt = select(Follow).where(Follow.user_id == current_user.id, Follow.advisor_id == follow_data.advisor_id)
    existing_follow = (await db.execute(follow_stmt)).scalars().first()
    message = "msg"
    if existing_follow is None:
        follow = Follow(
            user_id = current_user.id,
            advisor_id = follow_data.advisor_id,
            is_active = True
        )
        message = f"Follow advisor {follow_data.advisor_id} follow success."
        db.add(follow)
        await db.flush()
    else:
        if existing_follow.is_active:
            existing_follow.is_active = False
            message = f"Cancell following advisor success."
        else:
            existing_follow.is_active = True
            message = f"Follow advisor {follow_data.advisor_id} follow success"
    await db.commit()
    return {
        "message": message
    }

@router.get("/user/followList", response_model=FollowListOut)
async def get_follow_list(
    list_data: FollowListIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    
    # get list of follow 
    base_join = (Advisor, Follow.advisor_id == Advisor.id)
    filter_condition = and_(Follow.user_id == current_user.id, Follow.is_active == True)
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
        .options(selectinload(Follow.advisor))
        .order_by(Follow.updated_at.desc())
        .offset(offset)
        .limit(list_data.page_size)
    )
    result = await db.execute(stmt)
    follows = result.scalars().all()
    if follows is None:
        raise HTTPException(
            status_code = status.HTTP_400_BAD_REQUEST,
            detail = "no follows"
        )
    follow_list = []
    for item in follows:
        if item.advisor:
            follow_list.append({
                "advisor_id": item.advisor_id,
                "avatar_url": item.advisor.avatar_url or "default avatar url",
                "display_name": item.advisor.display_name,
                "about_me": item.advisor.about_me
            })
    
    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "follow_list": follow_list
    }



@router.get("/user/transaction", response_model=UserTranOut)
async def get_transaction_detail(
    list_data: UserTranIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    offset = (list_data.page - 1) * list_data.page_size
    stmt = (
        select(Transaction)
        .where(Transaction.user_id == current_user.id)
        .order_by(Transaction.tran_time.desc())
        .offset(offset)
        .limit(list_data.page_size)
    )
    result = await db.execute(stmt)
    transactions = result.scalars().all()

    count_stmt = (
        select(func.count())
        .select_from(Transaction)
        .where(Transaction.user_id == current_user.id)
    )
    total = await db.scalar(count_stmt) or 0

    return {
        "page": list_data.page,
        "page_size": list_data.page_size,
        "total": total,
        "transaction_list": transactions
    }
