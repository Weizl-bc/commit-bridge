"""Request shapes shared by local API routes."""
from pydantic import BaseModel, Field


class SettingsInput(BaseModel):
    role: str
    share: str | None = None


class RepoInput(BaseModel):
    key: str = Field(min_length=1, max_length=1024)
    alias: str = Field(min_length=1, max_length=100)
    path: str = Field(min_length=1, max_length=4096)
    update: str = Field(min_length=1, max_length=200)
    oldKey: str | None = None


class Selection(BaseModel):
    key: str
    source: str = ""
    target: str = ""


class TaskInput(BaseModel):
    type: str
    items: list[Selection] = Field(max_length=100)
    manual: bool = False


class RetryInput(BaseModel):
    key: str
    target: str | None = None


class ShareInput(BaseModel):
    share: str
