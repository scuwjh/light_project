from datetime import datetime, date
from enum import Enum
from typing import List, Optional

from sqlalchemy import (
    Column,
    BigInteger,
    Integer,
    String,
    Date,
    DateTime,
    Text,
    Boolean,
    DECIMAL,
    ForeignKey,
    Enum as SAEnum,
    UniqueConstraint
)

from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class Gender(str, Enum):
    male = "male"
    female = "female"
    unspecified = "unispecied"

class AdvisorStatus(str, Enum):
    in_service = "in_service"
    out_of_service = "out_of_service"
    all_type = "all_type"

class ServiceType(str, Enum):
    text = "text"
    audio = "audio"
    video = "video"
    chat = "chat" 
    all_type = "all_type"

class StatusType(str, Enum):
    pending = "pending"
    completed = "completed"
    expired = "expired"
    cancelled = "cancelled"

class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    email = Column(String(255), nullable=False)
    phone = Column(String(32), unique=True, nullable=True)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(64), nullable=False)
    gender = Column(SAEnum(Gender), default=Gender.unspecified, nullable=False)
    date_of_birth = Column(Date, nullable=True)
    coin = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    bio = Column(String(200), nullable=True)
    avatar_url = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_advisor = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    advisor = relationship("Advisor", back_populates="user", uselist=False)
    order = relationship("Order", back_populates="user")
    transaction = relationship("Transaction", back_populates="user")
    follow = relationship("Follow", back_populates="user")

class Advisor(Base):
    __tablename__ =  "advisors"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, unique=True)
    display_name = Column(String(64), nullable=False)
    headline = Column(String(128), nullable=True)
    about_me = Column(Text, nullable=True)
    work_experience_year = Column(Integer, default=0, nullable=False)
    reading_counts = Column(Integer, default=0, nullable=False)
    complete_counts = Column(Integer, default=0, nullable=False)
    rating = Column(DECIMAL(3, 2), default=0.00, nullable=False)
    response_hours = Column(DECIMAL(5, 2), default=0.00, nullable=False)
    on_time_rate = Column(DECIMAL(5, 2), default=0.00, nullable=False)
    status = Column(SAEnum(AdvisorStatus), default=AdvisorStatus.out_of_service, nullable=False)
    avatar_url = Column(String(255), nullable=True)
    comment_counts = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    user = relationship("User", back_populates="advisor")
    services = relationship("AdvisorService", back_populates="advisor", cascade="all, delete-orphan")
    order = relationship("Order", back_populates="advisor")
    follow = relationship("Follow", back_populates="advisor")

class AdvisorService(Base):
    __tablename__ = "advisor_services"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    advisor_id = Column(BigInteger, ForeignKey("advisors.id"), nullable=False)
    service_type = Column(SAEnum(ServiceType), nullable=False)
    is_enabled = Column(Boolean, default=False, nullable=False)
    price_cents = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    advisor = relationship("Advisor", back_populates="services")
    order = relationship("Order", back_populates="services")
    __table_args__ = (
        UniqueConstraint("service_type", "advisor_id", name="uq_service_type_advisor"),
    )   

class Order(Base):
    __tablename__ = "orders"

    id = Column(BigInteger, primary_key = True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    advisor_id = Column(BigInteger, ForeignKey("advisors.id"), nullable=False)
    service_id = Column(BigInteger, ForeignKey("advisor_services.id"), nullable=False)
    status = Column(SAEnum(StatusType), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    replied_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    snap_shot_type = Column(SAEnum(ServiceType), nullable=False)
    snap_shot_price = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    is_expedited = Column(Boolean, default=False, nullable=False)
    expedited_fee = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    refunded_amount = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    actual_paid = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    
    content = relationship("OrderContent", back_populates="order", cascade="all, delete-orphan", uselist=False)
    user = relationship("User", back_populates="order")
    advisor = relationship("Advisor", back_populates="order")
    services = relationship("AdvisorService", back_populates="order")
    review = relationship("Review", back_populates="order", cascade="all, delete-orphan", uselist=False)

    @property
    def general_situation(self):
        return self.content.general_situation if self.content else None
    @property
    def specific_question(self):
        return self.content.specific_question if self.content else None
    @property
    def reply_content(self):
        return self.content.reply_content if self.content else None

class OrderContent(Base):
    __tablename__ = "order_content"

    order_id = Column(BigInteger, ForeignKey("orders.id"), primary_key=True, nullable=False)
    general_situation = Column(Text, nullable=True)
    specific_question = Column(Text, nullable=True)
    reply_content = Column(Text, nullable=True)
    
    order = relationship("Order", back_populates="content")

class Review(Base):
    __tablename__ = "reviews"

    order_id = Column(BigInteger, ForeignKey("orders.id"), primary_key=True, nullable=False)
    review_content = Column(Text, nullable=True)
    rating = Column(DECIMAL(2, 2), default=5.00, nullable=False)
    tip_coin = Column(DECIMAL(12, 2), default=0.00, nullable=False)
    review_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    service_type = Column(SAEnum(ServiceType), nullable=False)

    order = relationship("Order", back_populates="review")

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    tran_time = Column(DateTime, default=datetime.utcnow, nullable=False)
    detail = Column(Text, nullable=True)
    credit = Column(DECIMAL(12, 2), default=0.00, nullable=False)

    user = relationship("User", back_populates="transaction")

    @property
    def user_name(self):
        return self.user.name if self.user else None

class Follow(Base):
    __tablename__ = "user_follow_advisor"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    advisor_id = Column(BigInteger, ForeignKey("advisors.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="follow")
    advisor = relationship("Advisor", back_populates="follow")
    
    @property
    def about_me(self):
        return self.advisor.about_me if self.advisor else None
    @property
    def display_name(self):
        return self.advisor.display_name if self.advisor else None
    @property
    def avatar_url(self):
        return  self.advisor.avatar_url if self.advisor else None

    @property
    def bio(self):
        return self.user.bio if self.user else None
    def name(self):
        return self.user.name if self.user else None
    def avatar_url(self):
        return self.user.avatar_url if self.user else None
