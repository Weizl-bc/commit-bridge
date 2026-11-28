"""Validated API inputs for the production repository center."""
from pydantic import BaseModel, Field


class ProjectInput(BaseModel):
    id: str | None = None
    revision: list | None = None
    name: str = Field(min_length=1, max_length=100)
    remote: str = Field(min_length=1, max_length=2048)
    branch: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    path: str = Field(default="", max_length=4096)


class BindingInput(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class BranchInput(BaseModel):
    branch: str
    revision: list


class DeleteInput(BaseModel):
    revision: list


class InspectInput(BaseModel):
    path: str = Field(default="", max_length=4096)
    remote: str = Field(default="", max_length=2048)
    projectId: str | None = None
    refresh: bool = False


class JobInput(BaseModel):
    requestId: str
    projectId: str
    type: str
    files: list[str] = Field(default_factory=list, max_length=1000)
    message: str = Field(default="", max_length=5000)
    note: str = Field(default="", max_length=500)
    checkout: bool = False


class ConfigInput(BaseModel):
    role: str
    deviceName: str = Field(min_length=1, max_length=80)
    share: str = Field(default="", max_length=4096)
    mode: str = "shared"
    peerUrl: str = Field(default="", max_length=2048)
    publicUrl: str = Field(default="", max_length=2048)
    channelLabel: str = Field(default="代码协作通道", max_length=100)
    linkKey: str = Field(default="", max_length=500)
