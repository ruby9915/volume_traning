"""6장(구현 및 테스트) 내용 만들기: 5장의 schema_mysql.sql + 현행 시스템 DB(읽기 전용 스냅샷)의 두 사용자 기록 일부.

usage: gen6.py <app.db> <schema_mysql.sql> <out.json> <out.sql>
"""
import json
import re
import sqlite3
import sys
import uuid

db, schema_path, out_json, out_sql = sys.argv[1:5]
c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
c.row_factory = sqlite3.Row


def q(sql, *a):
    return [dict(r) for r in c.execute(sql, a)]


def ids(xs):
    return ",".join(str(int(x)) for x in xs) or "NULL"


class Raw(str):
    pass


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, Raw):
        return str(v)
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return ("%.2f" % v).rstrip("0").rstrip(".")
    s = str(v)
    assert "\\" not in s, s
    return "'" + s.replace("'", "''") + "'"


def insert(table, cols, rows, per=10):
    out = []
    for i in range(0, len(rows), per):
        chunk = rows[i:i + per]
        lines = [f"INSERT INTO `{table}` ({', '.join(cols)}) VALUES"]
        for j, r in enumerate(chunk):
            assert len(r) == len(cols), (table, r)
            lines.append("  (" + ", ".join(lit(v) for v in r) + ")" + ("," if j < len(chunk) - 1 else ";"))
        out.append(lines)
    return out


def dt(s):
    return None if not s else str(s).replace("T", " ")[:19]


USERS = [1, 3]                  # admin, 강동훈
umap = {1: 1, 3: 2}
REGION = {"chest": "가슴", "back": "등", "shoulders": "어깨", "arms": "팔", "legs": "하체", "core": "코어"}
TECH = {"drop": "드롭", "superset": "슈퍼세트", "compound": "컴파운드", "giant": "자이언트", "rest_pause": "레스트포즈"}
STATUS = {"pending": "요청", "accepted": "수락"}

# ---------------------------------------------------------------- 사용자
users = q(f"select * from user where id in ({ids(USERS)}) order by id")
assert len(users) == 2
user_rows = []
for u in users:
    assert re.fullmatch(r"[A-Za-z0-9._-]{2,32}", u["username"])
    user_rows.append((umap[u["id"]], u["username"], "$2b$12$EXAMPLE.HASH.NOT.A.REAL.PASSWORD.%d" % umap[u["id"]],
                      u["display_name"], None, u["bio"] or None, int(u["share_with_friends"]), int(u["is_admin"]),
                      dt(u["created_at"])))

# ---------------------------------------------------------------- 세션·세트
sessions = q("select * from workout_session where user_id = 1 and id in (select session_id from workout_set) "
             "order by date desc, id desc limit 3")[::-1]
sessions += q("select * from workout_session where user_id = 3 and id in (select session_id from workout_set) "
              "order by date, id limit 2")
smap = {s["id"]: i for i, s in enumerate(sessions, 1)}
last_date = {}
for s in sessions:
    last_date[umap[s["user_id"]]] = s["date"]

picked = []
for s in sessions:
    rows = q("select * from workout_set where session_id = ? order by set_index, id", s["id"])
    seen, mine = {}, []
    for r in rows:
        k = r["exercise_id"]
        if k not in seen:
            if len(seen) >= 3:
                continue
            seen[k] = 0
        if seen[k] < 2:
            seen[k] += 1
            mine.append(r)
    for i, r in enumerate(mine, 1):
        r["new_index"] = i
    picked += mine

ex_ids = []
for r in picked:
    if r["exercise_id"] not in ex_ids:
        ex_ids.append(r["exercise_id"])
favs = []
for u in USERS:
    favs += q("select * from favorite where user_id = ? order by sort_order, exercise_id limit 3", u)
for f in favs:
    if f["exercise_id"] not in ex_ids:
        ex_ids.append(f["exercise_id"])
exs = q(f"select * from exercise where id in ({ids(ex_ids)}) order by id")
emap = {e["id"]: i for i, e in enumerate(exs, 1)}
ex_by_id = {e["id"]: e for e in exs}

