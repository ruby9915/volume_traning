"""5장(물리적 설계)의 내용 — 표·문단의 유일한 원본 (make_ch5.py 와 ddl.py 가 읽는다).

근거: 4장의 최종 릴레이션 스키마(<표 45>, 릴레이션 16개)·<표 46> 무결성 제약조건, 3장의 <표 34> 자료형·<표 37> 참조 무결성.
      4장은 11-22에 제출한 최종본(../../캡스톤_진행2_논리적설계)을 따른다.
양식: 강의자료 12주차(물리적 설계 (1)~(3))와 캡스톤 안내 DB_주제_캡스톤_11_23.pdf.
DBMS: MySQL 8.0 (수업 실습에서 쓴 DBMS). 바꾸려면 아래 칼럼 정의의 자료형만 고치면 된다.
"""

DBMS = "MySQL 8.0"
AS_OF = "2026.11.27"  # 인덱스 분포도를 계산한 현행 시스템 데이터의 기준일

# 표 번호 — 4장이 <표 46>에서 끝난다
N_TABLES = 16
FIRST_TABLE = 47
LAST_SCHEMA_TABLE = FIRST_TABLE + N_TABLES - 1   # 62
T_INDEX = LAST_SCHEMA_TABLE + 1                  # 63 인덱스 정의서
T_INDEX_REVIEW = T_INDEX + 1                     # 64 인덱스 적정성 평가
T_VIEW = T_INDEX_REVIEW + 1                      # 65 뷰 정의서


def col(attr, name, typ, size="", nn=False, key="", auto=False, unique=None, default=None, check=None, fk=None, ondelete=None):
    """칼럼 하나.

    nn      : NOT NULL (기본키는 따로 적지 않아도 널 불가)
    unique  : True 또는 표에 적을 문구(결합 유일성은 테이블의 uniques 에도 적는다)
    default : (표에 적을 값, SQL 값)
    check   : (표에 적을 조건, SQL 조건식)
    fk      : "테이블(칼럼)"
    ondelete: 참조되는 행이 삭제될 때 (<표 37>) — CASCADE / RESTRICT / SET NULL
    """
    return dict(attr=attr, name=name, type=typ, size=size, nn=nn, key=key, auto=auto, unique=unique,
                default=default, check=check, fk=fk, ondelete=ondelete)


def yes_no(attr, name, default=None):
    """예/아니오 → TINYINT(1). 1 = 예, 0 = 아니오."""
    return col(attr, name, "TINYINT", "1", nn=True,
               default=None if default is None else (str(default), str(default)),
               check=("0 or 1", f"{name} IN (0, 1)"))


def one_of(name, *values):
    return (" or ".join(f"'{v}'" for v in values), f"{name} IN (" + ", ".join(f"'{v}'" for v in values) + ")")


INTRO = (
    "논리적 설계의 최종 릴레이션 스키마(<표 45>)와 무결성 제약조건(<표 46>)을 기초로, 데이터를 저장할 구조인 내부 스키마와 "
    "인덱스, 뷰를 정의하였다. 구현 DBMS는 수업 실습에서 사용한 MySQL 8.0을 기준으로 한다. 릴레이션은 테이블로, 속성은 "
    "칼럼으로 옮기고 이름은 영문 소문자와 밑줄로 지었다. <표 34>의 자료형은 정수는 INT, 문자는 VARCHAR(길이가 고정된 클라이언트키는 CHAR), 소수는 DECIMAL, "
    "날짜는 DATE, 일시는 DATETIME, 긴 문자는 TEXT로 옮겼다. 예/아니오는 TINYINT(1)에 1(예)과 0(아니오)으로 저장하고, "
    "값 목록은 VARCHAR에 CHECK 제약을 걸어 정해진 값만 들어가게 하였다."
)
STRUCTURE = (
    "성능을 위한 물리적 구조 변경(테이블 추가·분할, 칼럼 중복)은 적용하지 않았다. 현행 시스템의 데이터가 운동 세션 34건, "
    "세트 579건(2026.11.27 기준)으로 아직 적고, 볼륨·추정 1RM 같은 유도 값은 과거 세트를 고치면 분석 결과도 바로 바뀌어야 "
    "하므로(<표 38>의 14번) 파생 칼럼으로 저장하지 않는다. 대신 (3)의 뷰에서 조회할 때 계산한다."
)

