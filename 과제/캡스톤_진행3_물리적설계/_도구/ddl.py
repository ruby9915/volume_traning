"""content.py 의 내부 스키마를 MySQL 8.0 DDL로 옮기고, 제약조건이 뜻대로 동작하는지 점검한다.

usage:
  python ddl.py sql  <out.sql>   MySQL 8.0용 CREATE TABLE / INDEX / VIEW 를 쓴다
  python ddl.py check            같은 정의를 메모리 SQLite에 만들어 제약조건을 시험한다

check 는 문법이 아니라 '정의한 제약이 맞는 데이터는 받고 틀린 데이터는 막는지'를 본다.
SQLite에는 AUTO_INCREMENT·REGEXP·MOD·LEAST/GREATEST 가 없어서 그 부분만 바꿔 넣는다.
MySQL에서의 실행 확인은 mysql_check.sh 로 따로 한다(같은 시험을 MySQL 8.0에서 돌린다).
"""
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content as C  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def sql_type(c):
    return f"{c['type']}({c['size']})" if c["size"] else c["type"]


def create_table(t, dialect="mysql"):
    q = (lambda n: f"`{n}`") if dialect == "mysql" else (lambda n: f'"{n}"')
    lines, tail = [], []
    pk = t.get("pk") or tuple(c["name"] for c in t["cols"] if c["key"].startswith("PK"))
    for c in t["cols"]:
        parts = [q(c["name"]), sql_type(c)]
        if c["nn"] or c["name"] in pk:
            parts.append("NOT NULL")
        if c["auto"] and dialect == "mysql":
            parts.append("AUTO_INCREMENT")
        if c["default"]:
            parts.append(f"DEFAULT {c['default'][1]}")
        if c["unique"] is True:
            parts.append("UNIQUE")
        lines.append("  " + " ".join(parts))
        if c["check"]:
            tail.append(f"  CHECK ({c['check'][1]})")
        if c["fk"]:
            ref_table, ref_col = re.match(r"(\w+)\((\w+)\)", c["fk"]).groups()
            tail.append(f"  FOREIGN KEY ({q(c['name'])}) REFERENCES {q(ref_table)} ({q(ref_col)}) ON DELETE {c['ondelete']}")
    lines.append(f"  PRIMARY KEY ({', '.join(q(n) for n in pk)})")
    for u in t.get("uniques", []):
        lines.append(f"  UNIQUE ({', '.join(q(n) for n in u)})")
    for _, expr in t.get("checks", []):
        tail.append(f"  CHECK ({expr})")
    return f"CREATE TABLE {q(t['table'])} (\n" + ",\n".join(lines + tail) + "\n)"


def create_indexes(dialect="mysql"):
    q = (lambda n: f"`{n}`") if dialect == "mysql" else (lambda n: f'"{n}"')
    return [f"CREATE INDEX {name} ON {q(table)} ({', '.join(f'{q(c)} {order}' for _, c, _, order in cols)})"
            for _, table, name, cols in C.INDEXES]


def create_expr_uniques(dialect="mysql"):
    """함수 기반 UNIQUE 인덱스. MySQL 8.0.13+ 은 식마다 괄호를 한 번 더 씌운다. SQLite 는 LEAST/GREATEST 대신 MIN/MAX."""
    out = []
    for t in C.TABLES:
        for name, _, exprs, _ in t.get("expr_unique", []):
            if dialect == "mysql":
                parts = ", ".join(f"({e})" for e in exprs)
                out.append(f"CREATE UNIQUE INDEX {name} ON `{t['table']}` ({parts})")
            else:
                parts = ", ".join(e.replace("LEAST(", "MIN(").replace("GREATEST(", "MAX(") for e in exprs)
                out.append(f'CREATE UNIQUE INDEX {name} ON "{t["table"]}" ({parts})')
    return out