# ---------------------------------------------------------------- 머신
um = []
for u in USERS:
    um += q("select * from user_machine where user_id = ? order by created_at, machine_id limit 3", u)
m_ids = []
for r in picked:
    if r["machine_id"] and r["machine_id"] not in m_ids:
        m_ids.append(r["machine_id"])
for r in um:
    if r["machine_id"] not in m_ids:
        m_ids.append(r["machine_id"])
if not m_ids:
    m_ids = [r["id"] for r in q("select id from machine order by id limit 3")]
machines = q(f"select * from machine where id in ({ids(m_ids)}) order by id")
mmap = {m["id"]: i for i, m in enumerate(machines, 1)}

# ---------------------------------------------------------------- 보조 근육·부위
secondary = []
for e in exs:
    for r in q("select target_id from exercise_secondary_target where exercise_id = ? order by target_id limit 2", e["id"]):
        secondary.append((emap[e["id"]], r["target_id"]))

need = set()
for r in picked:
    if not r["target_id"]:
        r["target_id"] = ex_by_id[r["exercise_id"]]["default_target_id"]
    need.add(r["target_id"])
for e in exs:
    assert e["default_target_id"], e["name_ko"]
    need.add(e["default_target_id"])
need |= {t for _, t in secondary}
need |= {m["target_id"] for m in machines if m["target_id"]}
mg = q(f"select * from muscle_group where id in ({ids(need)})")
need |= {g["parent_id"] for g in mg if g["level"] == 3 and g["parent_id"]}
mg = q(f"select * from muscle_group where id in ({ids(need)}) order by level, id")
mg_rows = []
for g in mg:
    assert g["level"] in (2, 3) and len(g["code"]) <= 30 and len(g["name_ko"]) <= 30, g
    mg_rows.append((g["id"], g["code"], g["name_ko"], REGION[g["region"]], "근육" if g["level"] == 2 else "세부",
                    g["parent_id"] if g["level"] == 3 else None))

# ---------------------------------------------------------------- 종목
ex_rows, tag_rows, alias_rows = [], [], []
for e in exs:
    builtin = 1 if e["is_builtin"] or e["user_id"] not in umap else 0
    assert len(e["name_ko"]) <= 60
    ex_rows.append((emap[e["id"]], e["name_ko"], e["name_en"] or None, e["base_movement"] or None,
                    min(float(e["bodyweight_factor"] or 0), 1.0), float(e["load_multiplier"] or 1), builtin,
                    e["default_target_id"], None if builtin else umap[e["user_id"]]))
    for col, rows, limit in (("tags", tag_rows, 30), ("aliases", alias_rows, 60)):
        seen = []
        for v in (e[col] or "").split(","):
            v = v.strip()
            if v and v not in seen and len(v) <= limit:
                seen.append(v)
        rows += [(emap[e["id"]], v) for v in seen[:3]]

machine_rows = []
for m in machines:
    assert len(m["brand"]) <= 40 and len(m["model"]) <= 80 and len(m["name_ko"]) <= 80, m
    machine_rows.append((mmap[m["id"]], m["brand"], m["model"], m["name_ko"], "시드", m["target_id"]))

session_rows = [(smap[s["id"]], s["date"], s["note"] or None, umap[s["user_id"]]) for s in sessions]
set_rows = []
for n, r in enumerate(picked, 1):
    w = round(float(r["weight_kg"]) * 4) / 4
    assert 0 <= w <= 500 and 1 <= r["reps"] <= 100, r
    cid = r["client_id"] if r["client_id"] and len(r["client_id"]) == 36 else str(uuid.uuid5(uuid.NAMESPACE_URL, "set-%d" % r["id"]))
    set_rows.append((n, r["new_index"], w, int(r["reps"]), int(r["is_warmup"] or 0), TECH.get(r["technique"]), cid,
                     smap[r["session_id"]], emap[r["exercise_id"]], r["target_id"], mmap.get(r["machine_id"])))

