-- Events that have arrived and are waiting for a worker.
CREATE TABLE IF NOT EXISTS queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member      TEXT,                          -- the code for a person, never their real ID
    body        TEXT    NOT NULL,              -- the cleaned event as JSON
    ready_at    REAL    NOT NULL,              -- no worker may take it before this time
    tries       INTEGER NOT NULL DEFAULT 0,
    taken_by    TEXT                           -- which batch is holding it right now
);
CREATE INDEX IF NOT EXISTS queue_member ON queue (member);

CREATE TABLE IF NOT EXISTS members (
    member      TEXT    PRIMARY KEY,
    activity    TEXT    NOT NULL,
    sharing     INTEGER NOT NULL DEFAULT 1
) WITHOUT ROWID;

-- One row per video watched. event_id is unique, so the same event can never be stored twice.
CREATE TABLE IF NOT EXISTS views (
    event_id    TEXT    PRIMARY KEY,
    member      TEXT    NOT NULL,
    video_id    INTEGER NOT NULL,
    started_at  INTEGER NOT NULL,              -- milliseconds, UTC
    screen      INTEGER NOT NULL,
    watched_ms  INTEGER NOT NULL,
    video_ms    INTEGER NOT NULL,
    long_view   INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS views_member ON views (member);

-- Small totals kept up to date with every batch, so charts never scan the big table.
CREATE TABLE IF NOT EXISTS hour_totals (
    hour        INTEGER NOT NULL,              -- hours since 1970, UTC
    screen      INTEGER NOT NULL,
    views       INTEGER NOT NULL,
    long_views  INTEGER NOT NULL,
    watched_ms  INTEGER NOT NULL,
    PRIMARY KEY (hour, screen)
) WITHOUT ROWID;

-- Events a rule refused. They wait here with a reason until someone fixes the cause.
CREATE TABLE IF NOT EXISTS set_aside (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member      TEXT,
    reason      TEXT    NOT NULL,
    body        TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS set_aside_member ON set_aside (member);

-- People who asked to be deleted. Only the code is kept, to turn away late events.
CREATE TABLE IF NOT EXISTS forgotten (
    member      TEXT    PRIMARY KEY
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS counts (
    name        TEXT    PRIMARY KEY,
    amount      INTEGER NOT NULL
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS speed (
    second      INTEGER PRIMARY KEY,
    received    INTEGER NOT NULL,
    handled     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS workers (
    name        TEXT    PRIMARY KEY,
    last_seen   REAL    NOT NULL
) WITHOUT ROWID;
