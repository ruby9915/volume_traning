import logging
import sqlite3
from pathlib import Path

from fastapi import Request

from .config import get_settings
from .seed import seed, tags_to_text
from .seed_data.exercises import ASSISTED_EXERCISES, EXERCISES
from .seed_data.secondary import SECONDARY

logger = logging.getLogger("app.db")

# §6.1 추정 1RM(Epley) — set_volume 별칭 `sv` 기준 SQL 식. 웜업 제외·weight>0·1≤reps≤12
# 밖이면 NULL. 세트 저장 응답의 PR 플래그(routers/sessions)와 stats 집계가 같은 식을 쓴다.
# §18.2: 보조 머신 종목(is_assisted)은 입력 중량이 "덜어 주는 무게"라 중량 PR·추정 1RM에서 뺀다.
E1RM_EXPR = (
    "CASE WHEN sv.is_warmup = 0 AND sv.weight_kg > 0 AND sv.is_assisted = 0"
    " AND sv.reps BETWEEN 1 AND 12"
    " THEN sv.weight_kg * (1 + sv.reps / 30.0) END"
)

# set_volume VIEW 단일 정의 (§3.2·§10). v2: user_id 패스스루 + 체중 조회가 세션 소유자 기준,
# target_id 패스스루 (볼륨은 세트의 타겟에 100% 귀속 — 집계는 target_path와 JOIN).
# v9 (§15): machine_id 패스스루 — PR은 (사용자, 종목, 머신) 범위로 센다. 볼륨 식은 그대로.
# v10 (§17.1): 한팔 세트(is_one_arm)는 중량 배수를 곱하지 않는다 — 배수가 1 이하인 종목에는 영향 없음.
# v11 (§18.1): 보조 머신 종목(exercise.is_assisted)은 입력 중량이 보조 중량이다 —
#   유효 중량 = 체중 계수 × 체중 − 보조 중량 (0 미만이면 0). is_assisted 패스스루(PR 제외용).
_BODYWEIGHT_SQL = """COALESCE(
          (SELECT bw.weight_kg FROM body_weight_log bw
           WHERE bw.user_id = s.user_id AND bw.date <= s.date
           ORDER BY bw.date DESC LIMIT 1), 0)"""

SET_VOLUME_VIEW = f"""
CREATE VIEW IF NOT EXISTS set_volume AS
SELECT
    ws.id           AS set_id,
    s.id            AS session_id,
    s.user_id       AS user_id,
    s.date          AS date,
    ws.exercise_id  AS exercise_id,
    ws.is_warmup    AS is_warmup,
    ws.weight_kg    AS weight_kg,
    ws.reps         AS reps,
    ws.target_id    AS target_id,
    ws.machine_id   AS machine_id,
    ws.is_one_arm   AS is_one_arm,
    e.is_assisted   AS is_assisted,
    ( CASE WHEN e.is_assisted = 1
        THEN MAX(e.bodyweight_factor * {_BODYWEIGHT_SQL} - ws.weight_kg, 0)
        ELSE ws.weight_kg + e.bodyweight_factor * {_BODYWEIGHT_SQL}
      END
    ) * (CASE WHEN ws.is_one_arm = 1 AND e.load_multiplier > 1 THEN 1 ELSE e.load_multiplier END)
      * ws.reps AS volume_kg
FROM workout_set ws
JOIN workout_session s ON s.id = ws.session_id
JOIN exercise e        ON e.id = ws.exercise_id;
"""

# 타겟 행 → (근육 level 2 코드, 부위) 경로. level 3 행은 parent가 근육, level 2 행은 자기 자신.
TARGET_PATH_VIEW = """
CREATE VIEW IF NOT EXISTS target_path AS
SELECT
    t.id                             AS id,
    t.code                           AS code,
    t.name_ko                        AS name_ko,
    t.level                          AS level,
    t.region                         AS region,
    COALESCE(p.code, t.code)         AS muscle_code,
    COALESCE(p.name_ko, t.name_ko)   AS muscle_name_ko,
    CASE WHEN t.level = 3 THEN t.code END AS detail_code
FROM muscle_group t
LEFT JOIN muscle_group p ON p.id = t.parent_id;
"""

# §19 세트 타겟 여러 개 — 대표 타겟은 workout_set.target_id, 추가 타겟은 workout_set_extra_target.
# set_target: 세트의 타겟마다 한 행 (position 0 = 대표).
SET_TARGET_VIEW = """
CREATE VIEW IF NOT EXISTS set_target AS
SELECT ws.id AS set_id, ws.target_id AS target_id, 0 AS position FROM workout_set ws
UNION ALL
SELECT x.set_id AS set_id, x.target_id AS target_id, x.position AS position
FROM workout_set_extra_target x;
"""

# §19.2 부위 귀속용 — set_volume과 같은 열, 세트의 타겟마다 한 행. volume_kg는 타겟 수로 똑같이
# 나눈 몫이라 타겟별 합계가 총볼륨과 일치한다. 세트 수는 COUNT(DISTINCT set_id)로 센다
# (타겟 둘이 같은 근육이면 그 근육에 1세트). 총볼륨·PR·e1RM은 여전히 set_volume을 쓴다.
SET_TARGET_VOLUME_VIEW = """
CREATE VIEW IF NOT EXISTS set_target_volume AS
SELECT
    sv.set_id       AS set_id,
    sv.session_id   AS session_id,
    sv.user_id      AS user_id,
    sv.date         AS date,
    sv.exercise_id  AS exercise_id,
    sv.is_warmup    AS is_warmup,
    sv.weight_kg    AS weight_kg,
    sv.reps         AS reps,
    st.target_id    AS target_id,
    sv.machine_id   AS machine_id,
    sv.is_one_arm   AS is_one_arm,
    sv.is_assisted  AS is_assisted,
    sv.volume_kg / (1 + (SELECT COUNT(*) FROM workout_set_extra_target x
                         WHERE x.set_id = sv.set_id)) AS volume_kg
FROM set_volume sv
JOIN set_target st ON st.set_id = sv.set_id;
"""

