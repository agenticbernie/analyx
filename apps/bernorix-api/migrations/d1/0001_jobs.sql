CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY,
  job_type TEXT NOT NULL,
  status TEXT NOT NULL,
  progress_percent INTEGER NOT NULL DEFAULT 0,
  mode TEXT NOT NULL DEFAULT 'background',
  estimated_time_range TEXT,
  request_json TEXT NOT NULL,
  result_summary_json TEXT,
  result_artifact_key TEXT,
  error_message TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  started_at TEXT,
  completed_at TEXT
);

CREATE TABLE IF NOT EXISTS job_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id TEXT NOT NULL,
  timestamp TEXT NOT NULL,
  stage TEXT NOT NULL,
  message TEXT NOT NULL,
  progress_percent INTEGER NOT NULL DEFAULT 0,
  FOREIGN KEY(job_id) REFERENCES jobs(job_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_created
ON jobs(status, created_at);

CREATE INDEX IF NOT EXISTS idx_job_events_job_id_id
ON job_events(job_id, id);
