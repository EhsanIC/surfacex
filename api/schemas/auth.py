"""Pydantic models for the dashboard login."""

from pydantic import BaseModel


class LoginIn(BaseModel):
    username: str
    password: str