# §11.2 간접(협응근) 귀속 — 보조 데이터 전용. 세트 하나가 "간접 후보" 근육마다 한 행:
#   후보 = 종목의 보조 근육(exercise_secondary_target) ∪ 종목 기본 타겟(대표 + 추가, §19)
#   단, 세트 타겟(여러 개면 그 전부)과 같은 근육(level 2)이면 제외 → 한 세트가 같은 근육에
#   직접+간접으로 겹치지 않는다.
# 근육 단위로 DISTINCT — 세부 2개가 같은 근육이어도 한 번만. 가중치(0.5)는 조회 시 곱한다.
# 총볼륨·PR·set_volume에는 절대 섞이지 않는다 (직접 귀속이 정본, §10.2).
SET_INDIRECT_VIEW = """
CREATE VIEW IF NOT EXISTS set_indirect AS
SELECT DISTINCT
    sv.set_id       AS set_id,
    sv.session_id   AS session_id,
    sv.user_id      AS user_id,
    sv.date         AS date,
    sv.exercise_id  AS exercise_id,
    sv.is_warmup    AS is_warmup,
    sv.weight_kg    AS weight_kg,
    sv.reps         AS reps,
    sv.volume_kg    AS volume_kg,
    ip.muscle_code  AS muscle_code,
    ip.region       AS region
FROM set_volume sv
JOIN (
    SELECT exercise_id, target_id FROM exercise_secondary_target
    UNION
    SELECT id AS exercise_id, default_target_id AS target_id FROM exercise
    WHERE default_target_id IS NOT NULL
    UNION
    SELECT exercise_id, target_id FROM exercise_extra_target
) cand ON cand.exercise_id = sv.exercise_id
JOIN target_path ip ON ip.id = cand.target_id
WHERE sv.target_id IS NOT NULL
  AND ip.muscle_code NOT IN (
    SELECT stp.muscle_code FROM set_target st
    JOIN target_path stp ON stp.id = st.target_id
    WHERE st.set_id = sv.set_id
  );
"""