body_rows, seen = [], set()
for u in USERS:
    for r in q("select * from body_weight_log where user_id = ? order by date desc limit 3", u)[::-1]:
        if (u, r["date"]) not in seen and r["weight_kg"] and r["weight_kg"] > 0:
            seen.add((u, r["date"]))
            body_rows.append((umap[u], r["date"], float(r["weight_kg"]), None, None))

fav_rows = [(umap[f["user_id"]], emap[f["exercise_id"]], f["sort_order"] if f["sort_order"] is not None else i)
            for i, f in enumerate(favs)]
um_rows = [(umap[r["user_id"]], mmap[r["machine_id"]], dt(r["created_at"])) for r in um]

gym_rows = [
    (1, "스트롱 피트니스 천안점", "충청남도 천안시 동남구 (예시 주소)", Raw("36.815100"), Raw("127.113900"), "sample-place-0001"),
    (2, "웨이트 팩토리 병천점", "충청남도 천안시 동남구 병천면 (예시 주소)", Raw("36.762300"), Raw("127.298700"), "sample-place-0002"),
]
first_day = sessions[0]["date"]
gm_rows = [(1, i, 1, first_day) for i in range(1, min(len(machines), 3) + 1)] + [(2, 1, 2, last_date.get(2, first_day))]
ug_rows = [(1, 1, "정기", last_date.get(1)), (2, 1, "1일", last_date.get(2)), (1, 2, "1일", None)]

fr = q(f"select * from friendship where requester_id in ({ids(USERS)}) and addressee_id in ({ids(USERS)})")
fr_rows = [(umap[f["requester_id"]], umap[f["addressee_id"]], STATUS[f["status"]], dt(f["created_at"]), dt(f["responded_at"]),
            "일반", "일반") for f in fr]

DATA = {
    "user": insert("user", "id username password_hash display_name height_cm bio share_with_friends is_admin created_at".split(), user_rows),
    "muscle_group": insert("muscle_group", "id code name_ko region level parent_id".split(), mg_rows, per=12),
    "exercise": insert("exercise", "id name_ko name_en base_movement bodyweight_factor load_multiplier is_builtin default_target_id owner_id".split(), ex_rows, per=8),
    "exercise_tag": insert("exercise_tag", ["exercise_id", "tag"], tag_rows, per=20),
    "exercise_alias": insert("exercise_alias", ["exercise_id", "alias"], alias_rows, per=20),
    "machine": insert("machine", "id brand model name_ko source target_id".split(), machine_rows),
    "gym": insert("gym", "id name address latitude longitude place_id".split(), gym_rows),
    "workout_session": insert("workout_session", "id date note user_id".split(), session_rows),
    "workout_set": insert("workout_set", "id set_index weight_kg reps is_warmup technique client_id session_id exercise_id target_id machine_id".split(), set_rows, per=8),
    "body_record": insert("body_record", "user_id date weight_kg muscle_kg fat_kg".split(), body_rows),
    "exercise_secondary_target": insert("exercise_secondary_target", ["exercise_id", "target_id"], secondary, per=20),
    "favorite": insert("favorite", ["user_id", "exercise_id", "sort_order"], fav_rows),
    "user_machine": insert("user_machine", ["user_id", "machine_id", "created_at"], um_rows),
    "gym_machine": insert("gym_machine", ["gym_id", "machine_id", "registered_by", "registered_on"], gm_rows),
    "user_gym": insert("user_gym", ["user_id", "gym_id", "usage_type", "last_visit_on"], ug_rows),
    "friendship": insert("friendship", "requester_id addressee_id status created_at responded_at requester_share_level addressee_share_level".split(), fr_rows),
}

# ---------------------------------------------------------------- 5장의 DDL 읽기
schema = open(schema_path, encoding="utf-8").read().splitlines()
tables = []
i = 0
while i < len(schema):
    m = re.match(r"CREATE TABLE `(\w+)` \(", schema[i])
    if m:
        j = i
        while not schema[j].startswith(")"):
            j += 1
        tables.append((schema[i - 1][3:].strip(), m.group(1), schema[i:j + 1]))
        i = j + 1
    else:
        i += 1
