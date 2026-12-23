"""Shared reservations are made synchronously on the service event loop."""

import json
from .store import now

PRESETS = {
    "standard": dict(
        calls=12,
        input_tokens=160000,
        output_tokens=12000,
        per_call=6144,
        web=5,
        seconds=1800,
        bytes=120000,
    ),
    "deep": dict(
        calls=24,
        input_tokens=400000,
        output_tokens=32000,
        per_call=12288,
        web=10,
        seconds=3600,
        bytes=360000,
    ),
}


class Exhausted(ValueError):
    pass


def limits(spec, global_limit, parent=None, child=None):
    if parent is None:
        cap = PRESETS[spec.profile].copy()
        cap.update(spec.budget.model_dump(exclude_none=True))
        cap["calls"] = min(cap["calls"], global_limit)
        return cap
    own = child.budget.model_dump(exclude_none=True)
    if any(v > parent[k] for k, v in own.items()):
        raise ValueError("工作包预算不能超过父任务。")
    return {**parent, **own}


def empty_usage():
    return dict(
        calls=0,
        input_tokens=0,
        output_tokens=0,
        web=0,
        bytes=0,
        unknown=0,
        estimated_cost=0.0,
        unpriced=0,
    )


def usage(m):
    return {
        k: sum(r["usage"][k] for r in m["runs"])
        + (m["review_web"] if k == "web" else 0)
        for k in empty_usage()
    }


def left(m, r, k):
    total = m["budget"][k] - usage(m)[k]
    if r is None:
        return total
    return min(total, r["budget"][k] - r["usage"][k])


def time_left(m, r):
    return (min(r["deadline"], m["deadline"]) - now()) / 1000


def begin(m, r, payload, global_limit):
    if not m.get("soft_budget") and (
        left(m, r, "calls") < 1 or usage(m)["calls"] >= global_limit
    ):
        raise Exhausted("模型轮数已用完。")
    # UTF-8 bytes + protocol overhead: conservative guard before provider usage is known.
    estimate = len(json.dumps(payload, ensure_ascii=False).encode()) + 512
    if not m.get("soft_budget") and estimate > left(m, r, "input_tokens"):
        raise Exhausted("输入余量不足以容纳下一轮上下文。")
    out = min(
        r["budget"]["per_call"],
        max(256, left(m, r, "output_tokens"))
        if m.get("soft_budget")
        else left(m, r, "output_tokens"),
    )
    if out < 256:
        raise Exhausted("剩余输出额度不足 256 token。")
    if time_left(m, r) <= 0:
        raise Exhausted("已到执行期限。")
    r["usage"]["calls"] += 1
    r["usage"]["output_tokens"] += out
    r["usage"]["input_tokens"] += estimate
    r["pending"] = dict(input_tokens=estimate, output_tokens=out)
    return out


def settle(r, tokens):
    pending = r.pop("pending", None)
    if not pending:
        return
    u = r["usage"]
    if tokens:
        for k in ("input_tokens", "output_tokens"):
            u[k] += tokens[k] - pending[k]
        if r["rate"]:
            u["estimated_cost"] += (
                sum(
                    x * y
                    for x, y in zip(
                        r["rate"], (tokens["input_tokens"], tokens["output_tokens"])
                    )
                )
                / 1e6
            )
        else:
            u["unpriced"] += 1
    else:
        # Keep the entire reservation when disconnected. Never refund unknown usage.
        u["unknown"] += 1
        u["unpriced"] += 1