S1_TEXT = (
    f"최종 릴레이션 {N_TABLES}개의 내부 스키마는 <표 {FIRST_TABLE}> ~ <표 {LAST_SCHEMA_TABLE}>와 같다. 'NULL 허용' 열의 N은 널 값을 허용하지 않는다는 뜻이며, "
    "기본키는 따로 적지 않아도 널 값을 가질 수 없다. '키' 열의 PK는 기본키, FK는 외래키이다. '기타' 열에는 UNIQUE·DEFAULT·"
    "CHECK 제약과 외래키가 참조하는 테이블(칼럼)을 적었고, 여러 칼럼에 걸친 CHECK 제약은 그 테이블의 마지막 칼럼에 적었다. "
    "부분 참여 관계를 단순화한 외래키(상위부위ID, 소유사용자ID, 머신ID, 참고타겟부위ID)는 널 값을 허용하며 널이 '관계 없음'을 뜻한다. "
    "외래키가 참조하는 행을 삭제할 때의 처리는 <표 37>을 따른다."
)
S1_TEXT_KEYS = (
    "대리키(○○ID)는 AUTO_INCREMENT로 값을 자동으로 부여한다. 다만 근육 부위는 설치할 때 정해진 ID로 적재하는 기준 데이터"
    "(<표 38>의 29번)이고, MySQL은 AUTO_INCREMENT 칼럼을 CHECK 제약에 쓸 수 없어 부위ID와 상위부위ID를 비교하는 제약"
    "(<표 46>의 12번)을 걸려면 부위ID에 AUTO_INCREMENT를 두지 않아야 한다. 친구관계는 두 사용자 사이에 방향과 관계없이 1건만 "
    "둔다는 규칙(4장 (6))을 (작은 ID, 큰 ID)에 거는 함수 기반 유일 인덱스로 DBMS가 보장하게 하였다."
)
S1_TEXT_DELETE = (
    "사용자를 삭제할 때(<표 37>의 1·8·10·12번, 설계 가정)는 그 사용자의 운동 세션을 먼저 삭제한 뒤 사용자를 삭제한다. "
    "MySQL 8.0에서 시험한 결과, 사용자가 만든 종목으로 기록한 세트가 남아 있는 채로 사용자를 삭제하면 종목의 연쇄 삭제가 "
    "세트의 연쇄 삭제보다 먼저 일어나 세트가 있는 종목의 삭제 거부(<표 37>의 3번)에 걸렸기 때문이다."
)

MG = "muscle_group(id)"

