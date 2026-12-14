"""Pydantic models for the dashboard login."""

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)
