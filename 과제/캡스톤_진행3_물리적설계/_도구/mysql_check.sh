#!/usr/bin/env bash
# schema_mysql.sql 을 실제 MySQL 8.0에 만들고, <표 46>·<표 37>의 제약이 뜻대로 동작하는지 시험한다 (ddl.py check 와 같은 시험).
# usage: bash mysql_check.sh <port>     (Git Bash; 빈 MySQL 인스턴스, root 비밀번호 없음)
#
# 이미 쓰는 MySQL 서버에는 돌리지 않는다. 임시 폴더에 일회용 인스턴스를 띄워서 쓴다:
#   mysqld --no-defaults --initialize-insecure --basedir=<MySQL 설치 폴더> --datadir=<임시>/data
#   mysqld --no-defaults --basedir=<…> --datadir=<임시>/data --port=3399 --bind-address=127.0.0.1 --mysqlx=OFF --console
# 끝나면 mysqladmin … shutdown 후 임시 폴더를 지운다.
set -u
port="$1"
here="$(cd "$(dirname "$0")" && pwd)"
mysql=("/c/Program Files/MySQL/MySQL Server 8.0/bin/mysql.exe" --no-defaults -h127.0.0.1 "-P$port" -uroot --default-character-set=utf8mb4 -N -B)
pass=0; fail=0

"${mysql[@]}" -e "DROP DATABASE IF EXISTS vt_check; CREATE DATABASE vt_check CHARACTER SET utf8mb4;"
"${mysql[@]}" vt_check < "$here/../schema_mysql.sql" || { echo "schema failed"; exit 1; }