# 4장 <표 45>의 순서. (릴레이션 이름, 테이블 이름, 칼럼들, 테이블 수준 제약)
#   uniques     : 결합 UNIQUE (칼럼 이름 튜플)
#   checks      : 여러 칼럼에 걸친 CHECK (표에 적을 조건, SQL 조건식)
#   expr_unique : 함수 기반 UNIQUE 인덱스 (인덱스 이름, 표에 적을 문구, (식, ...), 표의 어느 칼럼 행에 적을지)
#                 식은 MySQL 문법(LEAST/GREATEST)
TABLES = [
    dict(rel="사용자", table="user", cols=[
        col("사용자ID", "id", "INT", key="PK", auto=True),
        col("아이디", "username", "VARCHAR", "32", nn=True, unique=True,
            check=("영문·숫자·'._-' 2~32자", "username REGEXP '^[A-Za-z0-9._-]{2,32}$'")),
        col("비밀번호해시", "password_hash", "VARCHAR", "255", nn=True),
        col("표시이름", "display_name", "VARCHAR", "50", nn=True),
        col("키", "height_cm", "DECIMAL", "4,1", check=("> 0", "height_cm > 0")),
        col("소개", "bio", "VARCHAR", "120"),
        yes_no("기록공개여부", "share_with_friends", default=1),
        yes_no("관리자여부", "is_admin", default=0),
        col("가입일", "created_at", "DATETIME", nn=True),
    ]),
    dict(rel="근육_부위", table="muscle_group",
         checks=[("단계가 '근육'이면 널, '세부'이면 값이 있음",
                  "(level = '근육' AND parent_id IS NULL) OR (level = '세부' AND parent_id IS NOT NULL)")],
         cols=[
        col("부위ID", "id", "INT", key="PK"),   # 기준 데이터 — AUTO_INCREMENT 없음(S1_TEXT_KEYS)
        col("코드", "code", "VARCHAR", "30", nn=True, unique=True),
        col("이름", "name_ko", "VARCHAR", "30", nn=True),
        col("대분류", "region", "VARCHAR", "4", nn=True, check=one_of("region", "가슴", "등", "어깨", "팔", "하체", "코어")),
        col("단계", "level", "VARCHAR", "4", nn=True, check=one_of("level", "근육", "세부")),
        col("상위부위ID", "parent_id", "INT", key="FK", fk=MG, ondelete="RESTRICT",
            check=("부위ID와 다른 값", "parent_id <> id")),
    ]),
    dict(rel="종목", table="exercise",
         checks=[("내장여부가 1이면 널, 0이면 값이 있음",
                  "(is_builtin = 1 AND owner_id IS NULL) OR (is_builtin = 0 AND owner_id IS NOT NULL)")],
         cols=[
        col("종목ID", "id", "INT", key="PK", auto=True),
        col("이름", "name_ko", "VARCHAR", "60", nn=True, unique=True),
        col("영문명", "name_en", "VARCHAR", "60"),
        col("계열", "base_movement", "VARCHAR", "30"),
        col("체중계수", "bodyweight_factor", "DECIMAL", "3,2", nn=True, default=("0", "0"),
            check=(">= 0 and <= 1", "bodyweight_factor >= 0 AND bodyweight_factor <= 1")),
        col("중량배수", "load_multiplier", "DECIMAL", "3,2", nn=True, default=("1", "1"), check=("> 0", "load_multiplier > 0")),
        yes_no("내장여부", "is_builtin"),
        col("기본타겟부위ID", "default_target_id", "INT", nn=True, key="FK", fk=MG, ondelete="RESTRICT"),
        # <표 37>의 8번: 사용자를 삭제하면 그 사용자가 만든 종목도 삭제
        col("소유사용자ID", "owner_id", "INT", key="FK", fk="user(id)", ondelete="CASCADE"),
    ]),
    dict(rel="종목_변형태그", table="exercise_tag", pk=("exercise_id", "tag"), cols=[
        col("종목ID", "exercise_id", "INT", key="PK, FK", fk="exercise(id)", ondelete="CASCADE"),
        col("변형태그", "tag", "VARCHAR", "30", key="PK"),
    ]),
    dict(rel="종목_별칭", table="exercise_alias", pk=("exercise_id", "alias"), cols=[
        col("종목ID", "exercise_id", "INT", key="PK, FK", fk="exercise(id)", ondelete="CASCADE"),
        col("별칭", "alias", "VARCHAR", "60", key="PK"),
    ]),
    dict(rel="머신", table="machine", uniques=[("brand", "model")], cols=[
        col("머신ID", "id", "INT", key="PK", auto=True),
        col("브랜드", "brand", "VARCHAR", "40", nn=True, unique="UNIQUE(brand, model)"),
        col("모델명", "model", "VARCHAR", "80", nn=True, unique="UNIQUE(brand, model)"),
        col("한글명", "name_ko", "VARCHAR", "80", nn=True),
        col("출처", "source", "VARCHAR", "4", nn=True, check=one_of("source", "시드", "사진", "직접")),
        col("참고타겟부위ID", "target_id", "INT", key="FK", fk=MG, ondelete="RESTRICT"),
    ]),
    dict(rel="헬스장", table="gym", cols=[
        col("헬스장ID", "id", "INT", key="PK", auto=True),
        col("이름", "name", "VARCHAR", "80", nn=True),
        col("주소", "address", "VARCHAR", "200"),
        col("위도", "latitude", "DECIMAL", "9,6", check=(">= -90 and <= 90", "latitude >= -90 AND latitude <= 90")),
        col("경도", "longitude", "DECIMAL", "9,6", check=(">= -180 and <= 180", "longitude >= -180 AND longitude <= 180")),
        col("외부장소ID", "place_id", "VARCHAR", "40", nn=True, unique=True),
    ]),
    dict(rel="운동_세션", table="workout_session", cols=[
        col("세션ID", "id", "INT", key="PK", auto=True),
        col("날짜", "date", "DATE", nn=True),
        col("메모", "note", "TEXT"),
        col("사용자ID", "user_id", "INT", nn=True, key="FK", fk="user(id)", ondelete="CASCADE"),
    ]),
    dict(rel="세트", table="workout_set", uniques=[("session_id", "set_index")], cols=[
        col("세트ID", "id", "INT", key="PK", auto=True),
        col("순번", "set_index", "INT", nn=True, unique="UNIQUE(session_id, set_index)"),
        col("중량", "weight_kg", "DECIMAL", "6,2", nn=True,
            check=(">= 0 and <= 500, 0.25 단위", "weight_kg >= 0 AND weight_kg <= 500 AND MOD(weight_kg * 4, 1) = 0")),
        col("횟수", "reps", "INT", nn=True, check=(">= 1 and <= 100", "reps >= 1 AND reps <= 100")),
        yes_no("웜업여부", "is_warmup", default=0),
        col("운동방식", "technique", "VARCHAR", "10", check=one_of("technique", "드롭", "슈퍼세트", "컴파운드", "자이언트", "레스트포즈")),
        col("클라이언트키", "client_id", "CHAR", "36", nn=True, unique=True),
        col("세션ID", "session_id", "INT", nn=True, key="FK", fk="workout_session(id)", ondelete="CASCADE",
            unique="UNIQUE(session_id, set_index)"),
        col("종목ID", "exercise_id", "INT", nn=True, key="FK", fk="exercise(id)", ondelete="RESTRICT"),
        col("타겟부위ID", "target_id", "INT", nn=True, key="FK", fk=MG, ondelete="RESTRICT"),
        col("머신ID", "machine_id", "INT", key="FK", fk="machine(id)", ondelete="RESTRICT"),
    ]),
    dict(rel="신체_기록", table="body_record", pk=("user_id", "date"),
         checks=[("체중·골격근량·체지방량 중 하나 이상 값이 있음",
                  "weight_kg IS NOT NULL OR muscle_kg IS NOT NULL OR fat_kg IS NOT NULL")],
         cols=[
        col("사용자ID", "user_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE"),
        col("날짜", "date", "DATE", key="PK"),
        col("체중", "weight_kg", "DECIMAL", "5,2", check=("> 0", "weight_kg > 0")),
        col("골격근량", "muscle_kg", "DECIMAL", "5,2", check=("> 0", "muscle_kg > 0")),
        col("체지방량", "fat_kg", "DECIMAL", "5,2", check=("> 0", "fat_kg > 0")),
    ]),
    dict(rel="보조근육", table="exercise_secondary_target", pk=("exercise_id", "target_id"), cols=[
        col("종목ID", "exercise_id", "INT", key="PK, FK", fk="exercise(id)", ondelete="CASCADE"),
        col("부위ID", "target_id", "INT", key="PK, FK", fk=MG, ondelete="CASCADE"),
    ]),
    dict(rel="즐겨찾기", table="favorite", pk=("user_id", "exercise_id"), cols=[
        col("사용자ID", "user_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE"),
        col("종목ID", "exercise_id", "INT", key="PK, FK", fk="exercise(id)", ondelete="CASCADE"),
        col("정렬순서", "sort_order", "INT", nn=True),
    ]),
    dict(rel="내머신", table="user_machine", pk=("user_id", "machine_id"), cols=[
        col("사용자ID", "user_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE"),
        col("머신ID", "machine_id", "INT", key="PK, FK", fk="machine(id)", ondelete="CASCADE"),
        col("담은일시", "created_at", "DATETIME", nn=True),
    ]),
    dict(rel="헬스장머신", table="gym_machine", pk=("gym_id", "machine_id"), cols=[
        col("헬스장ID", "gym_id", "INT", key="PK, FK", fk="gym(id)", ondelete="CASCADE"),
        col("머신ID", "machine_id", "INT", key="PK, FK", fk="machine(id)", ondelete="CASCADE"),
        col("등록자ID", "registered_by", "INT", key="FK", fk="user(id)", ondelete="SET NULL"),
        col("등록일", "registered_on", "DATE", nn=True),
    ]),
    dict(rel="이용헬스장", table="user_gym", pk=("user_id", "gym_id"), cols=[
        col("사용자ID", "user_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE"),
        col("헬스장ID", "gym_id", "INT", key="PK, FK", fk="gym(id)", ondelete="CASCADE"),
        col("이용구분", "usage_type", "VARCHAR", "4", nn=True, check=one_of("usage_type", "정기", "1일")),
        col("마지막방문일", "last_visit_on", "DATE"),
    ]),
    dict(rel="친구관계", table="friendship", pk=("requester_id", "addressee_id"),
         expr_unique=[("friendship_pair_uq", "UNIQUE(LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id))",
                       ("LEAST(requester_id, addressee_id)", "GREATEST(requester_id, addressee_id)"), "addressee_id")],
         cols=[
        col("요청자ID", "requester_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE"),
        col("상대ID", "addressee_id", "INT", key="PK, FK", fk="user(id)", ondelete="CASCADE",
            check=("요청자ID와 다른 값", "requester_id <> addressee_id")),
        col("상태", "status", "VARCHAR", "4", nn=True, default=("'요청'", "'요청'"), check=one_of("status", "요청", "수락")),
        col("요청일", "created_at", "DATETIME", nn=True),
        col("응답일", "responded_at", "DATETIME"),
        col("요청자공개등급", "requester_share_level", "VARCHAR", "4", nn=True, default=("'일반'", "'일반'"),
            check=one_of("requester_share_level", "일반", "상세")),
        col("상대공개등급", "addressee_share_level", "VARCHAR", "4", nn=True, default=("'일반'", "'일반'"),
            check=one_of("addressee_share_level", "일반", "상세")),
    ]),
]
assert len(TABLES) == N_TABLES, len(TABLES)

