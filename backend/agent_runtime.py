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
                if r["status"] in ACTIVE:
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

    def capacity(self, n):
        busy = sum(
            t["status"] in {"planning", "checking", "running", "confirm", "pausing"}
            for t in self.engine.tasks.values()
        )
        if busy + len(self.jobs) + n > 4:
            raise ValueError("同时运行最多四项，请稍后处理。")

    def start(self, s):
        clean(s.model_dump_json(), self.engine.providers)
        existing = self.ledger.replay(s)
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
            if not self.engine.providers.key(worker):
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
                model=self.engine.cfg[worker],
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
                error="",
                deadline=None,
                **scope,
            )
            broker.check_permissions(self, m, r)
            runs.append(r)
        self.capacity(sum(r["status"] == "queued" for r in runs))
        m["runs"].extend(runs)
        self.record(
            m,
            None,
            "created",
            "已追加复核工作包。" if s.mission_id else "Codex 已下达任务。",
            request=s,
        )
        self.items[m["id"]] = m
        for r in runs:
            if r["status"] == "queued":
                self.launch(m, r)
        return m

    def launch(self, m, r):
        rid = r["id"]
        t = now()
        m["deadline"] = m["deadline"] or t + 1000 * m["budget"]["seconds"]
        r.update(
            status="running",
            error="",
            deadline=r["deadline"] or t + 1000 * r["budget"]["seconds"],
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
        if action == "revise" and (not s.feedback or not s.run_id):
            raise ValueError("返工必须指定工作包并给出改动意见。")
        if again or action == "approve":
            self.capacity(len(targets))
            for r in targets:
                if r["id"] in self.jobs:
                    raise ValueError("工作包还在收尾。")
                if r["status"] == "needs_input" and not s.feedback:
                    raise ValueError("请先答复工作包的问题。")
                if (
                    (not m.get("soft_budget") and budget.left(m, r, "calls") <= 0)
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
                r["status"] = "queued"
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
        if budget.left(m, r, "web") <= 0:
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
        if budget.time_left(m, r) <= 0:
            raise budget.Exhausted("已到执行期限。")
        broker.check_permissions(self, m, r)
        return True

    async def turn(self, m, r):
        payload = broker.payload(self, m, r)
        clean(encode(payload), self.engine.providers)
        cap = budget.begin(m, r, payload, self.engine.cfg["limit"])
        n = r["usage"]["calls"]
        self.record(m, r, "model_start", f"第 {n} 轮 · {r['model']}", limit=cap)
        try:
            result = await asyncio.wait_for(
                self.engine.providers.turn(r["worker"], r["model"], payload, cap),
                min(160, budget.time_left(m, r)),
            )
        except BaseException:
            budget.settle(r, {})
            self.record(m, r, "unknown", f"第 {n} 轮中断，用量未知。")
            raise
        if r["status"] == "cancelled":
            return
        tokens = result["tokens"]
        budget.settle(r, tokens)
        self.record(m, r, "model_end", f"第 {n} 轮返回。", tokens=tokens or "unknown")
        if result["error"]:
            raise ServiceError(result["error"])
        if not m.get("soft_budget") and any(
            budget.left(m, r, k) < 0 for k in ("input_tokens", "output_tokens")
        ):
            raise budget.Exhausted("供应商报告用量超出预估，已停止后续请求。")
        if m.get("soft_budget") and any(
            budget.left(m, r, k) < 0 for k in ("calls", "input_tokens", "output_tokens")
        ):
            self.record(m, r, "budget_warning", "已超过软预算，任务继续并记录实际用量。")
        actions = result["actions"]
        if not 1 <= len(actions) <= 6:
            raise ValueError("本轮工具动作数量无效，最多允许六个互不冲突的动作。")
        clean(encode(actions), self.engine.providers)
        for a in actions:
            if not self.checkpoint(m, r):
                return
            name, args = a["name"], a["args"]
            if name == "submit":
                broker.submit(self, m, r, args)
                return
            if name == "finish":
                broker.finish(self, m, r, args)
                return
            if name == "ask":
                self.stop(m, r, "needs_input", broker.parse(name, args).question)
                return
            if not tokens:
                raise budget.Exhausted("本轮用量未知，已保留预占额度，核对后再继续。")
            signature = encode({"tool": name, "arguments": args})
            repeats = sum(
                encode({"tool": item.get("tool"), "arguments": item.get("arguments")})
                == signature
                for item in r["history"][-12:]
            )
            if repeats >= 2:
                blocked = {
                    "blocked": "相同工具和参数已执行两次，已停止重复动作。",
                    "suggestion": "请改变方法，或直接用 finish 提交当前可支持的结论和缺口。",
                }
                r["history"].append(dict(tool=name, arguments=args, result=blocked))
                self.record(m, r, "guard", "检测到重复工具动作，已注入停止提示。", tool=name)
                continue
            result = await asyncio.wait_for(
                broker.perform(self, m, r, name, args), budget.time_left(m, r)
            )
            if r["status"] == "cancelled":
                return
            r["history"].append(dict(tool=name, arguments=args, result=result))
            self.record(m, r, "observation", f"第 {n} 轮已取得工具结果。", tool=name)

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
