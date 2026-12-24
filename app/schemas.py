from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models import SharePermission


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str


class DocumentCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    content_html: str | None = None


class DocumentOut(BaseModel):
    id: int
    title: str
    content_html: str
    role: str  # "owner" | "editor" | "viewer"
    owner_email: str
    updated_at: datetime


class ShareCreate(BaseModel):
    user_email: EmailStr
    permission: SharePermission


class ShareUpdate(BaseModel):
    permission: SharePermission


class ShareOut(BaseModel):
    id: int
    user_email: str
    permission: SharePermission