def mysql_script():
    out = [f"-- 헬스 운동 볼륨 기록·분석 시스템 — 내부 스키마 ({C.DBMS})",
           "-- content.py 에서 ddl.py 로 만든 파일이다. 직접 고치지 말고 content.py 를 고친 뒤 다시 만든다.",
           "-- 참조되는 테이블이 먼저 오도록 순서를 맞췄다. 빈 스키마에서 실행한다.", ""]
    for t in ordered_tables():
        out.append(f"-- {t['rel']}")
        out.append(create_table(t) + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;")
        out.append("")
    out += [s + ";" for s in create_expr_uniques()] + [""]
    out += [s + ";" for s in create_indexes()] + [""]
    out += [v.strip() + ";\n" for v in C.VIEW_SQL.values()]
    return "\n".join(out)


def ordered_tables():
    """외래키가 가리키는 테이블이 먼저 오게 정렬한다(자기 자신을 가리키는 외래키는 상관없다)."""
    done, order, pending = set(), [], list(C.TABLES)
    while pending:
        progressed = False
        for t in list(pending):
            refs = {re.match(r"(\w+)\(", c["fk"]).group(1) for c in t["cols"] if c["fk"]} - {t["table"]}
            if refs <= done:
                order.append(t); done.add(t["table"]); pending.remove(t); progressed = True
        assert progressed, "외래키가 서로를 가리킨다: " + ", ".join(t["table"] for t in pending)
    return order


def check():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.create_function("regexp", 2, lambda pattern, value: value is not None and re.search(pattern, value) is not None,
                       deterministic=True)
    db.create_function("mod", 2, lambda a, b: None if a is None else float(a) % float(b), deterministic=True)
    for t in ordered_tables():
        db.execute(create_table(t, "sqlite"))
    for s in create_expr_uniques("sqlite") + create_indexes("sqlite"):
        db.execute(s)
    for v in C.VIEW_SQL.values():
        db.execute(v)

    ok = lambda sql, *a: db.execute(sql, a)
    count = lambda table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def rejected(label, sql, *a):
        try:
            db.execute("SAVEPOINT t")
            db.execute(sql, a)
        except sqlite3.IntegrityError:
            db.execute("ROLLBACK TO t")
            return
        raise AssertionError("막혀야 하는데 들어감: " + label)

    # --- 맞는 데이터
    U0 = "INSERT INTO user (id, username, password_hash, display_name, created_at) VALUES "
    ok(U0 + "(1, 'kim.dw-01', 'h', '김', '2026-11-27 10:00:00'), (2, 'bae', 'h', '배', '2026-11-27 10:00:00'), "
            "(3, 'lee', 'h', '이', '2026-11-27 10:00:00')")
    assert db.execute("SELECT share_with_friends, is_admin FROM user WHERE id = 1").fetchone() == (1, 0), "DEFAULT"
    MG0 = "INSERT INTO muscle_group (id, code, name_ko, region, level, parent_id) VALUES "
    ok(MG0 + "(1, 'chest', '가슴', '가슴', '근육', NULL), (2, 'chest_upper', '상부', '가슴', '세부', 1), (3, 'lats', '광배', '등', '근육', NULL)")
    EX0 = "INSERT INTO exercise (id, name_ko, is_builtin, default_target_id, owner_id) VALUES "
    ok(EX0 + "(1, '벤치프레스', 1, 1, NULL), (2, '풀업', 1, 3, NULL), (3, '내 종목', 0, 1, 1)")
    assert db.execute("SELECT bodyweight_factor, load_multiplier FROM exercise WHERE id = 1").fetchone() == (0, 1), "DEFAULT"
    ok("UPDATE exercise SET bodyweight_factor = 1 WHERE id = 2")
    ok("INSERT INTO exercise_tag VALUES (1, '바벨'), (1, '플랫')")
    ok("INSERT INTO exercise_alias VALUES (1, '벤치')")
    ok("INSERT INTO exercise_secondary_target VALUES (1, 3), (3, 3)")
    ok("INSERT INTO machine (id, brand, model, name_ko, source, target_id) VALUES (1, 'Hammer Strength', 'MTS Row', '해머 MTS 로우', '시드', 3), "
       "(2, 'Life Fitness', 'Cable', '케이블', '시드', NULL)")
    ok("INSERT INTO user_machine VALUES (1, 1, '2026-11-27 10:00:00')")
    ok("INSERT INTO gym (id, name, latitude, longitude, place_id) VALUES (1, '헬스장', 37.5, 127.0, 'p1')")
    ok("INSERT INTO gym_machine VALUES (1, 1, 1, '2026-11-27')")
    ok("INSERT INTO user_gym VALUES (1, 1, '정기', NULL)")
    ok("INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (1, 2, '2026-11-27 10:00:00')")
    assert db.execute("SELECT status, requester_share_level FROM friendship").fetchone() == ("요청", "일반"), "DEFAULT"
    ok("INSERT INTO favorite VALUES (1, 1, 0), (1, 3, 1)")
    ok("INSERT INTO body_record VALUES (1, '2026-11-01', 70, NULL, NULL)")
    ok("INSERT INTO workout_session (id, date, user_id) VALUES (1, '2026-11-27', 1), (2, '2026-11-28', 1)")
    W0 = "INSERT INTO workout_set (id, set_index, weight_kg, reps, technique, client_id, session_id, exercise_id, target_id, machine_id) VALUES "
    ok(W0 + "(1, 1, 62.5, 8, NULL, 'c-1', 1, 1, 1, 1)")          # 머신을 쓴 세트
    ok(W0 + "(2, 2, 0, 10, '드롭', 'c-2', 1, 2, 3, NULL)")        # 맨몸 — 머신 없음
    ok(W0 + "(3, 3, 40, 10, NULL, 'c-3', 1, 3, 1, NULL)")         # 사용자가 만든 종목
    ok(W0 + "(4, 1, 20, 12, NULL, 'c-4', 2, 1, 1, NULL)")         # 다른 세션은 순번 1을 다시 쓸 수 있다
    volumes = dict(db.execute("SELECT set_id, volume_kg FROM set_volume"))
    assert volumes == {1: 500.0, 2: 700.0, 3: 400.0, 4: 240.0}, volumes   # 62.5×8 / (0 + 70×1)×10 / 40×10 / 20×12
    assert db.execute("SELECT machine_id FROM set_volume WHERE set_id = 1").fetchone() == (1,)
    assert db.execute("SELECT muscle_id, muscle_name_ko FROM target_path WHERE id = 2").fetchone() == (1, "가슴")
    assert db.execute("SELECT muscle_id FROM target_path WHERE id = 3").fetchone() == (3,)

    # --- 틀린 데이터 (<표 46>의 제약마다 하나씩)
    U = "INSERT INTO user (id, username, password_hash, display_name, created_at{x}) VALUES (9, {u}, 'h', 'n', '2026-11-27'{v})"
    rejected("아이디 UNIQUE", U.format(x="", u="'bae'", v=""))
    rejected("아이디 형식", U.format(x="", u="'a'", v=""))
    rejected("아이디 형식(한글)", U.format(x="", u="'김동욱'", v=""))
    rejected("표시이름 NOT NULL", "INSERT INTO user (id, username, password_hash, created_at) VALUES (9, 'zz', 'h', '2026-11-27')")
    rejected("키 > 0", U.format(x=", height_cm", u="'zz'", v=", 0"))
    rejected("관리자여부 0/1", U.format(x=", is_admin", u="'zz'", v=", 2"))
    rejected("부위 코드 UNIQUE", MG0 + "(9, 'chest', 'x', '가슴', '근육', NULL)")
    rejected("대분류 값", MG0 + "(9, 'x', 'x', '목', '근육', NULL)")
    rejected("단계 값", MG0 + "(9, 'x', 'x', '가슴', '대분류', NULL)")
    rejected("세부 단계인데 상위 부위 없음", MG0 + "(9, 'x', 'x', '가슴', '세부', NULL)")
    rejected("근육 단계인데 상위 부위 있음", MG0 + "(9, 'x', 'x', '가슴', '근육', 1)")
    rejected("상위 부위가 자기 자신", MG0 + "(9, 'x', 'x', '가슴', '세부', 9)")
    rejected("상위 부위 FK", MG0 + "(9, 'x', 'x', '가슴', '세부', 99)")
    rejected("종목 이름 UNIQUE", EX0 + "(9, '벤치프레스', 1, 1, NULL)")
    rejected("체중계수 범위", "INSERT INTO exercise (id, name_ko, bodyweight_factor, is_builtin, default_target_id) VALUES (9, 'x', 1.5, 1, 1)")
    rejected("중량배수 > 0", "INSERT INTO exercise (id, name_ko, load_multiplier, is_builtin, default_target_id) VALUES (9, 'x', 0, 1, 1)")
    rejected("기본 타겟 NOT NULL", "INSERT INTO exercise (id, name_ko, is_builtin) VALUES (9, 'x', 1)")
    rejected("기본 타겟 FK", EX0 + "(9, 'x', 1, 99, NULL)")
    rejected("내장 종목인데 소유 사용자 있음", EX0 + "(9, 'x', 1, 1, 1)")
    rejected("사용자 종목인데 소유 사용자 없음", EX0 + "(9, 'x', 0, 1, NULL)")
    rejected("소유 사용자 FK", EX0 + "(9, 'x', 0, 1, 99)")
    rejected("머신 (브랜드, 모델명) UNIQUE", "INSERT INTO machine (id, brand, model, name_ko, source) VALUES (9, 'Hammer Strength', 'MTS Row', 'x', '직접')")
    rejected("출처 값", "INSERT INTO machine (id, brand, model, name_ko, source) VALUES (9, 'b', 'm', 'x', '기타')")
    rejected("참고 타겟 FK", "INSERT INTO machine (id, brand, model, name_ko, source, target_id) VALUES (9, 'b', 'm', 'x', '직접', 99)")
    rejected("위도 범위", "INSERT INTO gym (id, name, latitude, place_id) VALUES (9, 'x', 91, 'p9')")
    rejected("외부장소ID UNIQUE", "INSERT INTO gym (id, name, place_id) VALUES (9, 'x', 'p1')")
    rejected("외부장소ID NOT NULL", "INSERT INTO gym (id, name) VALUES (9, 'x')")
    rejected("세션 사용자 NOT NULL", "INSERT INTO workout_session (id, date) VALUES (9, '2026-11-27')")
    S = "INSERT INTO workout_set (id, set_index, weight_kg, reps, client_id, session_id, exercise_id, target_id{x}) VALUES (9, {i}, {w}, {r}, {c}, 1, 1, 1{v})"
    rejected("중량 범위", S.format(x="", i=5, w=500.25, r=5, c="'c-9'", v=""))
    rejected("중량 0.25 단위", S.format(x="", i=5, w=60.1, r=5, c="'c-9'", v=""))
    rejected("횟수 범위", S.format(x="", i=5, w=60, r=0, c="'c-9'", v=""))
    rejected("운동방식 값", S.format(x=", technique", i=5, w=60, r=5, c="'c-9'", v=", '피라미드'"))
    rejected("클라이언트키 UNIQUE", S.format(x="", i=5, w=60, r=5, c="'c-1'", v=""))
    rejected("클라이언트키 NOT NULL", S.format(x="", i=5, w=60, r=5, c="NULL", v=""))
    rejected("(세션ID, 순번) UNIQUE", S.format(x="", i=1, w=60, r=5, c="'c-9'", v=""))
    rejected("웜업여부 0/1", S.format(x=", is_warmup", i=5, w=60, r=5, c="'c-9'", v=", 2"))
    rejected("세트 머신 FK", S.format(x=", machine_id", i=5, w=60, r=5, c="'c-9'", v=", 99"))
    rejected("신체 기록: 값이 하나도 없음", "INSERT INTO body_record VALUES (1, '2026-11-02', NULL, NULL, NULL)")
    rejected("신체 기록: 0 이하", "INSERT INTO body_record VALUES (1, '2026-11-02', 70, 0, NULL)")
    rejected("신체 기록 기본키", "INSERT INTO body_record VALUES (1, '2026-11-01', 71, NULL, NULL)")
    rejected("이용구분 값", "INSERT INTO user_gym VALUES (2, 1, '월간', NULL)")
    rejected("친구: 자기 자신", "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (1, 1, '2026-11-27')")
    rejected("친구: 반대 방향으로 한 번 더", "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (2, 1, '2026-11-27')")
    rejected("친구 상태 값", "INSERT INTO friendship (requester_id, addressee_id, status, created_at) VALUES (3, 1, '거절', '2026-11-27')")
    rejected("공개등급 값", "INSERT INTO friendship (requester_id, addressee_id, created_at, requester_share_level) VALUES (3, 1, '2026-11-27', '전체')")
    rejected("세트가 있는 종목 삭제", "DELETE FROM exercise WHERE id = 1")
    rejected("세트에 쓰인 머신 삭제", "DELETE FROM machine WHERE id = 1")
    rejected("타겟으로 쓰인 부위 삭제", "DELETE FROM muscle_group WHERE id = 3")
    rejected("세부 부위가 있는 상위 부위 삭제", "DELETE FROM muscle_group WHERE id = 1")
    ok("INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (3, 1, '2026-11-27')")   # 다른 쌍은 된다

    # --- 삭제 규칙 (<표 37>)
    ok("DELETE FROM machine WHERE id = 2")                       # 아무도 쓰지 않은 머신은 지울 수 있다
    ok("DELETE FROM workout_session WHERE id = 2")
    assert count("workout_set") == 3, "세션을 지우면 그 세션의 세트도"
    # 사용자 삭제 (content.S1_TEXT_DELETE): 세션을 먼저 지운 뒤 사용자를 지운다.
    # MySQL은 세트(3번)가 남은 채로 사용자를 지우면 종목 연쇄 삭제가 먼저 일어나 거부한다(mysql_check.sh 에서 확인).
    # SQLite는 그 경우에도 지워지므로 여기서는 정한 순서만 시험한다.
    ok("DELETE FROM workout_session WHERE user_id = 1")
    ok("DELETE FROM user WHERE id = 1")
    left = {t: count(t) for t in ("workout_session", "workout_set", "favorite", "user_machine", "user_gym", "body_record")}
    assert not any(left.values()), left
    assert db.execute("SELECT count(*) FROM exercise WHERE owner_id IS NOT NULL").fetchone() == (0,), "만든 종목도"
    assert db.execute("SELECT count(*) FROM exercise_secondary_target WHERE exercise_id = 3").fetchone() == (0,)
    assert db.execute("SELECT requester_id, addressee_id FROM friendship").fetchall() == [], "친구관계도"
    assert db.execute("SELECT registered_by FROM gym_machine").fetchone() == (None,), "등록자는 '없음'으로"
    print(f"check ok: 테이블 {len(C.TABLES)}개, 인덱스 {len(C.INDEXES)}개 + 함수 기반 유일 인덱스 "
          f"{len(create_expr_uniques())}개, 뷰 {len(C.VIEW_SQL)}개 — 제약조건 시험 통과")


if __name__ == "__main__":
    if sys.argv[1] == "sql":
        open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(mysql_script())
        print("wrote", sys.argv[2])
    else:
        check()
