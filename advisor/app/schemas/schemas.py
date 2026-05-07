from typing import List, Optional
from pydantic import Field, EmailStr, BaseModel, ConfigDict, field_validator, PastDate, HttpUrl
from pydantic_extra_types.phone_numbers import PhoneNumber
from email_validator import validate_email, EmailNotValidError
from enum import Enum
from decimal import Decimal
from datetime import datetime, date

from app.models.models import Gender, ServiceType, AdvisorStatus, StatusType

# camel model: to make 
def to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(part.capitalize() for part in parts[1:])

class CamelModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        alias_generator=to_camel,
    ) 

# user related models
class UserRegisterIn(BaseModel):
    email: EmailStr
    phone: PhoneNumber
    password: str = Field(min_length=3, max_length=20, pattern=r'^[a-zA-Z0-9_-]+$') 
    name: str = Field(min_length=3, max_length=20, pattern=r'^[a-zA-Z0-9_-]+$') 
    @field_validator('email')
    @classmethod
    def validate_real_mail(cls, v: str) -> str:
        try:
            email_info = validate_email(v, check_deliverability=True)
            return email_info.normalized
        except EmailNotValidError as e:
            raise ValueError(f"Unvalid email:{str(e)}")
class UserLoginIn(BaseModel):
    phone: PhoneNumber 
    password: str

class TokenOut(CamelModel):
    access_token: str
    token_type: str="bearer"

class UserOut(CamelModel):
    id: int 
    email: str
    name: str
    phone: Optional[str] = None
    gender: Gender
    date_of_birth: Optional[date] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    is_advisor: bool
    coin: float
    created_at: datetime
    updated_at: datetime

class UserUpdateIn(CamelModel):
    name: Optional[str] = Field(None, min_length=3, max_length=20)
    gender: Optional[Gender] = None
    date_of_birth: Optional[PastDate] = None
    bio: Optional[str] = Field(None, max_length=200)
    avatar_url: Optional[HttpUrl] = None

class UserCoinOut(BaseModel):
    id: int
    name: Optional[str] = None
    coin: float
    
class UserCoinIn(CamelModel):
    is_paid: Optional[bool] = False
    number: Decimal = Field(gt=0, le=10000, decimal_places=2)

class UserRewardIn(CamelModel):
    order_id: int
    tip_coin: Decimal = Field(gt=0, le=100, decimal_places=2)

# advisor service  related models
class AdvisorServiceIn(CamelModel):
    service_type: ServiceType
    is_enabled: bool
    price_cents: Decimal = Field(gt=0, le=10000000, decimal_places=2) 

class AdvisorServiceOut(CamelModel):
    service_type: ServiceType
    is_enabled: bool
    price_cents: Decimal = Field(gt=0, le=10000000, decimal_places=2) 

# advisor related models
class AdvisorRegisterIn(CamelModel):
    display_name: str = Field(min_length=3, max_length=20)
    headline: Optional[str] = Field(None, max_length=50)
    about_me: Optional[str] = Field(None, max_length=200)
    work_experience_year: Optional[int] = 0
    services: Optional[List[AdvisorServiceIn]] = None

class AdvisorOut(CamelModel):
    id: int 
    user_id: int
    display_name: str
    headline: Optional[str] = None
    about_me: Optional[str] = None
    work_experience_year: int
    reading_counts: int
    complete_counts: int
    comment_counts: int
    rating: float
    response_hours: float
    on_time_rate: float
    status: AdvisorStatus
    services: List[AdvisorServiceOut]
    avatar_url: Optional[HttpUrl] = None
    created_at: datetime
    updated_at: datetime

class AdvisorUpdateIn(CamelModel):
    display_name: Optional[str] = Field(None, min_length=3, max_length=20)
    headline: Optional[str] = Field(None, max_length=50)
    about_me: Optional[str] = Field(None, max_length=200)
    work_experience_year: Optional[int] = None
    status: Optional[AdvisorStatus] = None
    avatar_url: Optional[HttpUrl] = None
    services : Optional[List[AdvisorServiceIn]] = None

class AdvisorIdIn(BaseModel):
    id: int

class AdvisorListQuery(CamelModel):
    page: int = 1
    page_size: int = 20
    service_type: Optional[ServiceType] = None
    keyword: Optional[str] = Field(None, max_length=50)
    status: Optional[AdvisorStatus] = None

class AdvisorListOut(CamelModel):
    page: int
    page_size: int
    total: int
    advisor_list: List[AdvisorOut]

# order related models
class OrderUserIn(CamelModel):
    advisor_id: int
    service_id: int
    is_expedited: Optional[bool] = False
    general_situation: str = Field(max_length=5000) 
    specific_question: str = Field(max_length=300)

class OrderOut(CamelModel):
    id: int
    user_id: int
    advisor_id: int
    service_id: int
    status: StatusType
    created_at: datetime
    replied_at: Optional[datetime] = None
    snap_shot_type: ServiceType
    snap_shot_price: Decimal 
    is_expedited: bool
    expedited_fee: float
    refunded_amount: float
    actual_paid: float
    general_situation: Optional[str] = None
    specific_question: Optional[str] = None
    reply_content: Optional[str] = None

class OrderListQuery(CamelModel):
    page: int = 1
    page_size: int = 20
    service_type: Optional[ServiceType] = None
    keyword: Optional[str] = None
class OrderListOut(CamelModel):
    page: int 
    page_size: int
    total: int 
    order_list: List[OrderOut]

class OrderAdvisorIn(CamelModel):
    id: int
    reply_content: str = Field(max_length=5000)

# review related models
class ReviewIn(CamelModel):
    order_id: int
    rating: Decimal = Field(5.0, gt=0, le=5.0, decimal_places=2) 
    review_content: str = Field(max_length=500)

class ReviewOut(CamelModel):
    rating: float
    review_content: str
    user_name: Optional[str] = "username"
    review_at: datetime
    service_type: ServiceType  
    
class ReviewListIn(CamelModel):
    advisor_id: int
    page: Optional[int] = 1
    page_size: Optional[int] = 20
class ReviewListOut(CamelModel):
    page: int
    page_size: int
    total: int
    review_list: List[ReviewOut]

# transaction related models
class UserTranIn(CamelModel):
    page: Optional[int] = 1
    page_size: Optional[int] = 20

class TranOut(CamelModel):
    detail: str
    tran_time: datetime
    credit: Decimal 

class UserTranOut(CamelModel):
    page: int
    page_size: int
    total: int
    transaction_list: List[TranOut]
# follow related models
class FollowIn(CamelModel):
    advisor_id: int

class FollowListIn(CamelModel):
    page: Optional[int] = 1
    page_size: Optional[int] = 10

class FollowOut(CamelModel):
    advisor_id: int
    about_me: str
    display_name: str
    avatar_url: str 

class FollowListOut(CamelModel):
    page: int
    page_size: int
    total: int
    follow_list: List[FollowOut]
    
class FollowerListIn(CamelModel):
    page: Optional[int] = 1
    page_size: Optional[int] = 20

class FollowerOut(CamelModel):
    user_id: int
    bio: str
    name: str
    avatar_url: str

class FollowerListOut(CamelModel):
    page: int 
    page_size: int
    total: int
    follower_list: List[FollowerOut]
