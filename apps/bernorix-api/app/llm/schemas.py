from typing import Literal

from pydantic import BaseModel, Field


class ModelOption(BaseModel):
    value: str = Field(..., description="Stable model option value")
    label: str = Field(..., description="User-facing label")
    provider: str = Field(..., description="Backend provider name")
    model: str = Field(..., description="Resolved provider model name")
    recommended_for: list[str] = Field(default_factory=list)
    is_default: bool = Field(default=False)


class LLMCallMode(BaseModel):
    mode: Literal["sync", "background"] = Field(default="sync")
