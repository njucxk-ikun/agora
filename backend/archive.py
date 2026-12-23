"""Project metadata and immutable evidence snapshots. No client-supplied SQL."""

import json
import sqlite3
from pathlib import Path
from .store import now, uid
from .workspace import grant


class Archive:
    def __init__(self, store):
        self.db = store.db

    def project(self, key):
        with self.db() as c:
            row = c.execute(
                "SELECT p.name,COALESCE(b.body,'') FROM projects p LEFT JOIN briefs b ON p.id=b.project WHERE p.id=?",
                (key,),
            ).fetchone()
            if not row:
                raise ValueError("项目不存在")
            return dict(project=key, name=row[0], brief=row[1])

    def brief(self, key, text):
        self.project(key)
        with self.db() as c:
            c.execute("INSERT OR REPLACE INTO briefs VALUES(?,?)", (key, text))

    def web_allowance(self, project):
        self.project(project)
        with self.db() as c:
            row = c.execute(
                "SELECT remaining FROM web_allowances WHERE project=?", (project,)
            ).fetchone()
        return row[0] if row else 0

    def set_web_allowance(self, project, calls):
        self.project(project)
        if (
            not isinstance(calls, int)
            or isinstance(calls, bool)
            or not 0 <= calls <= 30
        ):
            raise ValueError("联网请求额度必须在 0 到 30 次之间。")
        with self.db() as c:
            c.execute(
                "INSERT INTO web_allowances VALUES(?,?) "
                "ON CONFLICT(project) DO UPDATE SET remaining=excluded.remaining",
                (project, calls),
            )

    def consume_web_allowance(self, project):
        with self.db() as c:
            result = c.execute(
                "UPDATE web_allowances SET remaining=remaining-1 "
                "WHERE project=? AND remaining>0",
                (project,),
            )
        return result.rowcount == 1

    def bind(self, key, path):
        self.project(key)
        path, identity = grant(path)
        root = uid()
        try:
            with self.db() as c:
                if (
                    c.execute(
                        "SELECT COUNT(*) FROM roots WHERE project=?", (key,)
                    ).fetchone()[0]
                    >= 20
                ):
                    raise ValueError("每个项目最多授权 20 个目录。")
                c.execute(
                    "INSERT INTO roots VALUES(?,?,?,?)", (root, key, path, identity)
                )
        except sqlite3.IntegrityError:
            raise ValueError("该项目已授权此目录。") from None
        return root

    def revoke(self, project, root):
        with self.db() as c:
            if not c.execute(
                "DELETE FROM roots WHERE project=? AND id=?", (project, root)
            ).rowcount:
                raise ValueError("目录已撤销。")

    def roots(self, project=None):
        with self.db() as c:
            return [
                dict(
                    id=i, project=p, path=path, name=Path(path).name, identity=identity
                )
                for i, p, path, identity in c.execute(
                    "SELECT * FROM roots WHERE project=COALESCE(?,project)", (project,)
                )
            ]

    def root(self, project, root):
        for r in self.roots(project):
            if r["id"] == root:
                return r
        raise ValueError("项目未授权此目录。")

    def record(self, project, data, root=None):
        if root:
            self.root(project, root)
        row = dict(id=uid(), project=project, created=now(), root=root, **data)
        with self.db() as c:
            c.execute(
                "INSERT INTO sources VALUES(?,?,?,?,?)",
                (
                    row["id"],
                    project,
                    row["created"],
                    root,
                    json.dumps(row, ensure_ascii=False),
                ),
            )
        return row

    def count(self, project):
        with self.db() as c:
            return c.execute(
                "SELECT COUNT(*) FROM sources WHERE project=?", (project,)
            ).fetchone()[0]

    def sources(self, project, limit=30, offset=0):
        with self.db() as c:
            return [
                json.loads(body)
                for (body,) in c.execute(
                    "SELECT body FROM sources WHERE project=? ORDER BY created DESC,rowid DESC LIMIT ? OFFSET ?",
                    (project, limit, offset),
                )
            ]

    def source(self, project, key):
        with self.db() as c:
            row = c.execute(
                "SELECT body FROM sources WHERE project=? AND id=?", (project, key)
            ).fetchone()
        if not row:
            raise ValueError("项目中没有此来源。")
        source = json.loads(row[0])
        if source["root"]:
            self.root(project, source["root"])
        return source

    def begin(self, project, tool, provider):
        key = uid()
        with self.db() as c:
            c.execute(
                "INSERT INTO activity VALUES(?,?,?,?,?,?)",
                (key, project, now(), tool, "running", provider),
            )
        return key

    def end(self, key, state):
        with self.db() as c:
            c.execute("UPDATE activity SET state=? WHERE id=?", (state, key))

    def activity(self, project, offset=0):
        with self.db() as c:
            return [
                dict(id=i, created=t, tool=tool, state=state, provider=provider)
                for i, t, tool, state, provider in c.execute(
                    "SELECT id,created,tool,state,provider FROM activity WHERE project=? OR project IS NULL ORDER BY created DESC,rowid DESC LIMIT 25 OFFSET ?",
                    (project,offset),
                )
            ]

    def history(self,project,offset):
        events=self.activity(project,offset)
        if not events:
            return events
        by_id={event["id"]:event for event in events}
        slots=",".join("?" for _ in by_id)
        with self.db() as c:
            for key,query,title,url in c.execute(
                f"SELECT json_extract(body,'$.request'),json_extract(body,'$.query'),json_extract(body,'$.title'),json_extract(body,'$.url') FROM sources WHERE project=? AND json_extract(body,'$.request') IN ({slots})",
                (project,*by_id)):
                by_id[key]["query"]=query
                by_id[key].setdefault("matches",[]).append(dict(title=title,url=url))
        return events