run() { "${mysql[@]}" vt_check -e "$1" 2>&1; }
ok() {      # 들어가야 하는 문장
  if out=$(run "$1"); then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL (막힘): $1"; echo "  $out"; fi
}
rejected() { # 막혀야 하는 문장: $1 설명, $2 SQL
  if out=$(run "$2"); then fail=$((fail + 1)); echo "FAIL (들어감): $1"; else pass=$((pass + 1)); fi
}
equals() {   # $1 설명, $2 SELECT, $3 기대값
  got=$(run "$2" | tr -d '\r' | tr '\t\n' ' ' | sed 's/ *$//')   # Windows 판 mysql 은 줄 끝에 \r 을 붙인다
  if [ "$got" = "$3" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL $1: got [$got] expected [$3]"; fi
}

# --- 인덱스 (5장 (2)의 설명과 맞는지)
IDX="SELECT COUNT(DISTINCT index_name) FROM information_schema.statistics WHERE table_schema = 'vt_check'"
equals "정의서의 인덱스 4개"            "$IDX AND index_name LIKE '%\\_idx'" "4"
equals "함수 기반 유일 인덱스"          "$IDX AND index_name = 'friendship_pair_uq' AND non_unique = 0" "1"
equals "세트 테이블의 인덱스 6개"        "$IDX AND table_name = 'workout_set'" "6"
equals "나머지 테이블은 5개 이하"        "SELECT COUNT(*) FROM (SELECT table_name FROM information_schema.statistics WHERE table_schema = 'vt_check' AND table_name <> 'workout_set' GROUP BY table_name HAVING COUNT(DISTINCT index_name) > 5) x" "0"

# --- 맞는 데이터
ok "INSERT INTO user (id, username, password_hash, display_name, created_at) VALUES (1, 'kim.dw-01', 'h', '김', '2026-11-27 10:00:00'), (2, 'bae', 'h', '배', '2026-11-27 10:00:00'), (3, 'lee', 'h', '이', '2026-11-27 10:00:00')"
equals "사용자 DEFAULT" "SELECT share_with_friends, is_admin FROM user WHERE id = 1" "1 0"
MG="INSERT INTO muscle_group (id, code, name_ko, region, level, parent_id) VALUES"
ok "$MG (1, 'chest', '가슴', '가슴', '근육', NULL), (2, 'chest_upper', '상부', '가슴', '세부', 1), (3, 'lats', '광배', '등', '근육', NULL)"
EX="INSERT INTO exercise (id, name_ko, is_builtin, default_target_id, owner_id) VALUES"
ok "$EX (1, '벤치프레스', 1, 1, NULL), (2, '풀업', 1, 3, NULL), (3, '내 종목', 0, 1, 1)"
equals "종목 DEFAULT" "SELECT bodyweight_factor, load_multiplier FROM exercise WHERE id = 1" "0.00 1.00"
ok "UPDATE exercise SET bodyweight_factor = 1 WHERE id = 2"
ok "INSERT INTO exercise_tag VALUES (1, '바벨'), (1, '플랫')"
ok "INSERT INTO exercise_alias VALUES (1, '벤치')"
ok "INSERT INTO exercise_secondary_target VALUES (1, 3), (3, 3)"
ok "INSERT INTO machine (id, brand, model, name_ko, source, target_id) VALUES (1, 'Hammer Strength', 'MTS Row', '해머 MTS 로우', '시드', 3), (2, 'Life Fitness', 'Cable', '케이블', '시드', NULL)"
ok "INSERT INTO user_machine VALUES (1, 1, '2026-11-27 10:00:00')"
ok "INSERT INTO gym (id, name, latitude, longitude, place_id) VALUES (1, '헬스장', 37.5, 127.0, 'p1')"
ok "INSERT INTO gym_machine VALUES (1, 1, 1, '2026-11-27')"
ok "INSERT INTO user_gym VALUES (1, 1, '정기', NULL)"
ok "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (1, 2, '2026-11-27 10:00:00')"
equals "친구관계 DEFAULT" "SELECT status, requester_share_level FROM friendship" "요청 일반"
ok "INSERT INTO favorite VALUES (1, 1, 0), (1, 3, 1)"
ok "INSERT INTO body_record VALUES (1, '2026-11-01', 70, NULL, NULL)"
ok "INSERT INTO workout_session (id, date, user_id) VALUES (1, '2026-11-27', 1), (2, '2026-11-28', 1)"
W="INSERT INTO workout_set (id, set_index, weight_kg, reps, technique, client_id, session_id, exercise_id, target_id, machine_id) VALUES"
ok "$W (1, 1, 62.5, 8, NULL, 'c-1', 1, 1, 1, 1)"
ok "$W (2, 2, 0, 10, '드롭', 'c-2', 1, 2, 3, NULL)"
ok "$W (3, 3, 40, 10, NULL, 'c-3', 1, 3, 1, NULL)"
ok "$W (4, 1, 20, 12, NULL, 'c-4', 2, 1, 1, NULL)"
equals "세트볼륨_뷰" "SELECT set_id, ROUND(volume_kg, 2) FROM set_volume ORDER BY set_id" "1 500.00 2 700.00 3 400.00 4 240.00"
equals "세트볼륨_뷰의 머신" "SELECT machine_id FROM set_volume WHERE set_id = 1" "1"
equals "부위경로_뷰 (세부)" "SELECT muscle_id, muscle_name_ko FROM target_path WHERE id = 2" "1 가슴"
equals "부위경로_뷰 (근육)" "SELECT muscle_id FROM target_path WHERE id = 3" "3"

# --- 틀린 데이터
U="INSERT INTO user (id, username, password_hash, display_name, created_at"
rejected "아이디 UNIQUE"                "$U) VALUES (9, 'bae', 'h', 'n', '2026-11-27')"
rejected "아이디 형식(짧음)"            "$U) VALUES (9, 'a', 'h', 'n', '2026-11-27')"
rejected "아이디 형식(한글)"            "$U) VALUES (9, '김동욱', 'h', 'n', '2026-11-27')"
rejected "표시이름 NOT NULL"            "INSERT INTO user (id, username, password_hash, created_at) VALUES (9, 'zz', 'h', '2026-11-27')"
rejected "키 > 0"                       "$U, height_cm) VALUES (9, 'zz', 'h', 'n', '2026-11-27', 0)"
rejected "관리자여부 0/1"                "$U, is_admin) VALUES (9, 'zz', 'h', 'n', '2026-11-27', 2)"
rejected "부위 코드 UNIQUE"             "$MG (9, 'chest', 'x', '가슴', '근육', NULL)"
rejected "대분류 값"                    "$MG (9, 'x', 'x', '목', '근육', NULL)"
rejected "단계 값"                      "$MG (9, 'x', 'x', '가슴', '대분류', NULL)"
rejected "세부 단계인데 상위 부위 없음"  "$MG (9, 'x', 'x', '가슴', '세부', NULL)"
rejected "근육 단계인데 상위 부위 있음"  "$MG (9, 'x', 'x', '가슴', '근육', 1)"
rejected "상위 부위가 자기 자신"         "$MG (9, 'x', 'x', '가슴', '세부', 9)"
rejected "상위 부위 FK"                 "$MG (9, 'x', 'x', '가슴', '세부', 99)"
rejected "종목 이름 UNIQUE"             "$EX (9, '벤치프레스', 1, 1, NULL)"
rejected "체중계수 범위"                "INSERT INTO exercise (id, name_ko, bodyweight_factor, is_builtin, default_target_id) VALUES (9, 'x', 1.5, 1, 1)"
rejected "중량배수 > 0"                 "INSERT INTO exercise (id, name_ko, load_multiplier, is_builtin, default_target_id) VALUES (9, 'x', 0, 1, 1)"
rejected "기본 타겟 NOT NULL"           "INSERT INTO exercise (id, name_ko, is_builtin) VALUES (9, 'x', 1)"
rejected "기본 타겟 FK"                 "$EX (9, 'x', 1, 99, NULL)"
rejected "내장 종목인데 소유 사용자 있음" "$EX (9, 'x', 1, 1, 1)"
rejected "사용자 종목인데 소유 사용자 없음" "$EX (9, 'x', 0, 1, NULL)"
rejected "소유 사용자 FK"               "$EX (9, 'x', 0, 1, 99)"
rejected "머신 (브랜드, 모델명)"        "INSERT INTO machine (id, brand, model, name_ko, source) VALUES (9, 'Hammer Strength', 'MTS Row', 'x', '직접')"
rejected "출처 값"                      "INSERT INTO machine (id, brand, model, name_ko, source) VALUES (9, 'b', 'm', 'x', '기타')"
rejected "참고 타겟 FK"                 "INSERT INTO machine (id, brand, model, name_ko, source, target_id) VALUES (9, 'b', 'm', 'x', '직접', 99)"
rejected "위도 범위"                    "INSERT INTO gym (id, name, latitude, place_id) VALUES (9, 'x', 91, 'p9')"
rejected "외부장소ID UNIQUE"            "INSERT INTO gym (id, name, place_id) VALUES (9, 'x', 'p1')"
rejected "외부장소ID NOT NULL"          "INSERT INTO gym (id, name) VALUES (9, 'x')"
rejected "세션 사용자 NOT NULL"         "INSERT INTO workout_session (id, date) VALUES (9, '2026-11-27')"
S="INSERT INTO workout_set (id, set_index, weight_kg, reps, client_id, session_id, exercise_id, target_id"
rejected "중량 범위"                    "$S) VALUES (9, 5, 500.25, 5, 'c-9', 1, 1, 1)"
rejected "중량 0.25 단위"               "$S) VALUES (9, 5, 60.1, 5, 'c-9', 1, 1, 1)"
rejected "횟수 범위"                    "$S) VALUES (9, 5, 60, 0, 'c-9', 1, 1, 1)"
rejected "운동방식 값"                  "$S, technique) VALUES (9, 5, 60, 5, 'c-9', 1, 1, 1, '피라미드')"
rejected "클라이언트키 UNIQUE"          "$S) VALUES (9, 5, 60, 5, 'c-1', 1, 1, 1)"
rejected "클라이언트키 NOT NULL"        "$S) VALUES (9, 5, 60, 5, NULL, 1, 1, 1)"
rejected "(세션ID, 순번) UNIQUE"        "$S) VALUES (9, 1, 60, 5, 'c-9', 1, 1, 1)"
rejected "웜업여부 0/1"                 "$S, is_warmup) VALUES (9, 5, 60, 5, 'c-9', 1, 1, 1, 2)"
rejected "세트 머신 FK"                 "$S, machine_id) VALUES (9, 5, 60, 5, 'c-9', 1, 1, 1, 99)"
rejected "신체 기록: 값 없음"           "INSERT INTO body_record VALUES (1, '2026-11-02', NULL, NULL, NULL)"
rejected "신체 기록: 0 이하"            "INSERT INTO body_record VALUES (1, '2026-11-02', 70, 0, NULL)"
rejected "신체 기록 기본키"             "INSERT INTO body_record VALUES (1, '2026-11-01', 71, NULL, NULL)"
rejected "이용구분 값"                  "INSERT INTO user_gym VALUES (2, 1, '월간', NULL)"
rejected "친구: 자기 자신"              "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (1, 1, '2026-11-27')"
rejected "친구: 반대 방향으로 한 번 더" "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (2, 1, '2026-11-27')"
rejected "친구 상태 값"                 "INSERT INTO friendship (requester_id, addressee_id, status, created_at) VALUES (3, 1, '거절', '2026-11-27')"
rejected "공개등급 값"                  "INSERT INTO friendship (requester_id, addressee_id, created_at, requester_share_level) VALUES (3, 1, '2026-11-27', '전체')"
rejected "세트가 있는 종목 삭제"        "DELETE FROM exercise WHERE id = 1"
rejected "세트에 쓰인 머신 삭제"        "DELETE FROM machine WHERE id = 1"
rejected "타겟으로 쓰인 부위 삭제"      "DELETE FROM muscle_group WHERE id = 3"
rejected "세부 부위가 있는 상위 부위 삭제" "DELETE FROM muscle_group WHERE id = 1"
ok "INSERT INTO friendship (requester_id, addressee_id, created_at) VALUES (3, 1, '2026-11-27')"

# --- 삭제 규칙 (<표 37>)
ok "DELETE FROM machine WHERE id = 2"
ok "DELETE FROM workout_session WHERE id = 2"
equals "세션 → 세트 연쇄 삭제" "SELECT COUNT(*) FROM workout_set" "3"
# 사용자가 만든 종목으로 기록한 세트(3번)가 남은 채로 사용자를 지우면, 종목 연쇄 삭제가 세트보다 먼저 일어나 거부된다.
# 그래서 사용자 삭제는 세션을 먼저 지운 뒤 한다 (5장 (1), content.S1_TEXT_DELETE).
rejected "세션이 남은 채로 사용자 삭제" "DELETE FROM user WHERE id = 1"
ok "DELETE FROM workout_session WHERE user_id = 1"
ok "DELETE FROM user WHERE id = 1"
equals "사용자 → 세션·세트·관계 연쇄 삭제" "SELECT (SELECT COUNT(*) FROM workout_session) + (SELECT COUNT(*) FROM workout_set) + (SELECT COUNT(*) FROM favorite) + (SELECT COUNT(*) FROM user_machine) + (SELECT COUNT(*) FROM user_gym) + (SELECT COUNT(*) FROM friendship) + (SELECT COUNT(*) FROM body_record)" "0"
equals "사용자 → 만든 종목 연쇄 삭제" "SELECT (SELECT COUNT(*) FROM exercise WHERE owner_id IS NOT NULL) + (SELECT COUNT(*) FROM exercise_secondary_target WHERE exercise_id = 3)" "0"
equals "등록자 → 널로" "SELECT registered_by IS NULL FROM gym_machine" "1"

"${mysql[@]}" -e "DROP DATABASE vt_check;"
echo "MySQL check: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
