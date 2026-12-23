"""Natural-language work-order contracts for the Agora v1 main controller."""

from typing import Annotated, Literal

from pydantic import Field

from .contracts import Strict
from .mission_contracts import Id, Ids, Names, Request


class WorkOrder(Strict):
    project: Id
    request_id: Request
    goal: Annotated[str, Field(min_length=1, max_length=12000)]
    worker: Literal["auto", "deepseek", "kimi"] = "auto"
    acceptance: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(
        default_factory=list, max_length=12
    )
    constraints: str = Field(default="", max_length=4000)
    root_ids: Ids = Field(default_factory=list, max_length=8)
    source_ids: Ids = Field(default_factory=list, max_length=24)
    allowed_tools: Names | None = None
    confirm: bool = False
    profile: Literal["standard", "deep"] = "standard"
