"""Mission snapshots, event log and immutable local artifacts."""

import hashlib
import json
import os
import re
from .store import now, uid
from .workspace import check_node, verify_opened


def encode(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


class Ledger:
    def __init__(self, store):
        self.db = store.db
        self.base = store.path.parent.resolve()

    def load(self):
        with self.db() as c:
            items = {
                i: dict(json.loads(body), runs=[])
                for i, body in c.execute(
                    "SELECT id,body FROM missions ORDER BY created DESC"
                )
            }
            for mid, body in c.execute(
                "SELECT mission_id,body FROM runs WHERE mission_id IS NOT NULL ORDER BY rowid"
            ):
                items[mid]["runs"].append(json.loads(body))
        return items

    def replay(self, spec, *, legacy_spec=None):
        if not spec.request_id:
            return
        with self.db() as c:
            row = c.execute(
                "SELECT mission_id,fingerprint FROM mission_requests WHERE project=? AND request_id=?",
                (spec.project, spec.request_id),
            ).fetchone()
        if row:
            if row[1] != self.digest(spec) and (
                legacy_spec is None or row[1] != self.digest(legacy_spec(row[0]))
            ):
                raise ValueError("请求编号已用于其他操作。")
            return row[0]

    @staticmethod
    def digest(spec):
        return hashlib.sha256(spec.model_dump_json().encode()).hexdigest()

    def save(self, m, r, event, *, request=None, debit=False, artifacts=()):
        with self.db() as c:
            if (
                debit
                and not c.execute(
                    "UPDATE web_allowances SET remaining=remaining-1 WHERE project=? AND remaining>0",
                    (m["project"],),
                ).rowcount
            ):
                raise ValueError("项目付费联网额度不足。")
            c.execute(
                "INSERT INTO missions VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                (
                    m["id"],
                    m["project"],
                    m["created"],
                    encode({k: v for k, v in m.items() if k != "runs"}),
                ),
            )
            for row in m["runs"]:
                c.execute(
                    "INSERT INTO runs(id,project,created,body,mission_id) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                    (row["id"], m["project"], row["created"], encode(row), m["id"]),
                )
            if request and request.request_id:
                c.execute(
                    "INSERT INTO mission_requests VALUES(?,?,?,?)",
                    (m["project"], request.request_id, m["id"], self.digest(request)),
                )
            c.execute(
                "INSERT INTO run_events(mission_id,run_id,created,body) VALUES(?,?,?,?)",
                (m["id"], r and r["id"], m["updated"], encode(event)),
            )
            for a in artifacts:
                c.execute(
                    "INSERT INTO artifacts VALUES(?,?,?,?,?,?)",
                    (
                        a["id"],
                        r["id"],
                        a["name"],
                        a["bytes"],
                        a["sha256"],
                        a["created"],
                    ),
                )

    def events(self, m, limit=20, before=None):
        with self.db() as c:
            return [
                dict(seq=i, run_id=rid, created=t, **json.loads(body))
                for i, rid, t, body in c.execute(
                    "SELECT seq,run_id,created,body FROM run_events WHERE mission_id=? AND seq<? ORDER BY seq DESC LIMIT ?",
                    (m["id"], before or 2**63 - 1, limit),
                )
            ]

    def path(self, m, r, aid, name, create=False):
        # Only server-generated IDs and a validated extension enter the path.
        folder = self.base
        for part in ("work", m["id"], r["id"]):
            folder = folder / part
            if create:
                folder.mkdir(exist_ok=True)
            check_node(folder)
            if folder.resolve() != folder:
                raise ValueError("产物目录异常。")
        return folder / (aid + "." + name.rsplit(".", 1)[-1])

    def plan_delivery(self, m, r):
        # Journal only generated IDs, never file contents or absolute paths.
        plan = {name: uid() for name in r["deliverables"]}
        if len(set(plan.values())) != len(plan):
            raise ValueError("产物编号重复。")
        for name, aid in plan.items():
            path = self.path(m, r, aid, name, create=True)
            if os.path.lexists(path):
                raise ValueError("产物编号已存在。")
        return plan

    def discard_pending(self, m, r):
        # Roll back precisely this attempt, including a partially written file.
        # A failed cleanup stays journalled for the next startup or manual retry.
        protected = {a["id"] for a in r["artifacts"]}
        for name, aid in r.get("pending_delivery", {}).items():
            if (
                aid in protected
                or not re.fullmatch(r"[a-f0-9]{16}", aid)
                or name not in r["deliverables"]
                or not re.fullmatch(r"[a-z]+", name.rsplit(".", 1)[-1])
            ):
                raise ValueError("产物清理清单异常。")
            try:
                path = self.path(m, r, aid, name)
                check_node(path)
                path.unlink()
            except FileNotFoundError:
                pass
        r.pop("pending_delivery", None)

    def write(self, m, r, name, data):
        aid = r["pending_delivery"][name]
        path = self.path(m, r, aid, name)
        try:
            file = path.open("xb")
        except FileExistsError:
            # Never remove a file we failed to create exclusively.
            del r["pending_delivery"][name]
            raise
        with file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        return dict(
            id=aid,
            name=name,
            bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            created=now(),
        )

    def read(self, m, aid, rid=None):
        for r in m["runs"]:
            if rid and r["id"] != rid:
                continue
            for a in r["artifacts"]:
                if a["id"] != aid:
                    continue
                try:
                    p = self.path(m, r, aid, a["name"])
                    check_node(p)
                    with p.open("rb") as f:
                        verify_opened(f, p)
                        data = f.read(a["bytes"] + 1)
                    if hashlib.sha256(data).hexdigest() != a["sha256"]:
                        raise ValueError("产物校验失败。")
                    return a, data.decode()
                except OSError:
                    raise ValueError("产物文件不可用。") from None
        raise ValueError("本任务没有此产物。")
