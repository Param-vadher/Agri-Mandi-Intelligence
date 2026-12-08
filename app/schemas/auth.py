"""Pydantic schemas for authentication, registration, profile, and password reset."""

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["farmer", "trader"] = "farmer"
    phone: Optional[str] = Field(default=None, max_length=20)
    state_preference: Optional[str] = Field(default=None, max_length=64)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        cleaned = v.strip()
        if not re.match(r"^[A-Za-z0-9_.-]{3,40}$", cleaned):
            raise ValueError("Username may only contain letters, digits, underscores, dots, and hyphens.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str) -> str:
        return v.strip()


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    phone: Optional[str] = None
    preferred_language: str
    preferred_theme: str
    state_preference: Optional[str] = None
    roles: List[str]
    primary_role: str
    is_active: bool


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    state_preference: Optional[str] = Field(default=None, max_length=64)
    preferred_language: Literal["en", "hi", "gu"] = "en"
    preferred_theme: Literal["light", "dark", "system"] = "light"


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)
