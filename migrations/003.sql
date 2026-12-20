BEGIN;
CREATE TABLE web_allowances(
  project TEXT PRIMARY KEY REFERENCES projects(id),
  remaining INTEGER NOT NULL CHECK(remaining >= 0 AND remaining <= 30)
);
PRAGMA user_version=3;
COMMIT;
