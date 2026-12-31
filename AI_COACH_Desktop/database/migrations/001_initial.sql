CREATE TABLE students (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE coaches (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE sports (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE exercises (id TEXT PRIMARY KEY, sport_id TEXT NOT NULL REFERENCES sports(id), name TEXT NOT NULL);
CREATE TABLE sessions (
    uid TEXT PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    exercise_id TEXT NOT NULL REFERENCES exercises(id), recorded_at TEXT, scored_at TEXT NOT NULL,
    score REAL, grade TEXT, status TEXT NOT NULL, model_version TEXT, config_version TEXT,
    reference_version TEXT, processing_time REAL, errors INTEGER NOT NULL,
    directory TEXT NOT NULL UNIQUE, normalized_json TEXT NOT NULL, raw_json TEXT NOT NULL
);
CREATE INDEX sessions_student_exercise ON sessions(student_id, exercise_id, scored_at);
CREATE INDEX sessions_scored_at ON sessions(scored_at);
CREATE INDEX sessions_recorded_at ON sessions(recorded_at);
CREATE TABLE session_phases (
    session_uid TEXT REFERENCES sessions(uid) ON DELETE CASCADE, position INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(session_uid, position)
);
CREATE TABLE session_repetitions (
    session_uid TEXT REFERENCES sessions(uid) ON DELETE CASCADE, position INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(session_uid, position)
);
CREATE TABLE session_features (
    session_uid TEXT REFERENCES sessions(uid) ON DELETE CASCADE, position INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(session_uid, position)
);
CREATE TABLE session_findings (
    session_uid TEXT REFERENCES sessions(uid) ON DELETE CASCADE, position INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(session_uid, position)
);
CREATE TABLE session_artifacts (
    session_uid TEXT REFERENCES sessions(uid) ON DELETE CASCADE, kind TEXT, path TEXT NOT NULL,
    PRIMARY KEY(session_uid, kind)
);
CREATE TABLE reference_profiles (
    exercise_id TEXT REFERENCES exercises(id), version TEXT, path TEXT NOT NULL, created_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(exercise_id, version)
);
CREATE UNIQUE INDEX one_active_reference ON reference_profiles(exercise_id) WHERE active=1;
CREATE TABLE reference_videos (
    id INTEGER PRIMARY KEY, coach_id INTEGER NOT NULL REFERENCES coaches(id),
    exercise_id TEXT NOT NULL REFERENCES exercises(id), path TEXT NOT NULL, content_hash TEXT NOT NULL,
    source_name TEXT NOT NULL, UNIQUE(coach_id, exercise_id, content_hash)
);
CREATE TABLE student_videos (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    exercise_id TEXT NOT NULL REFERENCES exercises(id), path TEXT NOT NULL, UNIQUE(student_id, exercise_id, path)
);
CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

