"""Shared reservations are made synchronously on the service event loop.

Agora leaves omitted budgets uncapped. Explicit user budgets are checked against
provider-reported usage, with a conservative estimate used before a request.
"""

import json
import math
import re
from .store import now

FIELDS = (
    "calls",
    "input_tokens",
    "output_tokens",
    "per_call",
    "web",
    "seconds",
    "bytes",
)
CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")


class Exhausted(ValueError):
    pass


def limits(spec, global_limit, parent=None, child=None):
    # global_limit is retained for old callers and migration compatibility. It
    # no longer introduces an implicit model-round ceiling.
    spec = child or spec
    own = spec.budget.model_dump(exclude_none=True)
    if parent is None:
        return {key: own.get(key) for key in FIELDS}
    result = {}
    for key in FIELDS:
        parent_cap = parent.get(key)
        own_cap = own.get(key)
        if parent_cap is not None and own_cap is not None and own_cap > parent_cap:
            raise ValueError("工作包预算不能超过父任务。")
        result[key] = own_cap if own_cap is not None else parent_cap
    return result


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
    remaining = []
    if m["budget"].get(k) is not None:
        remaining.append(m["budget"][k] - usage(m)[k])
    if r is not None and r["budget"].get(k) is not None:
        remaining.append(r["budget"][k] - r["usage"][k])
    return min(remaining) if remaining else None


def time_left(m, r):
    deadlines = [x for x in (m.get("deadline"), r.get("deadline") if r else None) if x]
    return (min(deadlines) - now()) / 1000 if deadlines else None


def estimate_tokens(payload):
    """Rough mixed-language estimate for preflight only, never a usage claim."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    cjk = len(CJK.findall(text))
    other = len(text) - cjk
    return max(1, math.ceil(cjk * 1.25 + other / 3.1))


def begin(m, r, payload, global_limit=None, provider_output=None, context_limit=None):
    call_left = left(m, r, "calls")
    if not m.get("soft_budget") and call_left is not None and call_left < 1:
        raise Exhausted("模型轮数已用完。")
    estimate = estimate_tokens(payload)
    input_left = left(m, r, "input_tokens")
    if not m.get("soft_budget") and input_left is not None and estimate > input_left:
        raise Exhausted("输入余量不足以容纳下一轮上下文。")
    out_left = left(m, r, "output_tokens")
    out = r["budget"].get("per_call")
    if not m.get("soft_budget") and out_left is not None:
        out = min(out_left, out) if out is not None else out_left
    if out is None:
        out = provider_output
    elif provider_output is not None:
        out = min(out, provider_output)
    if out is not None and context_limit is not None:
        out = min(out, max(0, context_limit - estimate))
    if out is not None and out < 1:
        raise Exhausted("剩余输出额度不足以开始下一轮。")
    remaining_time = time_left(m, r)
    if remaining_time is not None and remaining_time <= 0:
        raise Exhausted("已到执行期限。")
    r["usage"]["calls"] += 1
    reserved_output = out or 0
    if left(m, r, "output_tokens") is None:
        reserved_output = 0
    r["usage"]["output_tokens"] += reserved_output
    r["usage"]["input_tokens"] += estimate
    r["pending"] = dict(input_tokens=estimate, output_tokens=reserved_output)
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
