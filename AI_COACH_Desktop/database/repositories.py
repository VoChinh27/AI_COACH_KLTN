import json
from pathlib import Path

from ..core.result_schema import dumps, error_count, local_timestamp


def save_person(db, table, code, name, notes="", person_id=None):
    if table not in ("students", "coaches"):
        raise ValueError(table)
    code, name = code.strip().upper(), name.strip()
    if not code or not name:
        raise ValueError("Cần nhập mã và họ tên.")
    with db.connect() as conn:
        if person_id is None:
            return conn.execute(f"INSERT INTO {table}(code,name,notes) VALUES (?,?,?)",
                                (code, name, notes)).lastrowid
        conn.execute(f"UPDATE {table} SET code=?,name=?,notes=? WHERE id=?", (code, name, notes, person_id))
        return person_id


def people(db, table, query="", active=None):
    if table not in ("students", "coaches"):
        raise ValueError(table)
    rows = db.rows(f"SELECT * FROM {table} ORDER BY code")
    term = query.strip().casefold()
    return [row for row in rows if (active is None or bool(row["active"]) == active)
            and term in (row["name"] + " " + row["code"] + " " + row["notes"]).casefold()]


def archive_person(db, table, person_id, active):
    if table not in ("students", "coaches"):
        raise ValueError(table)
    with db.connect() as conn:
        conn.execute(f"UPDATE {table} SET active=? WHERE id=?", (int(active), person_id))


def save_session(db, result, directory, raw):
    directory = Path(directory).resolve().relative_to(db.storage).as_posix()
    uid = result["session_uid"]
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT normalized_json FROM sessions WHERE uid=?", (uid,)).fetchone()
        if existing:
            if existing["normalized_json"] == dumps(result):
                return
            raise ValueError("Mã phiên đã có kết quả khác.")
        conn.execute(
            """INSERT INTO sessions
               (uid,student_id,exercise_id,recorded_at,scored_at,score,grade,status,
               model_version,config_version,reference_version,processing_time,errors,
               directory,normalized_json,raw_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (uid, result["student_id"], result["exercise"], result["recorded_at"], result["scored_at"],
             result["overall_score"], result["grade"], result["status"], result["model_version"],
             result["config_version"], result["reference_version"], result["processing_time_s"],
             error_count(result), directory, dumps(result), dumps(raw)))
        for key in ("phases", "repetitions", "features", "findings"):
            conn.executemany(f"INSERT INTO session_{key} VALUES (?,?,?)",
                             ((uid, i, dumps(item)) for i, item in enumerate(result[key])))
        conn.executemany("INSERT INTO session_artifacts VALUES (?,?,?)",
                         ((uid, key, path) for key, path in result["artifacts"].items()))


def list_sessions(db, sport=None, exercise=None, student=None, since=None, until=None, query=""):
    filters, params = [], []
    for column, operation, value in (
        ("e.sport_id", "=", sport), ("s.exercise_id", "=", exercise), ("s.student_id", "=", student),
        ("substr(s.scored_at,1,10)", ">=", since), ("substr(s.scored_at,1,10)", "<=", until),
    ):
        if value is not None:
            filters.append(f"{column}{operation}?")
            params.append(value)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    rows = db.rows("""SELECT s.*, p.code, p.name, e.sport_id FROM sessions s
                   JOIN students p ON p.id=s.student_id JOIN exercises e ON e.id=s.exercise_id"""
                   + where + " ORDER BY s.scored_at DESC, s.rowid DESC", params)
    term = query.strip().casefold()
    return [r for r in rows if term in " ".join((r["uid"], r["name"], r["code"])).casefold()]


def get_session(db, uid):
    result = db.rows("""SELECT s.*, p.code, p.name FROM sessions s
                         JOIN students p ON p.id=s.student_id WHERE uid=?""", (uid,))
    if not result:
        raise ValueError("Không tìm thấy phiên phân tích.")
    row = result[0]
    return json.loads(row["normalized_json"]), db.storage / row["directory"], row


def delete_session(db, uid):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE uid=?", (uid,))


def active_reference(db, exercise):
    rows = db.rows("SELECT * FROM reference_profiles WHERE exercise_id=? AND active=1", (exercise,))
    return db.storage / rows[0]["path"] if rows else None


def set_reference(db, exercise, version, path):
    relative = Path(path).resolve().relative_to(db.storage).as_posix()
    with db.connect() as conn:
        conn.execute("UPDATE reference_profiles SET active=0 WHERE exercise_id=?", (exercise,))
        conn.execute("""INSERT INTO reference_profiles VALUES (?,?,?,?,1)
                        ON CONFLICT(exercise_id,version) DO UPDATE SET active=1""",
                     (exercise, version, relative, local_timestamp()))

