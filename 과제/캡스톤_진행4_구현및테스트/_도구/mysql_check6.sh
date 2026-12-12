#!/usr/bin/env bash
# schema_and_test_mysql.sql(6장의 SQL문 전체)을 실제 MySQL 8.0에서 위에서부터 실행하고, 테스트용 SQL문이 뜻대로 동작하는지 확인한다.
# usage: bash mysql_check6.sh <port>     (Git Bash; 빈 MySQL 인스턴스, root 비밀번호 없음)
#
# 이미 쓰는 MySQL 서버에는 돌리지 않는다. 일회용 인스턴스를 띄우는 방법은 진행3의 mysql_check.sh 머리말과 같다.
set -u
port="$1"
here="$(cd "$(dirname "$0")" && pwd)"
sql="$here/../schema_and_test_mysql.sql"
base=("/c/Program Files/MySQL/MySQL Server 8.0/bin/mysql.exe" --no-defaults -h127.0.0.1 "-P$port" -uroot --default-character-set=utf8mb4)
mysql=("${base[@]}" -N -B)
pass=0; fail=0
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

run() { "${mysql[@]}" vt_ch6 -e "$1" 2>&1; }
equals() {   # $1 설명, $2 SELECT, $3 기대값
  got=$(run "$2" | tr -d '\r' | tr '\t\n' ' ' | sed 's/ *$//')   # Windows 판 mysql 은 줄 끝에 \r 을 붙인다
  if [ "$got" = "$3" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL $1: got [$got] expected [$3]"; fi
}
count() {    # $1 설명, $2 로그에서 찾을 고정 문자열, $3 기대 횟수
  got=$(grep -c -F -- "$2" "$work/log.txt")
  if [ "$got" = "$3" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL $1: [$2] ${got}번 (기대 $3)"; fi
}

# 스크립트를 세 토막으로 나눈다: ~초기 데이터·인덱스·뷰 / 테스트용 SQL문 / 삭제
tr -d '\r' < "$sql" > "$work/all.sql"
n3=$(grep -n -F -- "-- (3) DB 테스트용 SQL문" "$work/all.sql" | cut -d: -f1)
n4=$(grep -n -F -- "-- (4) 테이블 및 시퀀스 삭제" "$work/all.sql" | cut -d: -f1)
[ -n "$n3" ] && [ -n "$n4" ] || { echo "스크립트에서 (3)·(4) 절을 찾지 못함"; exit 1; }
sed -n "1,$((n3 - 1))p" "$work/all.sql" > "$work/1.sql"
sed -n "${n3},$((n4 - 1))p" "$work/all.sql" > "$work/2.sql"
sed -n "${n4},\$p" "$work/all.sql" > "$work/3.sql"

"${mysql[@]}" -e "DROP DATABASE IF EXISTS vt_ch6; CREATE DATABASE vt_ch6 CHARACTER SET utf8mb4;"

# --- (1)·(2) 생성과 초기 데이터
"${mysql[@]}" vt_ch6 < "$work/1.sql" > /dev/null || { echo "(1)·(2) 실행 실패"; exit 1; }
equals "테이블 16개"   "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'vt_ch6' AND table_type = 'BASE TABLE'" "16"
equals "뷰 2개"        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'vt_ch6' AND table_type = 'VIEW'" "2"
equals "정의서의 인덱스 4개와 함수 기반 유일 인덱스" "SELECT COUNT(DISTINCT index_name) FROM information_schema.statistics WHERE table_schema = 'vt_ch6' AND (index_name LIKE '%\\_idx' OR index_name = 'friendship_pair_uq')" "5"
equals "모든 테이블에 초기 데이터" "SELECT (SELECT COUNT(*) FROM user) > 0 AND (SELECT COUNT(*) FROM muscle_group) > 0 AND (SELECT COUNT(*) FROM exercise) > 0 AND (SELECT COUNT(*) FROM exercise_tag) > 0 AND (SELECT COUNT(*) FROM exercise_alias) > 0 AND (SELECT COUNT(*) FROM machine) > 0 AND (SELECT COUNT(*) FROM gym) > 0 AND (SELECT COUNT(*) FROM workout_session) > 0 AND (SELECT COUNT(*) FROM workout_set) > 0 AND (SELECT COUNT(*) FROM body_record) > 0 AND (SELECT COUNT(*) FROM exercise_secondary_target) > 0 AND (SELECT COUNT(*) FROM favorite) > 0 AND (SELECT COUNT(*) FROM user_machine) > 0 AND (SELECT COUNT(*) FROM gym_machine) > 0 AND (SELECT COUNT(*) FROM user_gym) > 0 AND (SELECT COUNT(*) FROM friendship) > 0" "1"
sessions=$(run "SELECT COUNT(*) FROM workout_session" | tr -d '\r')
sets=$(run "SELECT COUNT(*) FROM workout_set" | tr -d '\r')
before=$(run "SELECT reps, weight_kg FROM workout_set WHERE id = 1" | tr -d '\r' | tr '\t' ' ')

# --- (3) 테스트용 SQL문: 문장마다 결과를 남기고, 삽입 직후 상태는 삭제 문장 앞에서 끊어 확인한다
nd=$(grep -n -F -- "-- 2) 삭제 테스트용 SQL문" "$work/2.sql" | cut -d: -f1)
[ -n "$nd" ] || { echo "삭제 테스트 절을 찾지 못함"; exit 1; }
sed -n "1,$((nd - 1))p" "$work/2.sql" > "$work/2a.sql"
sed -n "${nd},\$p" "$work/2.sql" > "$work/2b.sql"
"${base[@]}" -vvv --table vt_ch6 < "$work/2a.sql" > "$work/log.txt" 2>&1 || { echo "삽입 테스트 실행 실패"; cat "$work/log.txt"; exit 1; }
equals "삽입: 세션 2건 추가"                 "SELECT COUNT(*) FROM workout_session" "$((sessions + 2))"
equals "삽입: 새 세션ID는 이어지는 번호"       "SELECT GROUP_CONCAT(id ORDER BY id) FROM workout_session WHERE id > $sessions" "$((sessions + 1)),$((sessions + 2))"
equals "삽입: LAST_INSERT_ID()로 넣은 세트가 새 세션에 달림" "SELECT COUNT(*) FROM workout_set WHERE session_id = $((sessions + 1))" "1"
equals "삽입: 사용자 변수로 넣은 값"           "SELECT date, note, user_id FROM workout_session WHERE id = $((sessions + 2))" "2026-12-08 하체 운동 2"
"${base[@]}" -vvv --table vt_ch6 < "$work/2b.sql" > "$work/log.txt" 2>&1 || { echo "삭제·갱신·검색 테스트 실행 실패"; cat "$work/log.txt"; exit 1; }
equals "삭제: 세션 2건 삭제"                 "SELECT COUNT(*) FROM workout_session" "$sessions"
equals "삭제: 세션의 세트도 함께 삭제(CASCADE)" "SELECT COUNT(*) FROM workout_set" "$sets"
count  "삭제 2문장·갱신 2문장 모두 1행에 적용" "Query OK, 1 row affected" "4"
count  "갱신: 두 문장 모두 실제로 값을 바꿈"   "Rows matched: 1  Changed: 1" "2"
after=$(run "SELECT reps, weight_kg FROM workout_set WHERE id = 1" | tr -d '\r' | tr '\t' ' ')
if [ "$before" != "$after" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL 갱신: 세트 1이 그대로임 [$after]"; fi
equals "갱신: 사용자 변수의 중량"             "SELECT weight_kg FROM workout_set WHERE id = 1" "62.50"
count  "검색 ①: 결과가 나옴"                 "| 운동일" "1"
count  "검색 ②: 결과가 나옴"                 "| 부위" "1"
count  "검색: 빈 결과 없음"                  "Empty set" "0"
count  "오류 없음"                          "ERROR" "0"

# --- (4) 삭제
"${mysql[@]}" vt_ch6 < "$work/3.sql" > /dev/null || { echo "(4) 실행 실패"; exit 1; }
equals "삭제 뒤 남은 테이블·뷰 없음" "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'vt_ch6'" "0"

# --- 통째로 한 번에 실행해도 오류가 없는지 (보고서에 실린 순서 그대로)
"${mysql[@]}" -e "DROP DATABASE vt_ch6; CREATE DATABASE vt_ch6 CHARACTER SET utf8mb4;"
if "${mysql[@]}" vt_ch6 < "$work/all.sql" > /dev/null 2> "$work/err.txt"; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL 전체 실행:"; cat "$work/err.txt"; fi
"${mysql[@]}" -e "DROP DATABASE vt_ch6;"

echo "passed: $pass, failed: $fail"
[ "$fail" = 0 ]
