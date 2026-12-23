"""Public mission contracts and limits. Worker tool schemas live separately."""

from typing import Annotated, Literal
from pydantic import Field, model_validator
from .contracts import Strict

Id = Annotated[str, Field(pattern=r"^[a-f0-9]{16}$")]
Label = Annotated[str, Field(min_length=1, max_length=500)]
Goal = Annotated[str, Field(min_length=1, max_length=3000)]
Request = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{6,80}$")]
Ids = Annotated[list[Id], Field(max_length=16)]
Names = Annotated[
    list[
        Literal[
            "source_get",
            "files_search",
            "files_read",
            "files_write",
            "crossref",
            "kimi_basic",
            "kimi_pro",
            "kimi_fetch",
        ]
    ],
    Field(max_length=7),
]
Filename = Annotated[
    str,
    Field(
        pattern=r"^[a-zA-Z0-9一-鿿_][a-zA-Z0-9一-鿿._-]{0,80}\.(md|txt|csv|json|diff|patch)$"
    ),
]
Files = Annotated[list[Filename], Field(min_length=1, max_length=6)]
Criteria = Annotated[list[Label], Field(min_length=1, max_length=10)]


class Budget(Strict):
    calls: int | None = Field(None, strict=True, ge=1, le=30)
    input_tokens: int | None = Field(None, strict=True, ge=1024, le=1000000)
    output_tokens: int | None = Field(None, strict=True, ge=256, le=120000)
    per_call: int | None = Field(None, strict=True, ge=256, le=16384)
    web: int | None = Field(None, strict=True, ge=0, le=30)
    seconds: int | None = Field(None, strict=True, ge=1, le=7200)
    bytes: int | None = Field(None, strict=True, ge=1, le=1000000)


class Package(Strict):
    worker: Literal["deepseek", "kimi"]
    goal: Goal
    acceptance: Criteria | None = None
    deliverables: Files | None = None
    source_ids: Ids | None = None
    root_ids: Ids | None = None
    allowed_tools: Names | None = None
    budget: Budget = Field(default_factory=Budget)


class Tracked(Strict):
    project: Id
    mission_id: Id | None = None


class MissionStart(Tracked):
    request_id: Request
    goal: Goal
    acceptance: Criteria
    constraints: str = Field("", max_length=1500)
    deliverables: Files = Field(default_factory=lambda: ["report.md"])
    source_ids: Ids = Field(default_factory=list)
    root_ids: Ids = Field(default_factory=list, max_length=8)
    allowed_tools: Names = Field(default_factory=lambda: ["source_get"])
    packages: list[Package] = Field(min_length=1, max_length=2)
    profile: Literal["standard", "deep"] | None = None
    budget: Budget = Field(default_factory=Budget)
    confirm: bool = False
    soft_budget: bool = False


class MissionKey(Strict):
    project: Id
    mission_id: Id


class MissionStatus(MissionKey):
    wait_seconds: int = Field(0, ge=0, le=20)
    before: int | None = Field(None, ge=1)
    events: int = Field(6, ge=0, le=50)


class MissionResult(MissionKey):
    run_id: Id | None = None
    artifact_id: Id | None = None
    source_id: Id | None = None
    offset: int = Field(0, ge=0, le=2000000)

    @model_validator(mode="after")
    def selector(self):
        if self.artifact_id and self.source_id:
            raise ValueError("一次选择一种结果。")
        return self


class MissionControl(MissionKey):
    action: Literal["approve", "pause", "cancel", "resume", "retry", "revise", "accept"]
    run_id: Id | None = None
    feedback: str = Field("", max_length=1500)
    acknowledge_extra_cost: bool = False
    request_id: Request | None = None


class DashboardAction(MissionKey):
    action: Literal["pause", "cancel", "resume", "retry", "approve"]
    run_id: Id | None = None
    feedback: str = Field("", max_length=1500)
    acknowledge_extra_cost: bool = False
    request_id: Request | None = None