DDL = """
CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    display_name  TEXT    NOT NULL,
    is_admin      INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0,1)),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    -- §13 프로필: 한 줄 소개, 아바타(이모지 등 짧은 문자열; NULL = 이니셜), 친구에게 기록 공개
    bio               TEXT,
    avatar            TEXT,
    share_with_friends INTEGER NOT NULL DEFAULT 1 CHECK (share_with_friends IN (0,1))
);

-- §13 친구: 요청(pending) → 수락(accepted). 수락된 관계는 양방향. 거절·끊기는 행 삭제.
CREATE TABLE IF NOT EXISTS friendship (
    id           INTEGER PRIMARY KEY,
    requester_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    addressee_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    status       TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted')),
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    responded_at TEXT,
    UNIQUE (requester_id, addressee_id),
    CHECK (requester_id != addressee_id)
);

CREATE TABLE IF NOT EXISTS muscle_group (
    id         INTEGER PRIMARY KEY,
    code       TEXT    NOT NULL UNIQUE,
    name_ko    TEXT    NOT NULL,
    region     TEXT    NOT NULL CHECK (region IN
               ('chest','back','shoulders','arms','legs','core')),
    sort_order INTEGER NOT NULL DEFAULT 0,
    -- §10.2 타겟 분류: level 2 = 근육, level 3 = 세부(parent_id = 근육)
    level      INTEGER NOT NULL DEFAULT 2 CHECK (level IN (2,3)),
    parent_id  INTEGER REFERENCES muscle_group(id)
);

CREATE TABLE IF NOT EXISTS machine (
    id         INTEGER PRIMARY KEY,
    brand      TEXT NOT NULL,
    model      TEXT NOT NULL,
    name_ko    TEXT NOT NULL,
    target_id  INTEGER REFERENCES muscle_group(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (brand, model)
);

CREATE TABLE IF NOT EXISTS exercise (
    id                INTEGER PRIMARY KEY,
    name_ko           TEXT NOT NULL UNIQUE,
    name_en           TEXT,
    bodyweight_factor REAL NOT NULL DEFAULT 0
                      CHECK (bodyweight_factor >= 0 AND bodyweight_factor <= 1),
    load_multiplier   REAL NOT NULL DEFAULT 1 CHECK (load_multiplier > 0),
    is_builtin        INTEGER NOT NULL DEFAULT 0 CHECK (is_builtin IN (0,1)),
    is_archived       INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0,1)),
    note              TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    -- §10.3: 계열(base_movement)만 전용 필드, 나머지 속성은 tags(쉼표 구분) 자유 태그
    base_movement     TEXT,
    aliases           TEXT,
    tags              TEXT,
    -- §10.3: 기본 타겟 (세트 저장 시 target 미지정이면 이 값), 소유자(NULL = 내장 공용)
    default_target_id INTEGER REFERENCES muscle_group(id),
    user_id           INTEGER REFERENCES user(id),
    -- v9(§15)부터 쓰지 않는다 — 머신은 세트(workout_set.machine_id)에 붙는다. 컬럼은 v8 코드로
    -- 되돌릴 때 같은 DB를 그대로 열 수 있게 남겨 둔다 (읽지도 쓰지도 않음).
    machine_id        INTEGER REFERENCES machine(id),
    -- §18 보조 머신 종목(어시스티드 딥스·풀업): 입력 중량 = 보조 중량 → 볼륨은 체중에서 뺀 값으로 센다
    is_assisted       INTEGER NOT NULL DEFAULT 0 CHECK (is_assisted IN (0,1))
);

CREATE TABLE IF NOT EXISTS favorite (
    user_id     INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    exercise_id INTEGER NOT NULL REFERENCES exercise(id) ON DELETE CASCADE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, exercise_id)
);

-- §10.4 내 머신 — 아카이브(machine)에서 골라 담은 사용자별 목록. 머신 칩·"머신으로 시작"은 이 목록만 보여준다.
CREATE TABLE IF NOT EXISTS user_machine (
    user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    machine_id INTEGER NOT NULL REFERENCES machine(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, machine_id)
);

-- §11.2 종목의 보조(협응) 근육 — 간접 볼륨 후보. 기본 타겟은 여기 넣지 않는다 (VIEW가 합친다)
CREATE TABLE IF NOT EXISTS exercise_secondary_target (
    exercise_id INTEGER NOT NULL REFERENCES exercise(id) ON DELETE CASCADE,
    target_id   INTEGER NOT NULL REFERENCES muscle_group(id),
    PRIMARY KEY (exercise_id, target_id)
);

-- §19 종목의 추가 기본 타겟 — 대표는 exercise.default_target_id, 여기는 그 밖(position 1, 2)
CREATE TABLE IF NOT EXISTS exercise_extra_target (
    exercise_id INTEGER NOT NULL REFERENCES exercise(id) ON DELETE CASCADE,
    target_id   INTEGER NOT NULL REFERENCES muscle_group(id),
    position    INTEGER NOT NULL,
    PRIMARY KEY (exercise_id, target_id)
);

CREATE TABLE IF NOT EXISTS workout_session (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER REFERENCES user(id),
    date       TEXT NOT NULL,
    note       TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_session_date ON workout_session(date);

CREATE TABLE IF NOT EXISTS workout_set (
    id          INTEGER PRIMARY KEY,
    client_id   TEXT UNIQUE,
    session_id  INTEGER NOT NULL REFERENCES workout_session(id) ON DELETE CASCADE,
    exercise_id INTEGER NOT NULL REFERENCES exercise(id),
    set_index   INTEGER NOT NULL,
    weight_kg   REAL    NOT NULL DEFAULT 0 CHECK (weight_kg >= 0),
    reps        INTEGER NOT NULL CHECK (reps > 0),
    is_warmup   INTEGER NOT NULL DEFAULT 0 CHECK (is_warmup IN (0,1)),
    rpe         REAL    CHECK (rpe IS NULL OR (rpe >= 1 AND rpe <= 10)),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    -- §10.2 세트의 타겟 (앱이 항상 채운다 — NULL은 마이그레이션 중간 상태에서만)
    target_id   INTEGER REFERENCES muscle_group(id),
    -- §14 운동 방식 (드롭·슈퍼세트·컴파운드·자이언트·레스트포즈). NULL = 일반 세트. 볼륨 계산 무관.
    technique   TEXT CHECK (technique IS NULL OR technique IN ('drop', 'superset', 'compound', 'giant', 'rest_pause')),
    -- §15 세트를 수행한 머신. NULL = 머신 없음(프리웨이트·미기록). PR·지난 기록의 범위가 된다.
    machine_id  INTEGER REFERENCES machine(id),
    -- §17.1 한팔 세트: 1이면 볼륨에 종목의 중량 배수(load_multiplier)를 곱하지 않는다
    -- (덤벨 한 개로 한쪽만 한 세트). 배수가 1 이하인 종목에서는 앱이 항상 0으로 저장한다.
    is_one_arm  INTEGER NOT NULL DEFAULT 0 CHECK (is_one_arm IN (0,1)),
    -- §17.2 종목 카드: 한 세션에서 block_key가 같은 세트가 한 카드. 같은 종목을 다른 종목 뒤에
    -- 다시 하면 새 키(새 카드). 앱이 항상 채운다 — NULL은 v9 코드가 넣은 행에서만.
    block_key   TEXT
);

-- §19 세트의 추가 타겟 — 대표는 workout_set.target_id, 여기는 그 밖(position 1, 2)
CREATE TABLE IF NOT EXISTS workout_set_extra_target (
    set_id    INTEGER NOT NULL REFERENCES workout_set(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES muscle_group(id),
    position  INTEGER NOT NULL,
    PRIMARY KEY (set_id, target_id)
);
CREATE INDEX IF NOT EXISTS idx_set_session  ON workout_set(session_id);
CREATE INDEX IF NOT EXISTS idx_set_exercise ON workout_set(exercise_id);

CREATE TABLE IF NOT EXISTS body_weight_log (
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER REFERENCES user(id),
    date      TEXT NOT NULL,
    weight_kg REAL NOT NULL CHECK (weight_kg > 0),
    UNIQUE (user_id, date)
);
"""

SCHEMA_VERSION = 12

# v1 → v2 (§3.6): 당시 추가된 속성 6컬럼. v4에서 4개는 tags로 흡수·삭제된다.
_V2_ATTR_COLUMNS = ("base_movement", "equipment", "support", "grip", "angle", "aliases")
_V4_DROPPED_ATTR_COLUMNS = ("equipment", "support", "grip", "angle")


def _connect(db_path: str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI는 sync 의존성(require_auth)과 핸들러를 서로 다른
    # threadpool 스레드에서 돌릴 수 있다. 연결은 요청 하나가 순차적으로만 쓰므로 안전하다.
    # (v2에서 require_auth가 DB를 조회하면서 동시 요청 시 ProgrammingError 500이 났던 원인)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()
        is not None
    )


