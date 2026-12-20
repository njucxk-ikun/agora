BEGIN;
CREATE TABLE roots(
  id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  path TEXT NOT NULL COLLATE NOCASE, identity TEXT NOT NULL,
  UNIQUE(project,path)
);
CREATE TABLE sources(
  id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  created INTEGER NOT NULL, root TEXT, body TEXT NOT NULL
);
CREATE INDEX sources_project ON sources(project,created DESC);
CREATE TABLE activity(
  id TEXT PRIMARY KEY, project TEXT REFERENCES projects(id),
  created INTEGER NOT NULL, tool TEXT NOT NULL, state TEXT NOT NULL, provider TEXT
);
CREATE INDEX activity_project ON activity(project,created DESC);
CREATE TABLE briefs(project TEXT PRIMARY KEY REFERENCES projects(id), body TEXT NOT NULL);
PRAGMA user_version=2;
COMMIT;
