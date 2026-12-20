BEGIN;
CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE runs(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), created INTEGER NOT NULL, body TEXT NOT NULL);
CREATE INDEX runs_by_project ON runs(project,created);
CREATE TABLE settings(id INTEGER PRIMARY KEY, body TEXT NOT NULL);
PRAGMA user_version=1;
COMMIT;
