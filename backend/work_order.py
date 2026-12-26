"""Natural-language work-order contracts for the Agora v1 main controller."""

from typing import Literal

from pydantic import Field

from .contracts import Strict
from .mission_contracts import (
    Constraints,
    Goal,
    Id,
    Label,
    Names,
    Request,
    SourceIds,
)


class WorkOrder(Strict):
    project: Id
    request_id: Request
    goal: Goal
    worker: Literal["auto", "deepseek", "kimi", "codex"] = "auto"
    acceptance: list[Label] = Field(default_factory=list)
    constraints: Constraints = ""
    root_ids: list[Id] | None = None
    source_ids: SourceIds = Field(default_factory=list)
    allowed_tools: Names | None = None
    confirm: bool = False
    profile: Literal["standard", "deep"] = "standard"
