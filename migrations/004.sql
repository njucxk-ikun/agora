BEGIN;
CREATE TABLE missions(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
 created INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE INDEX missions_project ON missions(project,created DESC);
ALTER TABLE runs ADD COLUMN mission_id TEXT REFERENCES missions(id);
CREATE INDEX runs_mission ON runs(mission_id);
CREATE TABLE mission_requests(
 project TEXT NOT NULL REFERENCES projects(id), request_id TEXT NOT NULL,
 mission_id TEXT NOT NULL REFERENCES missions(id), fingerprint TEXT NOT NULL,
 PRIMARY KEY(project,request_id)
);
CREATE TABLE run_events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, mission_id TEXT NOT NULL REFERENCES missions(id),
 run_id TEXT REFERENCES runs(id), created INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE INDEX events_mission ON run_events(mission_id,seq);
CREATE TABLE artifacts(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
 name TEXT NOT NULL, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE INDEX artifacts_run ON artifacts(run_id);
PRAGMA user_version=4;
COMMIT;