def _migrate_structure(conn: sqlite3.Connection) -> int:
    """PRAGMA user_version 기반 구조 마이그레이션. 반환: 시작 시점 버전
    (init_db가 이 값으로 어느 데이터 단계를 돌릴지 정한다. 최신이면 SCHEMA_VERSION).

    - 각 블록은 컬럼 존재 확인 기반 멱등 — 반쯤 적용된 상태에서 재기동해도 안전.
    - 버전 기록은 init_db 끝에서 한 번 (v4 데이터 단계까지 끝난 뒤). 미래 버전 DB를
      구버전 코드로 열어도 하향 기록하지 않는다.
    - VIEW는 여기서 만들지 않는다 — 구조가 끝난 뒤 _ensure_views가 단일 정의로 재생성.

    v1→v2 (§3.6): exercise 속성 컬럼 ALTER (시드 백필은 v4가 tags로 대체하므로 생략).
    v2→v3 (§3.7): workout_set.intent_muscle_group_id ALTER.
    v3→v4 (§10): user/machine/favorite 테이블(DDL), muscle_group 계층 컬럼,
      exercise(user_id·default_target_id·tags·machine_id, 속성 4컬럼 → tags 후 DROP),
      workout_set.intent_muscle_group_id → target_id RENAME,
      workout_session.user_id, body_weight_log 재구축(UNIQUE(user_id, date)).
    v4→v5 (§11.2): exercise_secondary_target 테이블(DDL) + set_indirect VIEW. 구조 변경 없음 —
      데이터 단계(_apply_v5_data)가 내장 종목의 보조 근육을 시드로 채운다.
    v5→v6 (§10.4 내 머신): user_machine 테이블(DDL). 구조 변경 없음 — 데이터 단계(_apply_v6_data)가
      사용자가 이미 종목에 연결해 둔 머신을 내 머신으로 등록한다.
    v6→v7 (§13 프로필·친구): user.bio/avatar/share_with_friends ALTER, friendship 테이블(DDL). 데이터 단계 없음.
    v7→v8 (§14 운동 방식): workout_set.technique ALTER. 데이터 단계 없음.
    v8→v9 (§15 세트의 머신): workout_set.machine_id ALTER. 데이터 단계(_apply_v9_data)가 종목에
      연결돼 있던 머신을 그 종목의 세트로 옮긴다. exercise.machine_id는 지우지 않는다(v8 코드 호환).
    v9→v10 (§17 한팔 세트·종목 카드): workout_set.is_one_arm(기본 0)·block_key ALTER. 데이터 단계
      (_apply_v10_data)가 기존 세트를 입력 순서대로 카드에 나눠 담는다. 볼륨은 그대로(전부 양팔).
    v10→v11 (§18 보조 머신 종목): exercise.is_assisted(기본 0) ALTER. 데이터 단계(_apply_v11_data)가
      내장 어시스티드 딥스·풀업을 보조 머신 종목으로 바꾼다(체중 계수 0.5 근사 → 1.0, 별칭 추가).
      그 종목들의 기존 세트 볼륨이 (보조 중량 + 0.5×체중) → (체중 − 보조 중량)으로 달라진다.
    v11→v12 (§19 세트 타겟 여러 개): workout_set_extra_target·exercise_extra_target 테이블(DDL) +
      set_target·set_target_volume VIEW. 구조 변경·데이터 단계 없음 — 기존 세트는 타겟 1개 그대로.
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= SCHEMA_VERSION:
        return version

    if version < 2 and "base_movement" not in _columns(conn, "exercise"):
        # 진짜 v1 테이블만 (신규 DB는 DDL이 이미 v4 형태라 건너뛴다)
        for col in _V2_ATTR_COLUMNS:
            conn.execute(f"ALTER TABLE exercise ADD COLUMN {col} TEXT")
    if version < 3:
        ws = _columns(conn, "workout_set")
        if "intent_muscle_group_id" not in ws and "target_id" not in ws:
            conn.execute(
                "ALTER TABLE workout_set ADD COLUMN"
                " intent_muscle_group_id INTEGER REFERENCES muscle_group(id)"
            )

    # ---- v4 ----
    # 구버전 VIEW는 삭제된 컬럼을 참조하므로 구조 변경 전에 내린다 (_ensure_views가 재생성)
    for view in ("set_indirect", "set_target_volume", "set_target", "set_volume", "target_path"):
        conn.execute(f"DROP VIEW IF EXISTS {view}")

    mg = _columns(conn, "muscle_group")
    if "level" not in mg:
        conn.execute("ALTER TABLE muscle_group ADD COLUMN level INTEGER NOT NULL DEFAULT 2")
    if "parent_id" not in mg:
        conn.execute("ALTER TABLE muscle_group ADD COLUMN parent_id INTEGER REFERENCES muscle_group(id)")

    ex = _columns(conn, "exercise")
    for col, ddl in (
        ("tags", "TEXT"),
        ("default_target_id", "INTEGER REFERENCES muscle_group(id)"),
        ("user_id", "INTEGER REFERENCES user(id)"),
        ("machine_id", "INTEGER REFERENCES machine(id)"),
    ):
        if col not in ex:
            conn.execute(f"ALTER TABLE exercise ADD COLUMN {col} {ddl}")
    if any(c in ex for c in _V4_DROPPED_ATTR_COLUMNS):
        present = [c for c in _V4_DROPPED_ATTR_COLUMNS if c in ex]
        rows = conn.execute(
            f"SELECT id, tags, {', '.join(present)} FROM exercise"
        ).fetchall()
        for r in rows:
            merged = [r["tags"]] + [r[c] for c in present]
            parts: list[str] = []
            for chunk in merged:
                for t in (chunk or "").split(","):
                    t = t.strip()
                    if t and t not in parts:
                        parts.append(t)
            conn.execute(
                "UPDATE exercise SET tags = ? WHERE id = ?",
                (",".join(parts) if parts else None, r["id"]),
            )
        for c in present:
            conn.execute(f"ALTER TABLE exercise DROP COLUMN {c}")

    ws = _columns(conn, "workout_set")
    if "target_id" not in ws:
        if "intent_muscle_group_id" in ws:
            conn.execute("ALTER TABLE workout_set RENAME COLUMN intent_muscle_group_id TO target_id")
        else:
            conn.execute(
                "ALTER TABLE workout_set ADD COLUMN target_id INTEGER REFERENCES muscle_group(id)"
            )

    if "user_id" not in _columns(conn, "workout_session"):
        conn.execute("ALTER TABLE workout_session ADD COLUMN user_id INTEGER REFERENCES user(id)")

    # v6→v7 (§13): 프로필 컬럼. 신규 DB는 DDL이 이미 갖고 있어 건너뛴다.
    ucols = _columns(conn, "user")
    if "bio" not in ucols:
        conn.execute("ALTER TABLE user ADD COLUMN bio TEXT")
    if "avatar" not in ucols:
        conn.execute("ALTER TABLE user ADD COLUMN avatar TEXT")
    if "share_with_friends" not in ucols:
        conn.execute(
            "ALTER TABLE user ADD COLUMN share_with_friends INTEGER NOT NULL DEFAULT 1"
            " CHECK (share_with_friends IN (0,1))"
        )

    # v7→v8 (§14): 세트 운동 방식
    if "technique" not in _columns(conn, "workout_set"):
        conn.execute(
            "ALTER TABLE workout_set ADD COLUMN technique TEXT CHECK (technique IS NULL OR"
            " technique IN ('drop', 'superset', 'compound', 'giant', 'rest_pause'))"
        )

    # v8→v9 (§15): 세트의 머신
    if "machine_id" not in _columns(conn, "workout_set"):
        conn.execute("ALTER TABLE workout_set ADD COLUMN machine_id INTEGER REFERENCES machine(id)")

    # v9→v10 (§17): 한팔 세트, 종목 카드
    ws = _columns(conn, "workout_set")
    if "is_one_arm" not in ws:
        conn.execute(
            "ALTER TABLE workout_set ADD COLUMN is_one_arm INTEGER NOT NULL DEFAULT 0"
            " CHECK (is_one_arm IN (0,1))"
        )
    if "block_key" not in ws:
        conn.execute("ALTER TABLE workout_set ADD COLUMN block_key TEXT")

    # v10→v11 (§18): 보조 머신 종목
    if "is_assisted" not in _columns(conn, "exercise"):
        conn.execute(
            "ALTER TABLE exercise ADD COLUMN is_assisted INTEGER NOT NULL DEFAULT 0"
            " CHECK (is_assisted IN (0,1))"
        )

    if "user_id" not in _columns(conn, "body_weight_log"):
        # UNIQUE(date) → UNIQUE(user_id, date): 제약 변경은 테이블 재구축이 정석
        conn.execute(
            """
            CREATE TABLE body_weight_log_v4 (
                id        INTEGER PRIMARY KEY,
                user_id   INTEGER REFERENCES user(id),
                date      TEXT NOT NULL,
                weight_kg REAL NOT NULL CHECK (weight_kg > 0),
                UNIQUE (user_id, date)
            )
            """
        )
        conn.execute(
            "INSERT INTO body_weight_log_v4 (id, user_id, date, weight_kg)"
            " SELECT id, NULL, date, weight_kg FROM body_weight_log"
        )
        conn.execute("DROP TABLE body_weight_log")
        conn.execute("ALTER TABLE body_weight_log_v4 RENAME TO body_weight_log")
    return version


def _ensure_views(conn: sqlite3.Connection) -> None:
    for view in ("set_indirect", "set_target_volume", "set_target", "set_volume", "target_path"):
        conn.execute(f"DROP VIEW IF EXISTS {view}")
    conn.execute(SET_VOLUME_VIEW)
    conn.execute(TARGET_PATH_VIEW)
    conn.execute(SET_TARGET_VIEW)
    conn.execute(SET_TARGET_VOLUME_VIEW)
    conn.execute(SET_INDIRECT_VIEW)
    # v4 컬럼(user_id)에 걸리는 인덱스는 마이그레이션 뒤에만 만들 수 있다 (DDL 단계엔 컬럼이 없을 수 있음)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_session_user ON workout_session(user_id, date)")
    # v9: "이 머신으로 기록한 종목" 조회용 (§15.4)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_set_machine ON workout_set(machine_id)")


def _normalize_name(name: str) -> str:
    return name.replace(" ", "").replace("푸쉬", "푸시").replace("이지바", "EZ바").lower()


# v3 커스텀 종목 → 내장 종목 병합 표 (정규화 이름이 같으면 자동, 아래는 그 외 명시 매핑)
# 사용자 결정(2026-09-08): "남아 있는 기록은 새 카테고리 이름으로 바꿔서 병합"
CUSTOM_MERGE_MAP: dict[str, str] = {
    "스탠딩 바벨 스쿼트": "백스쿼트",
    "스탠딩 이지바 컬": "EZ바 컬",
    "오버헤드 케이블 푸쉬다운": "케이블 오버헤드 트라이셉스 익스텐션",
    "스탠딩 원암 케이블 푸쉬다운": "원암 케이블 푸시다운",
    "시티드 디클라인 체스트 프레스 머신": "디클라인 프레스 머신",
    "암풀다운": "스트레이트 암 풀다운",
}


def _apply_v4_data(conn: sqlite3.Connection) -> list[str]:
    """v4 데이터 단계 (seed 이후 실행). 반환: 병합 로그.

    1. 사용자 테이블이 비어 있으면 .env(ADMIN_USERNAME/APP_PASSWORD)로 첫 관리자 생성
    2. 소유자 없는 세션·체중·커스텀 종목을 관리자에게 귀속
    3. 내장 종목의 기본 타겟·계열·태그·별칭을 시드 값으로 채움 (default_target 비어 있는 행만)
    4. 커스텀 종목의 기본 타겟 = 옛 주동근 첫 번째 (exercise_muscle이 남아 있을 때)
    5. 세트의 target_id 비어 있으면 종목 기본 타겟
    6. exercise_muscle 삭제, 관리자 즐겨찾기 초기값(세트 수 상위 15), 커스텀→내장 병합
    """
    from .auth import hash_password

    log: list[str] = []
    settings = get_settings()
    admin = conn.execute("SELECT id FROM user WHERE is_admin = 1 ORDER BY id LIMIT 1").fetchone()
    if admin is None:
        conn.execute(
            "INSERT INTO user (username, password_hash, display_name, is_admin) VALUES (?, ?, ?, 1)",
            (settings.ADMIN_USERNAME, hash_password(settings.APP_PASSWORD), settings.ADMIN_USERNAME),
        )
        admin_id = conn.execute("SELECT id FROM user WHERE username = ?", (settings.ADMIN_USERNAME,)).fetchone()[0]
        log.append(f"admin user created: {settings.ADMIN_USERNAME}")
    else:
        admin_id = admin["id"]

    conn.execute("UPDATE workout_session SET user_id = ? WHERE user_id IS NULL", (admin_id,))
    conn.execute("UPDATE body_weight_log SET user_id = ? WHERE user_id IS NULL", (admin_id,))
    conn.execute("UPDATE exercise SET user_id = ? WHERE is_builtin = 0 AND user_id IS NULL", (admin_id,))

    seed_by_name = {e[0]: e for e in EXERCISES}
    for r in conn.execute(
        "SELECT id, name_ko FROM exercise WHERE is_builtin = 1 AND default_target_id IS NULL"
    ).fetchall():
        s = seed_by_name.get(r["name_ko"])
        if s is None:
            continue
        _, name_en, base, tags, target, _bw, _mult, aliases = s
        conn.execute(
            "UPDATE exercise SET name_en = COALESCE(name_en, ?), base_movement = ?, tags = ?,"
            " aliases = ?, default_target_id = (SELECT id FROM muscle_group WHERE code = ?)"
            " WHERE id = ?",
            (name_en, base, tags_to_text(tags), aliases, target, r["id"]),
        )

    if _table_exists(conn, "exercise_muscle"):
        conn.execute(
            """
            UPDATE exercise SET default_target_id = (
                SELECT em.muscle_group_id FROM exercise_muscle em
                JOIN muscle_group mg ON mg.id = em.muscle_group_id
                WHERE em.exercise_id = exercise.id
                ORDER BY CASE em.role WHEN 'primary' THEN 0 ELSE 1 END, mg.sort_order
                LIMIT 1
            ) WHERE default_target_id IS NULL
            """
        )
        conn.execute("DROP TABLE exercise_muscle")
    # 시드에도 옛 매핑에도 없는 행(이론상 없음)은 '가슴'으로 두지 않고 NULL 유지 → API가 422로 드러낸다

    conn.execute(
        "UPDATE workout_set SET target_id = (SELECT default_target_id FROM exercise e"
        " WHERE e.id = workout_set.exercise_id) WHERE target_id IS NULL"
    )

    # 커스텀 → 내장 (정규화 이름 일치 + 명시 매핑).
    # - 내장 행이 따로 있으면: 세트를 옮기고 커스텀 삭제 (병합)
    # - 이름이 라이브러리와 같아 시드 INSERT가 무시된 경우: 그 행을 내장으로 승격 (id·기록 보존)
    seed_by_norm = {_normalize_name(e[0]): e for e in EXERCISES}
    builtin_by_norm = {
        _normalize_name(r["name_ko"]): r["id"]
        for r in conn.execute("SELECT id, name_ko FROM exercise WHERE is_builtin = 1").fetchall()
    }
    for c in conn.execute("SELECT id, name_ko FROM exercise WHERE is_builtin = 0").fetchall():
        mapped = CUSTOM_MERGE_MAP.get(c["name_ko"])
        key = _normalize_name(mapped) if mapped else _normalize_name(c["name_ko"])
        builtin_id = builtin_by_norm.get(key)
        if builtin_id is not None and builtin_id != c["id"]:
            moved = conn.execute(
                "UPDATE workout_set SET exercise_id = ? WHERE exercise_id = ?",
                (builtin_id, c["id"]),
            ).rowcount
            conn.execute("DELETE FROM favorite WHERE exercise_id = ?", (c["id"],))
            conn.execute("DELETE FROM exercise WHERE id = ?", (c["id"],))
            name = conn.execute(
                "SELECT name_ko FROM exercise WHERE id = ?", (builtin_id,)
            ).fetchone()[0]
            log.append(f"custom merged: {c['name_ko']} -> {name} ({moved} sets)")
        elif key in seed_by_norm:
            name_ko, name_en, base, tags, target, bw, mult, aliases = seed_by_norm[key]
            conn.execute(
                "UPDATE exercise SET name_ko = ?, name_en = ?, base_movement = ?, tags = ?,"
                " aliases = ?, bodyweight_factor = ?, load_multiplier = ?, is_builtin = 1,"
                " user_id = NULL,"
                " default_target_id = (SELECT id FROM muscle_group WHERE code = ?)"
                " WHERE id = ?",
                (name_ko, name_en, base, tags_to_text(tags), aliases, bw, mult, target, c["id"]),
            )
            builtin_by_norm[key] = c["id"]
            log.append(f"custom promoted: {c['name_ko']} -> builtin '{name_ko}'")
        else:
            log.append(f"custom kept: {c['name_ko']}")

    if conn.execute("SELECT 1 FROM favorite WHERE user_id = ? LIMIT 1", (admin_id,)).fetchone() is None:
        top = conn.execute(
            """
            SELECT ws.exercise_id AS eid, COUNT(*) AS c
            FROM workout_set ws JOIN workout_session s ON s.id = ws.session_id
            WHERE s.user_id = ?
            GROUP BY ws.exercise_id ORDER BY c DESC, MAX(s.date) DESC LIMIT 15
            """,
            (admin_id,),
        ).fetchall()
        for i, r in enumerate(top):
            conn.execute(
                "INSERT OR IGNORE INTO favorite (user_id, exercise_id, sort_order) VALUES (?, ?, ?)",
                (admin_id, r["eid"], i),
            )
        if top:
            log.append(f"favorites seeded for admin: {len(top)}")
    return log


def _apply_v5_data(conn: sqlite3.Connection) -> list[str]:
    """v5 데이터 단계 (§11.2): 보조 근육이 하나도 없는 내장 종목에 시드 초안을 채운다.

    한 번만 — 이후 관리자가 앱에서 고친 값(비우기 포함)을 재기동이 덮어쓰지 않는다.
    새로 추가되는 내장 종목은 seed_exercises가 INSERT 시점에 함께 넣는다.
    """
    filled = 0
    for r in conn.execute(
        """
        SELECT e.id, e.name_ko, e.default_target_id FROM exercise e
        WHERE e.is_builtin = 1
          AND NOT EXISTS (SELECT 1 FROM exercise_secondary_target t WHERE t.exercise_id = e.id)
        """
    ).fetchall():
        codes = SECONDARY.get(r["name_ko"], ())
        for code in codes:
            conn.execute(
                "INSERT OR IGNORE INTO exercise_secondary_target (exercise_id, target_id)"
                " SELECT ?, id FROM muscle_group WHERE code = ? AND id != ?",
                (r["id"], code, r["default_target_id"]),
            )
        if codes:
            filled += 1
    return [f"secondary targets seeded: {filled} exercises"] if filled else []


def _apply_v6_data(conn: sqlite3.Connection) -> list[str]:
    """v6 데이터 단계 (§10.4): 커스텀 종목에 연결된 머신을 소유자의 내 머신으로 등록 (한 번).

    이후에는 종목 폼에서 아카이브 검색으로 담거나, 직접 추가한 머신이 자동으로 들어간다.
    """
    cur = conn.execute(
        "INSERT OR IGNORE INTO user_machine (user_id, machine_id)"
        " SELECT DISTINCT e.user_id, e.machine_id FROM exercise e"
        " WHERE e.user_id IS NOT NULL AND e.machine_id IS NOT NULL"
    )
    return [f"user machines backfilled: {cur.rowcount}"] if cur.rowcount else []


# v8에서 머신 이름으로 만든 커스텀 종목 → 같은 동작의 내장 종목 (§15.6, 사용자 위임 결정 2026-11-13).
# "종목은 동작 하나, 머신은 세트마다"가 되면서 머신 이름 종목은 내장 종목 + 세트의 머신으로 표현된다.
V9_MACHINE_EXERCISE_MERGE: dict[str, str] = {
    "해머 mts 로우": "아이소 래터럴 로우",
}


def _apply_v9_data(conn: sqlite3.Connection) -> list[str]:
    """v9 데이터 단계 (§15.6, 한 번).

    1. 종목에 연결돼 있던 머신을 그 종목의 세트로 옮긴다 (세트에 머신이 없는 것만).
    2. V9_MACHINE_EXERCISE_MERGE의 커스텀 종목을 내장 종목으로 합친다 — 세트·즐겨찾기를 옮기고
       커스텀 행을 지운다. 체중 계수·중량 배수가 다르면 볼륨이 달라지므로 합치지 않는다.
    """
    log: list[str] = []
    cur = conn.execute(
        "UPDATE workout_set SET machine_id ="
        " (SELECT e.machine_id FROM exercise e WHERE e.id = workout_set.exercise_id)"
        " WHERE machine_id IS NULL"
        " AND exercise_id IN (SELECT id FROM exercise WHERE machine_id IS NOT NULL)"
    )
    if cur.rowcount:
        log.append(f"set machines backfilled: {cur.rowcount}")

    for custom_name, builtin_name in V9_MACHINE_EXERCISE_MERGE.items():
        src = conn.execute(
            "SELECT id, bodyweight_factor, load_multiplier FROM exercise"
            " WHERE name_ko = ? AND is_builtin = 0",
            (custom_name,),
        ).fetchone()
        dst = conn.execute(
            "SELECT id, bodyweight_factor, load_multiplier FROM exercise"
            " WHERE name_ko = ? AND is_builtin = 1",
            (builtin_name,),
        ).fetchone()
        if src is None or dst is None:
            continue
        if (src["bodyweight_factor"], src["load_multiplier"]) != (
            dst["bodyweight_factor"], dst["load_multiplier"],
        ):
            log.append(f"machine exercise kept (volume factors differ): {custom_name}")
            continue
        moved = conn.execute(
            "UPDATE workout_set SET exercise_id = ? WHERE exercise_id = ?", (dst["id"], src["id"])
        ).rowcount
        conn.execute(
            "INSERT OR IGNORE INTO favorite (user_id, exercise_id, sort_order)"
            " SELECT user_id, ?, sort_order FROM favorite WHERE exercise_id = ?",
            (dst["id"], src["id"]),
        )
        conn.execute("DELETE FROM favorite WHERE exercise_id = ?", (src["id"],))
        conn.execute("DELETE FROM exercise WHERE id = ?", (src["id"],))
        log.append(f"machine exercise merged: {custom_name} -> {builtin_name} ({moved} sets)")
    return log


def _apply_v10_data(conn: sqlite3.Connection) -> list[str]:
    """v10 데이터 단계 (§17.2, 한 번): 카드가 없는 세트를 세션 안 입력 순서(set_index)대로 훑어,
    종목이 바뀔 때마다 새 카드에 담는다.

    v9까지는 한 세션의 같은 종목이 언제 했든 카드 하나로 보였다. 입력 순서는 그대로 남아 있으므로
    "암풀다운 → 풀업 → 암풀다운"은 카드 셋으로 나뉜다. 세트의 값·볼륨은 건드리지 않는다.
    되돌리는 법(세션·종목당 카드 하나): SETTING §17.4.
    """
    rows = conn.execute(
        "SELECT id, session_id, exercise_id FROM workout_set WHERE block_key IS NULL"
        " ORDER BY session_id, set_index, id"
    ).fetchall()
    updates: list[tuple[str, int]] = []
    prev: tuple[int, int] | None = None
    card_no = 0
    for r in rows:
        if prev is None or prev[0] != r["session_id"]:
            card_no = 1
        elif prev[1] != r["exercise_id"]:
            card_no += 1
        prev = (r["session_id"], r["exercise_id"])
        updates.append((f"m{r['session_id']}-{card_no}", r["id"]))
    conn.executemany("UPDATE workout_set SET block_key = ? WHERE id = ?", updates)
    return [f"set cards assigned: {len(updates)} sets"] if updates else []


def _merge_aliases(current: str | None, extra: str | None) -> str | None:
    """쉼표 구분 별칭 합치기 — 이미 있는 것은 그대로 두고 없는 것만 뒤에 붙인다."""
    parts = [a.strip() for a in (current or "").split(",") if a.strip()]
    for a in (extra or "").split(","):
        a = a.strip()
        if a and a not in parts:
            parts.append(a)
    return ",".join(parts) if parts else None


def _apply_v11_data(conn: sqlite3.Connection) -> list[str]:
    """v11 데이터 단계 (§18.4, 한 번): 내장 보조 머신 종목(시드의 ASSISTED_EXERCISES)을 표시한다.

    v10까지는 보조 중량을 뺄 방법이 없어 체중 계수 0.5로 어림했다((보조 중량 + 0.5×체중) × 횟수).
    is_assisted = 1과 함께 체중 계수를 시드 값(1.0)으로 맞추고, 검색 별칭("서포트 딥스" 등)을 더한다.
    세트는 건드리지 않는다 — 볼륨은 VIEW가 다시 계산한다. 이미 표시된 종목은 건너뛴다(관리자가
    앱에서 고친 값 보존). 되돌리는 법: SETTING §18.4.
    """
    seed_by_name = {e[0]: e for e in EXERCISES}
    changed: list[str] = []
    for name in sorted(ASSISTED_EXERCISES):
        row = conn.execute(
            "SELECT id, aliases FROM exercise WHERE name_ko = ? AND is_builtin = 1 AND is_assisted = 0",
            (name,),
        ).fetchone()
        if row is None:
            continue
        seed_row = seed_by_name[name]
        conn.execute(
            "UPDATE exercise SET is_assisted = 1, bodyweight_factor = ?, aliases = ? WHERE id = ?",
            (seed_row[5], _merge_aliases(row["aliases"], seed_row[7]), row["id"]),
        )
        changed.append(name)
    return [f"assisted exercises marked: {', '.join(changed)}"] if changed else []


def init_db(db_path: str | None = None) -> list[str]:
    """스키마 생성·마이그레이션·시드. 반환: 마이그레이션 로그 (테스트·기동 로그용)."""
    conn = _connect(db_path or get_settings().DB_PATH)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(DDL)
        from_version = _migrate_structure(conn)
        _ensure_views(conn)
        seed(conn)
        log: list[str] = []
        if from_version < 4:
            log += _apply_v4_data(conn)
        if from_version < 5:
            log += _apply_v5_data(conn)
        if from_version < 6:
            log += _apply_v6_data(conn)
        if from_version < 9:
            log += _apply_v9_data(conn)
        if from_version < 10:
            log += _apply_v10_data(conn)
        if from_version < 11:
            log += _apply_v11_data(conn)
        if from_version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        for line in log:
            logger.info("migration: %s", line)
        return log
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def open_request_db() -> sqlite3.Connection:
    """요청 단위 연결 — main.py의 db 미들웨어가 연다."""
    return _connect(get_settings().DB_PATH)


def get_db(request: Request) -> sqlite3.Connection:
    """핸들러·의존성이 쓰는 요청 단위 연결 (미들웨어가 request.state.db에 넣어 둔 것).

    예전에는 yield 의존성이 응답 뒤에 commit했는데, FastAPI 0.118+에서는 그 종료 코드가 응답을
    보낸 *뒤*에 돌아 PATCH 직후의 재조회가 커밋 전 값을 읽는 경합이 있었다(§14 e2e에서 발견).
    지금은 미들웨어가 응답을 돌려주기 전에 commit(오류 응답·예외는 rollback)한다.
    """
    return request.state.db