# ---------------------------------------------------------------- (2) 인덱스
S2_TEXT_A = (
    "기본키와 UNIQUE 제약이 걸린 칼럼에는 인덱스가 자동으로 만들어진다. MySQL은 외래키 칼럼에도 참조 무결성 검사용 인덱스를 "
    "자동으로 만들지만, 검색에 쓰는 인덱스는 이름과 정렬 순서를 정해 정의서에 적었다(이미 있으면 MySQL이 외래키용으로 함께 쓴다). "
    "그 밖의 칼럼 가운데 유형별 트랜잭션 명세서"
    f"(<표 26> ~ <표 31>)의 검색 조건이나 조인 조건으로 자주 쓰이고 분포도가 좋은 칼럼을 골라 <표 {T_INDEX}>와 같이 인덱스를 정의하였다. "
    "운동 세션은 사용자와 날짜를 함께 조건으로 검색하므로 결합 인덱스로 만들고, 최근 날짜부터 보여 주므로 날짜는 역정렬로 두었다. "
    "세트는 같은 종목·머신 조합의 기록을 검색하므로(<표 27>의 10번, <표 30>의 7번) 종목ID와 머신ID의 결합 인덱스로 만들고, "
    "종목ID만 조건으로 쓰는 검색도 이 인덱스의 앞 칼럼으로 처리한다. 세트를 세션ID로 찾는 검색은 (세션ID, 순번)의 UNIQUE "
    "제약으로 자동으로 만들어지는 인덱스를 쓰므로 따로 정의하지 않았다."
)
# (릴레이션명, 테이블명, 인덱스명, [(속성명, 칼럼명, 데이터 타입, 정렬)])
INDEXES = [
    ("운동_세션", "workout_session", "session_user_date_idx", [("사용자ID", "user_id", "INT", "ASC"), ("날짜", "date", "DATE", "DESC")]),
    ("세트", "workout_set", "set_ex_machine_idx", [("종목ID", "exercise_id", "INT", "ASC"), ("머신ID", "machine_id", "INT", "ASC")]),
    ("종목", "exercise", "exercise_family_idx", [("계열", "base_movement", "VARCHAR(30)", "ASC")]),
    ("종목", "exercise", "exercise_target_idx", [("기본타겟부위ID", "default_target_id", "INT", "ASC")]),
]
S2_TEXT_B = (
    f"<표 {T_INDEX}>의 인덱스가 적정한지 분포도와 용도로 평가한 결과는 <표 {T_INDEX_REVIEW}>와 같다. 분포도는 현행 시스템의 데이터"
    "(2026.11.27 기준 운동 세션 34건, 세트 579건, 종목 393종)로 계산하였으며, 10% 미만이면 양호한 것으로 보았다."
)
# (인덱스명, 분포도, 용도, 적정 여부)
INDEX_REVIEW = [
    ("session_user_date_idx",
     "1 / 34 * 100 = 1.00 / 34 * 100 ≒ 2.94% (세션 수가 34건이고, 사용자와 날짜의 조합이 34가지임)",
     "회원의 날짜 범위별 세션 목록 검색(<표 27>의 8번)과 세트 저장 때 그 날짜의 세션 검색(<표 33>의 T1)에서 사용자ID와 날짜가 WHERE절과 ORDER BY절에 함께 사용됨",
     "O"),
    ("set_ex_machine_idx",
     "1 / 44 * 100 = 13.16 / 579 * 100 ≒ 2.27% (세트 수가 579건이고, 기록된 종목·머신 조합이 44가지임)",
     "같은 종목·머신 조합의 지난 기록 검색(<표 27>의 10번)과 PR 판정(<표 30>의 7번)에서 종목ID와 머신ID가, 종목별 추이 검색(<표 30>의 4번)에서 종목ID가 WHERE절에 자주 사용됨",
     "O"),
    ("exercise_family_idx",
     "1 / 73 * 100 = 5.38 / 393 * 100 ≒ 1.37% (종목 수가 393종이고, 서로 다른 계열이 73개임)",
     "계열로 종목 검색(<표 28>의 11번)과 계열별 볼륨 합계(<표 30>의 5번)에서 계열이 WHERE절과 GROUP BY절에 사용됨",
     "O"),
    ("exercise_target_idx",
     "1 / 43 * 100 = 9.14 / 393 * 100 ≒ 2.33% (종목 수가 393종이고, 기본 타겟으로 쓰인 부위가 43개임)",
     "대분류·근육별 종목 검색(<표 28>의 12번)에서 기본타겟부위ID가 근육_부위와의 조인 조건으로 사용됨",
     "O"),
]
S2_CLOSING = (
    "인덱스를 만든 칼럼 가운데 세트의 종목ID는 갱신하지 않고, 머신ID는 갱신할 수 있으나(<표 27>의 5번) 세트 한 건씩 고치는 것이어서 "
    "인덱스 갱신 부담이 작다. 자동으로 만들어지는 인덱스를 포함하면 세트 테이블의 인덱스는 6개(기본키, 클라이언트키, (세션ID, 순번), "
    "정의서의 결합 인덱스, 외래키인 타겟부위ID와 머신ID)로 5개를 넘는다. 넘는 인덱스는 외래키의 참조 무결성 검사에 필요해 "
    "MySQL에서 없앨 수 없고, 세트는 운동 중에 한 건씩 삽입되어 삽입 부담이 크지 않으므로 그대로 두었다. 나머지 테이블은 5개 이하이다. "
    "머신의 브랜드는 브랜드별 머신 수 검색(<표 29>의 12번)에 쓰이지만 값이 9가지뿐이어서 분포도가 11.1%로 좋지 않고, "
    "(브랜드, 모델명)의 UNIQUE 인덱스로도 검색할 수 있어 제외하였다. 세트의 타겟부위ID는 부위별 볼륨 분배(<표 30>의 3번)에 "
    "쓰이지만 기간 안의 세트를 대부분 읽는 집계여서 정의서에 넣지 않았다(외래키이므로 MySQL이 자동으로 만드는 인덱스는 있다)."
)