assert len(tables) == 16 and [t[1] for t in tables] == list(DATA), [t[1] for t in tables]
index_lines = [l for l in schema if l.startswith("CREATE INDEX") or l.startswith("CREATE UNIQUE INDEX")]
assert len(index_lines) == 5
views = []
i = 0
while i < len(schema):
    if schema[i].startswith("CREATE VIEW"):
        j = i
        while not schema[j].rstrip().endswith(";"):
            j += 1
        views.append(schema[i:j + 1])
        i = j + 1
    else:
        i += 1
assert len(views) == 2

NS = len(sessions)
first_set = set_rows[0]
drop_order = [t[1] for t in tables][::-1]

# 삽입 시험은 새 세션에 세트 1건을 함께 넣는다: 부여된 번호를 실제로 쓰고, 삭제 시험에서 CASCADE로 지워질 행이 생긴다.
fs_reps, fs_weight, fs_ex, fs_target = first_set[3], first_set[2], first_set[8], first_set[9]
region_of = {g[0]: g[3] for g in mg_rows}
NEW_REPS = 10 if fs_reps != 10 else 12          # 갱신 시험이 실제로 값을 바꾸도록 지금 값과 다른 값을 쓴다
NEW_WEIGHT = 62.5
assert fs_reps != NEW_REPS and float(fs_weight) != NEW_WEIGHT, first_set
T_INS1 = ["INSERT INTO workout_session (date, note, user_id)", f"VALUES ('2026-12-07', '{region_of[fs_target]} 운동', 1);", "",
          "-- 방금 부여된 세션ID(LAST_INSERT_ID())로 그 세션의 세트를 삽입",
          "INSERT INTO workout_set (set_index, weight_kg, reps, client_id, session_id, exercise_id, target_id)",
          f"VALUES (1, 60, 10, UUID(), LAST_INSERT_ID(), {fs_ex}, {fs_target});"]
T_INS2 = ["SET @session_date = '2026-12-08', @note = '하체 운동', @user_id = 2;", "",
          "INSERT INTO workout_session (date, note, user_id)", "VALUES (@session_date, @note, @user_id);"]
T_DEL1 = ["DELETE FROM workout_session", f"WHERE  id = {NS + 1};"]
T_DEL2 = [f"SET @session_id = {NS + 2};", "", "DELETE FROM workout_session", "WHERE  id = @session_id;"]
T_UPD1 = ["UPDATE workout_set", f"SET    reps = {NEW_REPS}", "WHERE  id = 1;"]
T_UPD2 = [f"SET @weight_kg = {NEW_WEIGHT};", "", "UPDATE workout_set", "SET    weight_kg = @weight_kg", "WHERE  id = 1;"]
T_SEL1 = ["SELECT s.date 운동일, e.name_ko 종목명, ws.weight_kg 중량, ws.reps 횟수",
          "FROM   `user` u, workout_session s, workout_set ws, exercise e",
          "WHERE  u.username = 'admin'", "AND    ws.is_warmup = 0", "AND    ws.weight_kg >= 40",
          "AND    s.user_id = u.id", "AND    ws.session_id = s.id", "AND    ws.exercise_id = e.id",
          "ORDER BY s.date, ws.set_index;"]
T_SEL2 = ["SET @username = 'admin';", "",
          "SELECT tp.region 부위, tp.muscle_name_ko 근육, COUNT(*) 세트수, SUM(sv.volume_kg) 볼륨",
          "FROM   set_volume sv, target_path tp, `user` u",
          "WHERE  u.username = @username", "AND    sv.is_warmup = 0",
          "AND    sv.user_id = u.id", "AND    sv.target_id = tp.id",
          "GROUP BY tp.region, tp.muscle_name_ko", "ORDER BY 볼륨 DESC;"]
