-- Every row carries brand_id + workspace_id. Queries go through db.Scoped, which always filters by both.
CREATE TABLE brands (
  brand_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, name TEXT NOT NULL, profile_json TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE TABLE ideas (
  id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brands(brand_id), workspace_id TEXT NOT NULL,
  title TEXT NOT NULL, norm_key TEXT NOT NULL, angle TEXT, pillar TEXT, format TEXT NOT NULL DEFAULT 'reel',
  source TEXT NOT NULL,                 -- seed | research | sam
  signal_ids TEXT NOT NULL DEFAULT '[]',
  needs_evidence INTEGER NOT NULL DEFAULT 0,
  score INTEGER, score_detail TEXT,
  status TEXT NOT NULL DEFAULT 'new',   -- new | shortlisted | planned | in_production | review | approved | posted | rejected | duplicate
  created_on TEXT NOT NULL,             -- Europe/London date
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX ideas_scope ON ideas(brand_id, workspace_id, status);
CREATE INDEX ideas_norm ON ideas(brand_id, workspace_id, norm_key);
CREATE TABLE signals (
  id TEXT PRIMARY KEY, brand_id TEXT NOT NULL, workspace_id TEXT NOT NULL, day TEXT NOT NULL,
  theme TEXT NOT NULL, region TEXT NOT NULL, url TEXT, title TEXT, summary TEXT, fetched_at TEXT NOT NULL, provider TEXT NOT NULL
);
CREATE INDEX signals_day ON signals(brand_id, workspace_id, day);
CREATE TABLE calendar (
  brand_id TEXT NOT NULL, workspace_id TEXT NOT NULL, day TEXT NOT NULL, slot INTEGER NOT NULL DEFAULT 1,
  idea_id TEXT NOT NULL REFERENCES ideas(id), format TEXT NOT NULL, why TEXT, week TEXT NOT NULL,
  PRIMARY KEY (brand_id, workspace_id, day, slot)
);
CREATE TABLE job_runs (               -- scheduler idempotency: one row per job per London date (or ISO week)
  idem_key TEXT PRIMARY KEY, job TEXT NOT NULL, period TEXT NOT NULL, started_at TEXT NOT NULL,
  finished_at TEXT, status TEXT NOT NULL, detail TEXT
);
CREATE TABLE metrics (
  brand_id TEXT NOT NULL, workspace_id TEXT NOT NULL, post_id TEXT NOT NULL, posted_on TEXT NOT NULL, platform TEXT NOT NULL,
  views INTEGER, reach INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saves INTEGER, follows INTEGER,
  link_clicks INTEGER, enquiries INTEGER, idea_id TEXT, imported_at TEXT NOT NULL, source_file TEXT,
  PRIMARY KEY (brand_id, workspace_id, post_id, platform)
);
CREATE TABLE questions (
  id TEXT PRIMARY KEY, brand_id TEXT NOT NULL, workspace_id TEXT NOT NULL, asked_at TEXT NOT NULL,
  question TEXT NOT NULL, answer TEXT, answered_at TEXT, mode TEXT
);
