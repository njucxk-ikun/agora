from typing import Annotated, Literal
from pydantic import BaseModel, Field, ConfigDict, StringConstraints, model_validator


# File content must survive both worker and MCP validation byte for byte.
FileContent = Annotated[
    str, StringConstraints(strip_whitespace=False, min_length=1, max_length=200000)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Project(Strict):
    name: str = Field(min_length=1, max_length=50)


class Material(Strict):
    name: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=12000)


class Task(Strict):
    project: str
    question: str = Field(min_length=1, max_length=6000)
    materials: list[Material] = Field(default_factory=list, max_length=8)
    route: Literal["auto", "solo", "deepseek", "kimi", "both"] = "auto"
    policy: Literal["economy", "balanced", "deep"] = "balanced"
    confirm: bool = False
    demo: bool = False
    skill: Literal["research", "general"] = "research"

    @model_validator(mode="after")
    def length(self):
        if sum(len(m.text) for m in self.materials) > 24000:
            raise ValueError("资料合计超过 24000 字")
        return self


class Settings(Strict):
    mission_profile: Literal["standard", "deep"] = "standard"
    deepseek: str = Field(default="deepseek-flash", pattern=r"^[A-Za-z0-9._-]{1,80}$")
    kimi: str = Field(default="kimi-k3.1-pro", pattern=r"^[A-Za-z0-9._-]{1,80}$")
    observer: Literal["deepseek", "kimi", "off"] = "deepseek"
    limit: int | None = Field(default=None, ge=1)
    idle_limit: int = Field(default=2, ge=0, le=3)
    chance: int = Field(default=9, ge=0, le=50)
    require_approval: bool = False
    default_workspace: str = ""
    soft_budget: bool = True
    # Optional CNY per million tokens, entered locally by the account owner.
    rates: dict[Literal["deepseek", "kimi", "codex"], tuple[float, float]] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_prices(self):
        import math

        if any(
            not math.isfinite(x) or x < 0 for pair in self.rates.values() for x in pair
        ):
            raise ValueError("Invalid price")
        return self


class Credential(Strict):
    provider: Literal["deepseek", "kimi"]
    value: str = Field(min_length=12, max_length=300, pattern=r"^[a-zA-Z0-9._~-]+$")