SEQ = ["-- 다음에 부여할 세션ID를 직접 지정 (Oracle 시퀀스의 START WITH에 해당)",
       f"ALTER TABLE workout_session AUTO_INCREMENT = {NS + 1};"]
DROPS = ["DROP VIEW set_volume;", "DROP VIEW target_path;"] + [f"DROP TABLE `{t}`;" for t in drop_order]

items = [
    ["chapter", "6. 구현 및 테스트"],
    ["body", "5장에서 정의한 내부 스키마와 인덱스, 뷰를 MySQL 8.0의 SQL문으로 구현하고, 초기 데이터를 넣은 뒤 삽입·삭제·갱신·검색 "
             "SQL문으로 시험할 수 있게 하였다. 초기 데이터는 현행 시스템(운동 볼륨 기록 웹 앱)에 실제로 쌓인 데이터 가운데 사용자 2명"
             f"({users[0]['username']}, {users[1]['username']})의 기록 일부를 내부 스키마에 맞게 옮긴 것이다. 현행 시스템에 아직 없는 "
             "헬스장 관련 테이블(헬스장, 헬스장머신, 이용헬스장)에는 예시 데이터를 넣었고, 비밀번호해시는 실제 값 대신 예시 문자열로 바꾸었다."],
    ["section", "(1) DB 생성 및 초기 데이터 삽입"],
    ["body", "테이블은 외래키가 참조하는 테이블이 먼저 만들어지도록 아래 순서대로 생성한다. 현행 시스템의 코드값은 5장의 정의에 맞추어 "
             "한글 값(부위: 가슴·등·어깨·팔·하체·코어, 단계: 근육·세부, 방식: 드롭 등, 친구 상태: 요청·수락)으로 바꾸었고, 쉼표로 이어 저장하던 "
             "변형태그와 별칭은 행으로 나누어 넣었다."],
]
for k, (rel, name, lines) in enumerate(tables, 1):
    items.append(["sub", f"{k}) {rel}({name}) 테이블 생성 및 초기 데이터 삽입"])
    items.append(["code", lines])
    for stmt in DATA[name]:
        items.append(["code", stmt])
