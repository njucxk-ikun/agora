"""Small projections for MCP, the activity list, and the dashboard detail."""

import asyncio
from . import budget
from .agent_runtime import select_run
from .agent_tools import excerpt
from .mission_store import encode


def source_ids(m):
    return list(
        dict.fromkeys(
            [*m["review_sources"], *(sid for r in m["runs"] for sid in r["source_ids"])]
        )
    )


def overview(m):
    return dict(
        mission_id=m["id"],
        project=m["project"],
        status=m["status"],
        goal=m["goal"],
        created=m["created"],
        updated=m["updated"],
        request_id=m["request_id"],
        profile=m["profile"],
        budget=m["budget"],
        usage=budget.usage(m),
        sources=len(source_ids(m)),
        artifacts=sum(len(r["artifacts"]) for r in m["runs"]),
        packages=[
            dict(
                run_id=r["id"],
                worker=r["worker"],
                status=r["status"],
                goal=r["goal"][:180],
                error=r["error"],
                usage=r["usage"],
                summary=r["report"]["summary"][:400] if r["report"] else "",
            )
            for r in m["runs"]
        ],
    )


def listing(rt, project=None):
    return [
        overview(m)
        for m in sorted(rt.items.values(), key=lambda m: m["updated"], reverse=True)
        if not project or project == m["project"]
    ]


def detail(rt, m, limit=6, before=None, full=False):
    data = overview(m)
    events = rt.ledger.events(m, limit + 1, before) if limit else []
    data.update(
        acceptance=m["acceptance"],
        constraints=m["constraints"],
        verdict=m["verdict"],
        deadline=m["deadline"],
        review_sources=m["review_sources"],
        events=events[:limit],
        before=events[limit - 1]["seq"] if len(events) > limit else None,
    )
    for run, r in zip(data["packages"], m["runs"]):
        run.update(
            {
                k: r[k]
                for k in (
                    "model",
                    "deliverables",
                    "acceptance",
                    "allowed_tools",
                    "root_ids",
                    "source_ids",
                    "current",
                    "artifacts",
                    "budget",
                    "feedback",
                )
            }
        )
        run["clarifications"] = r.get("clarifications", [])
        if full:
            run.update(goal=r["goal"], report=r["report"])
    if full:
        data["evidence"] = []
        for sid in source_ids(m):
            try:
                data["evidence"].append(
                    excerpt(rt.service.archive.source(m["project"], sid))
                )
            except ValueError:
                data["evidence"].append(dict(id=sid, title="来源已撤销"))
        data["roots"] = [
            dict(id=x["id"], name=x["name"])
            for x in rt.service.archive.roots(m["project"])
            if x["id"] in m["root_ids"]
        ]
    return data


def result(rt, m, s):
    r = select_run(m, s.run_id) if s.run_id else None
    data = dict(mission_id=m["id"], status=m["status"])
    if s.artifact_id:
        meta, body = rt.ledger.read(m, s.artifact_id, s.run_id)
        data["artifact"] = meta
    elif s.source_id:
        if s.source_id not in (r["source_ids"] if r else source_ids(m)):
            raise ValueError("来源不属于此范围。")
        return dict(
            **data, source=excerpt(rt.service.archive.source(s.project, s.source_id))
        )
    else:
        results = [
            dict(
                run_id=x["id"],
                worker=x["worker"],
                report=x["report"],
                artifacts=x["artifacts"],
                current=x["current"],
                error=x["error"],
                status=x["status"],
            )
            for x in ([r] if r else m["runs"])
        ]
        body = encode(results)
        if len(body) <= 5000 and not s.offset:
            return dict(**data, results=results, next=None)
        data["format"] = "json"
    end = s.offset + 5000
    return dict(
        **data, text=body[s.offset : end], next=end if end < len(body) else None
    )


async def call(rt, name, s):
    if name == "mission_start":
        return overview(rt.start(s))
    if name == "mission_control":
        return overview(rt.control(s))
    m = rt.get(s.project, s.mission_id)
    if name == "mission_result":
        return result(rt, m, s)
    tasks = [rt.jobs[r["id"]] for r in m["runs"] if r["id"] in rt.jobs]
    if tasks and s.wait_seconds:
        await asyncio.wait(
            tasks, timeout=s.wait_seconds, return_when=asyncio.FIRST_COMPLETED
        )
    return detail(rt, m, s.events, s.before)