# ---------------------------------------------------------------- (3) 뷰
S3_TEXT = (
    f"자주 쓰는 복잡한 검색을 단순하게 하려고 <표 {T_VIEW}>와 같이 뷰를 정의하였다. 세트볼륨_뷰는 세트의 유도 속성인 볼륨"
    "(<표 20>)을 조회할 때 계산해서 보여 주는 뷰이며, 운동 분석 업무(<표 30>)의 검색이 이 뷰를 기초로 한다. 부위경로_뷰는 "
    "세부 부위가 속한 근육을 함께 보여 주어 부위별 볼륨을 대분류·근육·세부 단위로 묶을 수 있게 한다."
)
# (뷰 이름, 용도, 기본 테이블, [(칼럼, 데이터 타입)])
VIEWS = [
    ("세트볼륨_뷰 (set_volume)",
     "세트마다 볼륨 = (중량 + 체중 × 체중계수) × 중량배수 × 횟수를 계산해서 보여 준다. 체중은 그 날짜까지의 가장 최근 신체 기록을 쓴다",
     "workout_set, workout_session, exercise, body_record",
     [("set_id", "INT"), ("session_id", "INT"), ("user_id", "INT"), ("date", "DATE"), ("exercise_id", "INT"),
      ("machine_id", "INT"), ("target_id", "INT"), ("is_warmup", "TINYINT(1)"), ("weight_kg", "DECIMAL(6,2)"),
      ("reps", "INT"), ("volume_kg", "DECIMAL(10,2)")]),
    ("부위경로_뷰 (target_path)",
     "부위마다 대분류와 그 부위가 속한 근육을 함께 보여 준다. 근육 단계 부위는 자기 자신이 근육이다",
     "muscle_group",
     [("id", "INT"), ("code", "VARCHAR(30)"), ("name_ko", "VARCHAR(30)"), ("region", "VARCHAR(4)"), ("level", "VARCHAR(4)"),
      ("muscle_id", "INT"), ("muscle_name_ko", "VARCHAR(30)")]),
]
VIEW_SQL = {
    "set_volume": """
CREATE VIEW set_volume AS
SELECT ws.id AS set_id, s.id AS session_id, s.user_id AS user_id, s.date AS date,
       ws.exercise_id AS exercise_id, ws.machine_id AS machine_id, ws.target_id AS target_id,
       ws.is_warmup AS is_warmup, ws.weight_kg AS weight_kg, ws.reps AS reps,
       (ws.weight_kg + e.bodyweight_factor * COALESCE(
            (SELECT br.weight_kg FROM body_record br
              WHERE br.user_id = s.user_id AND br.date <= s.date AND br.weight_kg IS NOT NULL
              ORDER BY br.date DESC LIMIT 1), 0)
       ) * e.load_multiplier * ws.reps AS volume_kg
  FROM workout_set ws
  JOIN workout_session s ON s.id = ws.session_id
  JOIN exercise e ON e.id = ws.exercise_id""",
    "target_path": """
CREATE VIEW target_path AS
SELECT t.id AS id, t.code AS code, t.name_ko AS name_ko, t.region AS region, t.level AS level,
       COALESCE(p.id, t.id) AS muscle_id, COALESCE(p.name_ko, t.name_ko) AS muscle_name_ko
  FROM muscle_group t
  LEFT JOIN muscle_group p ON p.id = t.parent_id""",
}