items += [
    ["section", "(2) 인덱스 및 시퀀스 생성"],
    ["sub", "1) 인덱스 생성"],
    ["body", "5장의 인덱스 정의서(<표 63>)에 따라 인덱스를 생성한다. 기본키와 UNIQUE 제약, 외래키 칼럼의 인덱스는 MySQL이 테이블을 만들 때 "
             "자동으로 만들므로 따로 생성하지 않는다. 첫 번째 문장은 친구관계가 두 사용자 사이에 방향과 관계없이 1건만 있도록 하는 함수 기반 유일 인덱스이다."],
    ["code", index_lines],
    ["sub", "2) 시퀀스 생성"],
    ["body", "MySQL 8.0에는 Oracle의 시퀀스(SEQUENCE) 객체가 없다. 그래서 일련번호가 필요한 대리키(사용자ID, 종목ID, 머신ID, 헬스장ID, 세션ID, 세트ID)는 "
             "5장에서 정한 대로 칼럼에 AUTO_INCREMENT를 지정하여 시퀀스를 대신하였다. AUTO_INCREMENT는 테이블을 만들 때 함께 정의되므로 따로 생성하는 "
             "문장이 없고, 초기 데이터를 ID를 지정하여 넣은 뒤에는 다음 번호가 가장 큰 ID의 다음 값으로 자동으로 맞추어진다. 시작 번호를 직접 정할 "
             "때는 다음과 같이 한다. 부여된 번호는 LAST_INSERT_ID() 함수로 얻으며(Oracle 시퀀스의 CURRVAL에 해당), (3)의 삽입 테스트용 SQL문에서 사용한다."],
    ["code", SEQ],
    ["sub", "3) 뷰 생성"],
    ["body", "5장의 뷰 정의서(<표 65>)에 따라 세트의 볼륨을 계산하는 뷰(set_volume)와 타겟 부위의 근육·부위를 찾는 뷰(target_path)를 생성한다. "
             "(3)의 검색 테스트용 SQL문에서 이 뷰를 사용한다."],
    ["code", views[0]],
    ["code", views[1]],
    ["section", "(3) DB 테스트용 SQL문"],
    ["sub", "1) 삽입 테스트용 SQL문"],
    ["body", "새로운 운동 세션을 삽입하는 방법에는 두 가지가 있는데, 그중 하나는 다음과 같이 각 속성의 값을 직접 삽입하는 것이다. 이때 세션ID는 "
             "AUTO_INCREMENT로 자동으로 부여되므로 값을 적지 않는다. 두 번째 문장은 방금 부여된 세션ID를 LAST_INSERT_ID() 함수로 얻어 "
             "그 세션의 세트를 함께 삽입한다."],
    ["code", T_INS1],
    ["body", "또 다른 방법은 사용자가 입력한 값을 삽입하는 것이다. MySQL에는 Oracle의 &대체변수가 없으므로, 다음과 같이 사용자 변수(@변수)에 "
             "입력값을 넣은 뒤 그 변수를 사용해서 삽입한다."],
    ["code", T_INS2],
    ["sub", "2) 삭제 테스트용 SQL문"],
    ["body", "기존 운동 세션을 삭제하는 방법 역시 두 가지가 있는데, 그중 하나는 다음과 같이 삭제할 세션ID를 직접 지정해서 삭제하는 것이다. "
             "세션을 삭제하면 그 세션의 세트도 함께 삭제된다(ON DELETE CASCADE)."],
    ["code", T_DEL1],
    ["body", "또 다른 방법은 다음과 같이 사용자 변수를 사용해서 사용자가 입력한 세션ID를 갖는 데이터를 삭제하는 것이다."],
    ["code", T_DEL2],
    ["sub", "3) 갱신 테스트용 SQL문"],
    ["body", "기존 세트 정보를 갱신하는 방법도 두 가지로 구분할 수 있는데, 그중 하나는 다음과 같이 세트ID를 직접 지정해서 횟수를 변경하는 것이다."],
    ["code", T_UPD1],
    ["body", "또 다른 방법은 다음과 같이 사용자 변수를 사용해서 갱신할 속성의 값을 사용자가 입력한 값으로 변경하는 것이다."],
    ["code", T_UPD2],
    ["sub", "4) 검색 테스트용 SQL문"],
    ["body", "① 아이디가 admin인 사용자의 세트 가운데 웜업이 아니고 중량이 40kg 이상인 세트의 운동일과 종목명, 중량, 그리고 횟수를 검색한다."],
    ["code", T_SEL1],
    ["body", "② 사용자가 입력한 아이디를 갖는 사용자의 근육별 세트 수와 볼륨을 볼륨이 큰 순서로 검색한다."],
    ["code", T_SEL2],
    ["section", "(4) 테이블 및 시퀀스 삭제"],
    ["body", "MySQL에는 Oracle의 DROP PRIMARY KEY CASCADE가 없으므로, 외래키로 참조하는 테이블부터(생성의 역순으로) 삭제한다. 뷰를 먼저 삭제하고, "
             "AUTO_INCREMENT는 테이블과 함께 삭제되므로 따로 삭제할 시퀀스는 없다."],
    ["code", DROPS],
]
json.dump(items, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

sql = ["-- 헬스 운동 볼륨 기록·분석 시스템 — 6장 구현 및 테스트 (MySQL 8.0)", "-- 빈 스키마에서 위에서부터 차례로 실행한다.", ""]
for kind, val in items:
    if kind in ("chapter", "section", "sub"):
        sql += ["", "-- " + val]
    elif kind == "code":
        sql += val + [""]
open(out_sql, "w", encoding="utf-8", newline="\n").write("\n".join(sql) + "\n")
print("rows:", {k: sum(len(s) - 1 for s in v) for k, v in DATA.items()})
print("code boxes:", sum(1 for k, _ in items if k == "code"), "max lines:", max(len(v) for k, v in items if k == "code"),
      "max line len:", max(len(l) for k, v in items if k == "code" for l in v))
