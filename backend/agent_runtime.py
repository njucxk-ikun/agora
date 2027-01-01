"""One task per work package. All mutations run on the local application's event loop."""

import asyncio
from . import agent_tools as broker, budget
from .mission_store import Ledger, encode
from .providers import ServiceError
from .store import now, uid
from .workspace import clean

ACTIVE = {"running", "queued", "pausing"}
TERMINAL = {"cancelled", "completed"}


def phase(m):
    states = {r["status"] for r in m["runs"]}
    if m["accepted"]:
        return "accepted"
    if states == {"completed"}:
        return "review"
    for state in (
        "waiting_approval",
        "needs_input",
        "pausing",
        "running",
        "queued",
        "failed",
        "paused",
        "cancelled",
    ):
        if state in states:
            return state
    return "failed"


def select_run(m, rid):
    for r in m["runs"]:
        if r["id"] == rid:
            return r
    raise ValueError("工作包不属于此任务。")


class Runtime:
    def __init__(self, service):
        self.service = service
        self.engine = service.engine
        self.ledger = Ledger(self.engine.store)
        self.items = self.ledger.load()
        self.jobs = {}
        for m in self.items.values():
            for r in m["runs"]:
                if r.get("pending_delivery"):
                    budget.settle(r, {})
                    try:
                        self.ledger.discard_pending(m, r)
                    except (OSError, ValueError):
                        state, message = (
                            "failed",
                            "交付未登记，部分文件待清理。请检查目录。",
                        )
                    else:
                        state, message = (
                            "paused",
                            "交付中断，本批已回滚。请核对费用后继续。",
                        )
                    if r["status"] in TERMINAL:
                        self.record(m, r, "delivery_recovery", message)
                    else:
                        self.stop(m, r, state, message)
                elif r["status"] in ACTIVE:
                    budget.settle(r, {})
                    self.stop(m, r, "paused", "服务中断，可能已计费。请核对后继续。")

    def get(self, project, mid):
        m = self.items.get(mid)
        if not m or m["project"] != project:
            raise ValueError("项目内未找到该任务。")
        return m

    def record(
        self, m, r, kind, text, *, request=None, debit=False, artifacts=(), **extra
    ):
        m.update(updated=now(), status=phase(m))
        event = dict(kind=kind, text=text[:600], **extra)
        self.ledger.save(m, r, event, request=request, debit=debit, artifacts=artifacts)
        self.engine.rev += 1

    def stop(self, m, r, state, msg):
        r.update(status=state, error=msg)
        self.record(m, r, state, msg)

    def start(self, s, *, order=None):
        clean(s.model_dump_json(), self.engine.providers)
        request = order or s
        existing = self.ledger.replay(request)
        if existing:
            return self.get(s.project, existing)
        self.service.archive.project(s.project)
        if s.mission_id:
            m = self.get(s.project, s.mission_id)
            if m["status"] != "review" or len(m["runs"]) != 1 or len(s.packages) != 1:
                raise ValueError("只允许在单包待验收时追加一个复核包。")
            if s.goal != m["goal"] or s.constraints != m["constraints"]:
                raise ValueError("追加复核必须沿用原目标和约束。")
            if s.budget.model_dump(exclude_none=True):
                raise ValueError("追加工作包共用原任务剩余额度，无需重设父预算。")
        else:
            resolved = s.model_copy(
                update={"profile": s.profile or self.engine.cfg["mission_profile"]}
            )
            m = dict(
                id=uid(),
                project=s.project,
                created=now(),
                goal=s.goal,
                constraints=s.constraints,
                acceptance=s.acceptance,
                profile=resolved.profile,
                request_id=s.request_id,
                root_ids=s.root_ids,
                source_ids=s.source_ids,
                allowed_tools=s.allowed_tools,
                budget=budget.limits(resolved, self.engine.cfg["limit"]),
                soft_budget=s.soft_budget,
                runs=[],
                review_sources=[],
                review_web=0,
                accepted=False,
                verdict="",
                deadline=None,
            )
        runs = []
        for package in s.packages:
            worker = package.worker
            available = getattr(self.engine.providers, "available", None)
            is_available = (
                available(worker)
                if available
                else bool(
                    self.engine.providers.status().get(worker)
                    or self.engine.providers.key(worker)
                )
            )
            if not is_available:
                raise ValueError("执行模型未配置。")
            scope = {}
            for key in ("root_ids", "source_ids", "allowed_tools"):
                subset = getattr(package, key)
                scope[key] = list(
                    dict.fromkeys(getattr(s, key) if subset is None else subset)
                )
                if not set(scope[key]) <= set(getattr(s, key)) or not set(
                    scope[key]
                ) <= set(m[key]):
                    raise ValueError("工作包不得扩大父任务范围。")
            files = package.deliverables or s.deliverables
            if len(set(f.casefold() for f in files)) != len(files):
                raise ValueError("同一工作包的文件名不能重复。")
            needs_approval = s.confirm or self.engine.cfg["require_approval"]
            r = dict(
                id=uid(),
                worker=worker,
                model=self.engine.cfg.get(worker)
                or getattr(self.engine.providers, "model_label", lambda name: name)(
                    worker
                ),
                rate=self.engine.cfg["rates"].get(worker),
                created=now(),
                goal=package.goal,
                acceptance=package.acceptance or s.acceptance,
                deliverables=files,
                budget=budget.limits(s, self.engine.cfg["limit"], m["budget"], package),
                soft_budget=m["soft_budget"],
                status="waiting_approval" if needs_approval else "queued",
                usage=budget.empty_usage(),
                seen=[],
                history=[],
                artifacts=[],
                current=[],
                report=None,
                feedback="",
                clarifications=[],
                error="",
                deadline=None,
                **scope,
            )
            broker.check_permissions(self, m, r)
            runs.append(r)
        m["runs"].extend(runs)
        self.record(
            m,
            None,
            "created",
            "已追加复核工作包。" if s.mission_id else "Codex 已下达任务。",
            request=request,
        )
        self.items[m["id"]] = m
        for r in runs:
            if r["status"] == "queued":
                self.launch(m, r)
        return m

    def launch(self, m, r):
        rid = r["id"]
        t = now()
        task_seconds = m["budget"].get("seconds")
        m["deadline"] = m["deadline"] or (
            t + 1000 * task_seconds if task_seconds is not None else None
        )
        r.update(
            status="running",
            error="",
            deadline=r["deadline"]
            or (
                t + 1000 * r["budget"]["seconds"]
                if r["budget"].get("seconds") is not None
                else None
            ),
        )
        self.record(m, r, "running", "开始执行。")
        job = asyncio.create_task(self.run(m, r))
        self.jobs[rid] = job
        job.add_done_callback(
            lambda j: self.jobs.pop(rid, None) if self.jobs.get(rid) is j else None
        )

    def control(self, s):
        m = self.get(s.project, s.mission_id)
        clean(s.model_dump_json(), self.engine.providers)
        if self.ledger.replay(s):
            return m
        if m["accepted"]:
            raise ValueError("任务已验收。")
        action = s.action
        if action == "revise" and any(r["status"] == "cancelled" for r in m["runs"]):
            raise ValueError(
                "已有工作包取消，无法整体验收或返工。请保留已有产物并新建任务。"
            )
        if action == "accept":
            if m["status"] != "review" or not s.feedback or s.run_id:
                raise ValueError("全部提交后，请填写整项验收结论。")
            m.update(accepted=True, verdict=s.feedback)
            self.record(m, None, "accepted", s.feedback, request=s)
            return m
        again = action in ("resume", "retry", "revise")
        if again and (not s.acknowledge_extra_cost or not s.request_id):
            raise ValueError("继续前请核对费用并提供新的操作编号。")
        states = {
            "pause": {"running", "queued"},
            "approve": {"waiting_approval"},
            "resume": {"paused", "needs_input"},
            "retry": {"failed"},
            "revise": {"completed"},
        }
        chosen = [select_run(m, s.run_id)] if s.run_id else m["runs"]
        targets = [
            r
            for r in chosen
            if (
                r["status"] not in TERMINAL
                if action == "cancel"
                else r["status"] in states[action]
            )
        ]
        if not targets:
            raise ValueError("没有可执行此操作的工作包。")
        if (
            action == "resume"
            and len(targets) > 1
            and any(r["status"] == "needs_input" for r in targets)
        ):
            raise ValueError("请指定工作包，逐项答复待补充的问题。")
        if action == "revise" and (not s.feedback or not s.run_id):
            raise ValueError("返工必须指定工作包并给出改动意见。")
        if again or action == "approve":
            for r in targets:
                if r.get("pending_delivery"):
                    try:
                        self.ledger.discard_pending(m, r)
                    except (OSError, ValueError):
                        raise ValueError(
                            "交付文件尚未清理，请检查目录后再继续。"
                        ) from None
                if r["id"] in self.jobs:
                    raise ValueError("工作包还在收尾。")
                if r["status"] == "needs_input" and not s.feedback:
                    raise ValueError("请先答复工作包的问题。")
                if (
                    (
                        not m.get("soft_budget")
                        and budget.left(m, r, "calls") is not None
                        and budget.left(m, r, "calls") <= 0
                    )
                    or (m["deadline"] and m["deadline"] <= now())
                    or (r["deadline"] and r["deadline"] <= now())
                ):
                    raise ValueError("已达到轮数或时间上限，请另建任务。")
                broker.check_permissions(self, m, r)
        for r in targets:
            if action == "cancel":
                r.update(status="cancelled", error="已取消。已发送的请求可能计费。")
                budget.settle(r, {})
                if job := self.jobs.get(r["id"]):
                    job.cancel()
            elif action == "pause":
                r["status"] = "pausing"
            else:
                if action == "resume" and r["status"] == "needs_input":
                    r.setdefault("clarifications", []).append(
                        dict(question=r["error"], answer=s.feedback)
                    )
                r["status"] = "queued"
                r.pop("stalled", None)
                if s.feedback:
                    r["feedback"] = s.feedback
                if action == "revise":
                    r["history"].append(
                        dict(
                            previous_summary=r["report"]["summary"], feedback=s.feedback
                        )
                    )
                    r.update(report=None, current=[])
        self.record(
            m,
            targets[0] if len(targets) == 1 else None,
            action,
            s.feedback or "状态已调整。",
            request=s,
        )
        for r in targets:
            if r["status"] == "queued":
                self.launch(m, r)
        return m

    def reserve(self, m, r):
        web_left = budget.left(m, r, "web")
        if web_left is not None and web_left <= 0:
            raise budget.Exhausted("任务付费网页额度不足。")
        counter = r["usage"] if r else m
        field = "web" if r else "review_web"
        counter[field] += 1
        try:
            self.record(m, r, "web", "已预扣一次项目付费检索。", debit=True)
        except Exception as exc:
            counter[field] -= 1
            if isinstance(exc, ValueError):
                raise budget.Exhausted("项目付费网页额度不足。") from None
            raise

    def checkpoint(self, m, r):
        if r["status"] == "pausing":
            self.stop(m, r, "paused", "已暂停，继续前请核对用量。")
        if r["status"] != "running":
            return False
        remaining = budget.time_left(m, r)
        if remaining is not None and remaining <= 0:
            raise budget.Exhausted("已到执行期限。")
        broker.check_permissions(self, m, r)
        return True

    def reject_delivery(self, m, r, reason, tool=None):
        # A repair is a normal scheduled turn. Persist its restricted scope even
        # when pausing, restarting, or waiting for a manual retry.
        repairing = bool(r.get("delivery_repair"))
        r["delivery_repair"] = reason
        self.record(m, r, "delivery_rejected", reason, tool=tool)
        if repairing:
            self.stop(m, r, "paused", f"交付修正仍未通过，已暂停。{reason}")

    async def turn(self, m, r):
        providers = self.engine.providers
        context_limit = getattr(providers, "context_window", lambda *_: None)(
            r["worker"], r["model"]
        )
        provider_output = getattr(providers, "output_limit", lambda *_: None)(
            r["worker"], r["model"]
        )
        payload = broker.payload(self, m, r, context_limit=context_limit)
        clean(encode(payload), providers)
        repairing = bool(r.get("delivery_repair"))
        cap = budget.begin(
            m,
            r,
            payload,
            self.engine.cfg.get("limit"),
            provider_output=provider_output,
            context_limit=context_limit,
        )
        n = r["usage"]["calls"]
        label = "交付恢复" if repairing else "执行"
        if repairing:
            self.record(m, r, "delivery_repair", "本轮仅允许修正并提交最终交付。")
        self.record(
            m, r, "model_start", f"第 {n} 轮 · {r['model']} · {label}", limit=cap
        )
        try:
            result = await asyncio.wait_for(
                providers.turn(r["worker"], r["model"], payload, cap),
                budget.time_left(m, r),
            )
        except BaseException:
            budget.settle(r, {})
            self.record(m, r, "unknown", f"第 {n} 轮中断，用量未知。")
            raise
        tokens = result.get("tokens")
        fields = ("input_tokens", "output_tokens")
        if isinstance(tokens, dict) and all(
            type(tokens.get(key)) is int and tokens[key] >= 0 for key in fields
        ):
            tokens = {key: tokens[key] for key in fields}
        else:
            tokens = {}
        budget.settle(r, tokens)
        self.record(m, r, "model_end", f"第 {n} 轮返回。", tokens=tokens or "unknown")
        if r["status"] == "cancelled":
            return
        if not tokens:
            raise budget.Exhausted("本轮用量未知，已保留预占额度，核对后再继续。")
        if not m.get("soft_budget") and any(
            budget.left(m, r, k) is not None and budget.left(m, r, k) < 0
            for k in ("input_tokens", "output_tokens")
        ):
            raise budget.Exhausted("供应商报告用量超出预估，已停止后续请求。")
        if m.get("soft_budget") and any(
            budget.left(m, r, k) is not None and budget.left(m, r, k) < 0
            for k in ("calls", "input_tokens", "output_tokens")
        ):
            self.record(
                m, r, "budget_warning", "已超过软预算，任务继续并记录实际用量。"
            )
        if result.get("error_kind") in {"truncated", "invalid_delivery"}:
            reason = (
                "上轮输出被截断。"
                if result["error_kind"] == "truncated"
                else "交付格式无效。"
            )
            self.reject_delivery(m, r, reason)
            return
        if r["status"] != "running":
            return
        if result["error"]:
            raise ServiceError(result["error"])
        actions = result["actions"]
        if repairing and (
            len(actions) != 1 or actions[0]["name"] not in broker.delivery_tools(r)
        ):
            self.reject_delivery(m, r, "修正轮只能提交一次合同允许的交付。")
            return
        if not actions:
            raise ValueError("模型没有提交工具动作或最终交付。")
        clean(encode(actions), providers)
        progressed = False
        for a in actions:
            if not self.checkpoint(m, r):
                return
            name, args = a["name"], a["args"]
            if name in ("submit", "finish"):
                deliver = broker.submit if name == "submit" else broker.finish
                try:
                    deliver(self, m, r, args)
                except broker.DeliveryError as exc:
                    self.reject_delivery(m, r, str(exc), name)
                return
            if name == "ask":
                self.stop(m, r, "needs_input", broker.parse(name, args).question)
                return
            repeats = sum(
                item.get("tool") == name and item.get("arguments") == args
                for item in r["history"][-12:]
            )
            if repeats >= 2:
                blocked = {
                    "blocked": "相同工具和参数已执行两次，已停止重复动作。",
                    "suggestion": "请改变方法，或按合同提交当前可支持的结论和缺口。",
                }
                r["history"].append(dict(tool=name, arguments=args, result=blocked))
                self.record(
                    m, r, "guard", "检测到重复工具动作，已注入停止提示。", tool=name
                )
                continue
            try:
                result = await asyncio.wait_for(
                    broker.perform(self, m, r, name, args), budget.time_left(m, r)
                )
            except broker.SourceInputError as exc:
                # This rejection happens before any external request. Feed back a
                # correction without widening scope or replaying a paid request.
                result = dict(
                    state="rejected",
                    error="invalid_source",
                    message=str(exc),
                    source_ids=list(r["source_ids"]),
                    suggestion="使用已有来源 ID，或先调用获准的搜索工具取得来源。不能取得来源时用 ask 说明阻塞。",
                )
                r["history"].append(dict(tool=name, arguments=args, result=result))
                self.record(
                    m, r, "tool_rejected", str(exc), tool=name, state="rejected"
                )
                continue
            if r["status"] == "cancelled":
                return
            progressed = True
            r["history"].append(dict(tool=name, arguments=args, result=result))
            self.record(m, r, "observation", f"第 {n} 轮已取得工具结果。", tool=name)

        # Give the worker one round to follow a correction hint, without
        # imposing an arbitrary call limit on productive tasks.
        if progressed:
            r.pop("stalled", None)
        elif r.get("stalled"):
            self.stop(
                m, r, "paused", "连续两轮仅有重复或被拒绝的工具动作，请核对后继续。"
            )
        else:
            r["stalled"] = True

    async def run(self, m, r):
        try:
            while self.checkpoint(m, r):
                await self.turn(m, r)
        except asyncio.CancelledError:
            if r["status"] != "cancelled":
                self.stop(m, r, "paused", "本机服务中断，请核对用量后继续。")
            raise
        except budget.Exhausted as e:
            self.stop(m, r, "paused", str(e))
        except (ServiceError, ValueError) as e:
            self.stop(
                m,
                r,
                "failed",
                str(e)[:250]
                if type(e) in (ServiceError, ValueError)
                else "数据格式异常。",
            )
        except TimeoutError:
            self.stop(m, r, "paused", "执行超时，可能已计费。请核查。")
        except Exception:
            self.stop(m, r, "failed", "执行异常。已停止，未自动重试。")
