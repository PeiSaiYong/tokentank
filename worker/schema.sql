-- One small table: "latest" holds the newest usage JSON, "keyhash" holds the hash of the collector's push key.
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);
