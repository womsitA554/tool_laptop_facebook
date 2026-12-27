"""Pydantic request and response models."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

LaptopStatus = Literal["available", "deposited", "sold"]
ScheduleStatus = Literal["pending", "prepared", "posted", "awaiting_approval", "skipped"]
PostOutcome = Literal["posted", "awaiting_approval", "skipped"]


class LaptopBase(BaseModel):
    sku: str = Field(default="", max_length=50)
    auto_sku: bool = False
    name: str = Field(..., min_length=1, max_length=200)
    brand: str = ""
    cpu: str = ""
    ram: str = ""
    storage: str = ""
    gpu: str = ""
    screen: str = ""
    condition_text: str = ""
    price_vnd: int = Field(default=0, ge=0)
    warranty: str = ""
    location: str = ""
    contact_note: str = ""
    image_dir: str = ""
    photo_batch_key: str = ""
    highlights: str = ""
    status: LaptopStatus = "available"


class AuthCredentials(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: str = Field(default="", max_length=80)


class LoginCredentials(BaseModel):
    username: str = Field(..., min_length=1, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class LaptopCreate(LaptopBase):
    pass


class LaptopUpdate(BaseModel):
    sku: Optional[str] = Field(default=None, max_length=50)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    brand: Optional[str] = None
    cpu: Optional[str] = None
    ram: Optional[str] = None
    storage: Optional[str] = None
    gpu: Optional[str] = None
    screen: Optional[str] = None
    condition_text: Optional[str] = None
    price_vnd: Optional[int] = Field(default=None, ge=0)
    warranty: Optional[str] = None
    location: Optional[str] = None
    contact_note: Optional[str] = None
    image_dir: Optional[str] = None
    highlights: Optional[str] = None
    status: Optional[LaptopStatus] = None


class GroupBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    url: str = Field(..., min_length=1, max_length=500)
    category: str = ""
    requires_approval: bool = False
    allow_price: bool = True
    allow_phone_link: bool = True
    cooldown_hours: int = Field(default=48, ge=0, le=720)
    banned_keywords: str = ""
    notes: str = ""
    is_active: bool = True


class GroupCreate(GroupBase):
    pass


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    url: Optional[str] = Field(default=None, min_length=1, max_length=500)
    category: Optional[str] = None
    requires_approval: Optional[bool] = None
    allow_price: Optional[bool] = None
    allow_phone_link: Optional[bool] = None
    cooldown_hours: Optional[int] = Field(default=None, ge=0, le=720)
    banned_keywords: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class TemplateBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    style: str = ""
    body: str = Field(..., min_length=1)
    is_active: bool = True


class TemplateCreate(TemplateBase):
    pass


class TemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    style: Optional[str] = None
    body: Optional[str] = Field(default=None, min_length=1)
    is_active: Optional[bool] = None


class ScheduleCreate(BaseModel):
    laptop_id: int
    group_id: int
    template_id: Optional[int] = None
    scheduled_at: str = Field(..., min_length=10)
    prepared_caption: str = ""


class ScheduleUpdate(BaseModel):
    scheduled_at: Optional[str] = None
    template_id: Optional[int] = None
    prepared_caption: Optional[str] = None
    status: Optional[ScheduleStatus] = None


class SmartGenerateRequest(BaseModel):
    laptop_ids: list[int] = Field(..., min_length=1)
    group_ids: list[int] = Field(..., min_length=1)
    start_at: Optional[str] = None
    interval_minutes: int = Field(default=15, ge=5, le=240)
    max_posts: int = Field(default=6, ge=1, le=30)
    respect_cooldown: bool = True
    respect_daily_limit: bool = True


class CompletePostRequest(BaseModel):
    outcome: PostOutcome = "posted"
    post_url: str = ""
    caption_override: Optional[str] = None


class RenderPreviewRequest(BaseModel):
    laptop_id: int
    group_id: Optional[int] = None
    template_id: Optional[int] = None
    custom_caption: Optional[str] = None
    scheduled_at: Optional[str] = None


class SettingsUpdate(BaseModel):
    values: dict[str, str]
