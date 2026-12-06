from datetime import date as _date
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


def _check_quarter_step(v: float) -> float:
    if (v * 4) % 1 != 0:
        raise ValueError("weight_kg는 0.25 kg 배수여야 합니다")
    return v


def _check_iso_date(v: str) -> str:
    _date.fromisoformat(v)
    return v


Weight = Annotated[float, Field(ge=0, le=500), AfterValidator(_check_quarter_step)]
Reps = Annotated[int, Field(ge=1, le=100)]
# 'YYYY-MM-DD' — body 필드(DateStr)와 stats의 from/to 쿼리 파라미터가 같은 패턴을 쓴다
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
DateStr = Annotated[
    str,
    StringConstraints(pattern=DATE_PATTERN),
    AfterValidator(_check_iso_date),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
# §10.3 계열(base_movement) — 자유 텍스트, 빈 문자열 대신 null
AttrValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
# 쉼표 구분 별칭 목록이라 더 길게 허용
AliasesValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# §10.2 타겟 코드 — 유효성은 DB(muscle_group.code)로 검증 (Literal 아님: 분류가 데이터)
TargetCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
# §10.1 계정
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$"),
]
Password = Annotated[str, StringConstraints(min_length=4, max_length=128)]

MAX_TAGS = 20
MAX_TAG_LEN = 30
# §11.2 종목당 보조 근육 상한 — 관례상 2~3개, 여유 있게
MAX_SECONDARY = 5


def _clean_secondary(codes: list[str]) -> list[str]:
    out: list[str] = []
    for c in codes:
        c = c.strip()
        if c and c not in out:
            out.append(c)
    if len(out) > MAX_SECONDARY:
        raise ValueError(f"보조 근육은 {MAX_SECONDARY}개 이하여야 합니다")
    return out


# §19 세트·종목의 타겟은 대표 1개 + 추가 MAX_EXTRA_TARGETS개
MAX_EXTRA_TARGETS = 2


def _clean_extra_targets(codes: list[str]) -> list[str]:
    out: list[str] = []
    for c in codes:
        if c not in out:
            out.append(c)
    if len(out) > MAX_EXTRA_TARGETS:
        raise ValueError(f"추가 타겟은 {MAX_EXTRA_TARGETS}개 이하여야 합니다 (타겟은 모두 {MAX_EXTRA_TARGETS + 1}개까지)")
    return out


# 추가 타겟 코드 목록 (순서 유지·중복 제거). 대표 타겟과 같은 코드는 서버가 조용히 뺀다
ExtraTargets = Annotated[list[TargetCode], AfterValidator(_clean_extra_targets)]


def _clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = t.strip()
        if not t:
            continue
        if len(t) > MAX_TAG_LEN:
            raise ValueError(f"태그는 {MAX_TAG_LEN}자 이하여야 합니다")
        if t not in out:
            out.append(t)
    if len(out) > MAX_TAGS:
        raise ValueError(f"태그는 {MAX_TAGS}개 이하여야 합니다")
    return out


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Auth (§10.1) ----------

class RegisterRequest(StrictModel):
    username: Username
    password: Password
    display_name: Name | None = None


class LoginRequest(StrictModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class PasswordChangeRequest(StrictModel):
    current_password: str
    new_password: Password


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool
    created_at: str
    # §13 프로필
    bio: str | None = None
    avatar: str | None = None
    share_with_friends: bool = True


# ---------- 프로필·친구 (§13) ----------

Bio = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Avatar = Annotated[str, StringConstraints(strip_whitespace=True, max_length=8)]
Relation = Literal["self", "friend", "pending_in", "pending_out", "none"]


class ProfileUpdate(StrictModel):
    display_name: Name | None = None
    bio: Bio | None = None
    avatar: Avatar | None = None
    share_with_friends: bool | None = None


class FriendUserOut(BaseModel):
    id: int
    username: str
    display_name: str
    avatar: str | None = None
    bio: str | None = None
    created_at: str
    relation: Relation = "none"
    request_id: int | None = None


class FriendRequestOut(BaseModel):
    request_id: int
    user: FriendUserOut
    created_at: str


class FriendsOut(BaseModel):
    friends: list[FriendUserOut]
    incoming: list[FriendRequestOut]
    outgoing: list[FriendRequestOut]


class FriendRequestCreate(StrictModel):
    username: Username


class ProfileStatsOut(BaseModel):
    training_weeks: int
    session_count: int
    set_count: int
    volume_4w: float
    last_session_date: str | None = None


class ProfileOut(FriendUserOut):
    stats: ProfileStatsOut | None = None  # 본인·친구(공개 시)·관리자만
    share_with_friends: bool | None = None  # 본인만


# ---------- Targets / Machines (§10.2, §10.4) ----------

class TargetOut(BaseModel):
    code: str
    name_ko: str
    region: str
    level: int
    parent_code: str | None = None


class MachineCreate(StrictModel):
    brand: Name
    model: Name
    name_ko: Name | None = None
    target: TargetCode | None = None


class MachineOut(BaseModel):
    id: int
    brand: str
    model: str
    name_ko: str
    target: str | None = None


class BrandCountOut(BaseModel):
    brand: str
    count: int


class MachineExerciseUse(BaseModel):
    """내가 그 머신으로 기록한 종목 하나 (§15.4)."""

    exercise_id: int
    set_count: int
    last_date: str


class MachineExercisesOut(BaseModel):
    """GET /api/machines/{id}/exercises — 머신을 먼저 골랐을 때의 종목 후보 (§15.4)."""

    machine: MachineOut
    used: list[MachineExerciseUse]  # 내 사용 이력, 최근 순
    suggested: list[int]  # 추천 종목 id, 점수 순 (used에 있는 종목은 빠진다)


# ---------- Exercises (§10.3) ----------

class ExerciseCreate(StrictModel):
    name_ko: Name
    name_en: Name | None = None
    base_movement: AttrValue | None = None
    tags: list[str] = []
    default_target: TargetCode
    # §19 추가 기본 타겟 — 이 종목의 세트가 기본으로 함께 갖는 타겟 (대표 타겟 뒤, 최대 2개)
    extra_default_targets: ExtraTargets = []
    # §11.2 보조(협응) 근육 — 간접 볼륨 후보. 기본 타겟과 같은 코드는 422
    secondary_targets: list[TargetCode] = []
    bodyweight_factor: float = Field(default=0, ge=0, le=1)
    load_multiplier: float = Field(default=1, gt=0)
    # §18 보조 머신 종목 — 입력 중량을 체중에서 뺀다. 체중 계수가 0이면 422
    is_assisted: bool = False
    note: str | None = None
    aliases: AliasesValue | None = None

    @field_validator("tags")
    @classmethod
    def tags_clean(cls, v: list[str]) -> list[str]:
        return _clean_tags(v)

    @field_validator("secondary_targets")
    @classmethod
    def secondary_clean(cls, v: list[str]) -> list[str]:
        return _clean_secondary(v)


class ExerciseUpdate(StrictModel):
    name_ko: Name | None = None
    name_en: Name | None = None
    base_movement: AttrValue | None = None
    tags: list[str] | None = None
    default_target: TargetCode | None = None
    extra_default_targets: ExtraTargets | None = None  # §19 — 빈 배열 = 전부 해제, null은 무시
    secondary_targets: list[TargetCode] | None = None  # 빈 배열 = 전부 해제
    bodyweight_factor: float | None = Field(default=None, ge=0, le=1)
    load_multiplier: float | None = Field(default=None, gt=0)
    is_assisted: bool | None = None  # §18 — null은 무시
    note: str | None = None
    aliases: AliasesValue | None = None
    is_archived: bool | None = None

    @field_validator("tags")
    @classmethod
    def tags_clean(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_tags(v)

    @field_validator("secondary_targets")
    @classmethod
    def secondary_clean(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_secondary(v)


class ExerciseOut(BaseModel):
    id: int
    name_ko: str
    name_en: str | None = None
    base_movement: str | None = None
    tags: list[str]
    default_target: str
    default_target_ko: str
    extra_default_targets: list[str] = []  # §19 추가 기본 타겟 (대표 타겟 뒤, 고른 순서)
    extra_default_targets_ko: list[str] = []
    secondary_targets: list[str]  # §11.2 보조 근육 코드 (정렬: 타겟 sort_order)
    secondary_targets_ko: list[str]
    # §15.3 내가 이 종목에서 마지막으로 쓴 머신 — 기록 화면 머신 칩의 기본값. 종목의 속성이 아니라
    # 요청한 사용자의 세트에서 나온다 (내 머신에서 뺀 머신의 세트는 건너뛴다). 없으면 둘 다 null
    last_machine_id: int | None = None
    last_machine_name: str | None = None
    bodyweight_factor: float
    load_multiplier: float
    is_assisted: bool = False  # §18 보조 머신 종목 — 입력 중량 = 보조 중량 (볼륨은 체중에서 뺀 값)
    is_builtin: bool
    is_archived: bool
    is_own: bool  # 내 커스텀 종목 (수정·삭제 가능). 내장은 관리자만
    note: str | None = None
    aliases: str | None = None


class LastRecordSet(BaseModel):
    weight_kg: float
    reps: int
    is_warmup: bool
    is_one_arm: bool = False  # §17.1 — 기록 화면 한팔/양팔 칩의 기본값이 된다


class LastRecordOut(BaseModel):
    session_id: int
    session_date: str
    # §15.3 이 기록의 머신 (machine 파라미터를 줬으면 그 머신, 안 줬으면 그 세션 마지막 세트의 머신)
    machine_id: int | None = None
    machine_name: str | None = None
    sets: list[LastRecordSet]


class FavoritesOut(BaseModel):
    exercise_ids: list[int]


class FavoritesReplace(StrictModel):
    exercise_ids: list[int]


# ---------- Sets ----------

# §14 운동 방식 — 세트 단위 태그. 볼륨·PR 계산에는 영향 없음 (기록·표시·내보내기용)
TECHNIQUES = ("drop", "superset", "compound", "giant", "rest_pause")
Technique = Literal["drop", "superset", "compound", "giant", "rest_pause"]
# §17.2 종목 카드 키 — 클라이언트가 카드를 만들 때 정하는 임의 문자열(UUID)
BlockKey = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class SetCreate(StrictModel):
    client_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    date: DateStr
    exercise_id: int
    weight_kg: Weight = 0
    reps: Reps
    is_warmup: bool = False
    technique: Technique | None = None
    new_session: bool = False
    # §10.2 세트 타겟 — 미지정/null = 종목 기본 타겟 (유효 code만, 위반 422)
    target: TargetCode | None = None
    # §19 추가 타겟(대표 타겟 뒤, 최대 2개). 미지정/null(옛 화면)이면 대표 타겟이 종목 기본일 때만
    # 종목의 추가 기본 타겟을 따르고, 아니면 없음. 빈 배열 = 대표 타겟 하나만
    extra_targets: ExtraTargets | None = None
    # §15.1 세트를 수행한 머신 — 미지정/null = 머신 없음 (없는 id는 422)
    machine_id: int | None = None
    # §3.7-B 세션 직접 귀속 — 지정 시 lazy 생성 생략, 세션 date와 body date
    # 불일치·세션 부재는 422
    session_id: int | None = None
    # §17.1 한팔 세트 — 볼륨에 종목의 중량 배수를 곱하지 않는다. 배수가 1 이하인 종목이면 무시(false 저장)
    is_one_arm: bool = False
    # §17.2 이 세트가 들어갈 종목 카드. 미지정(옛 클라이언트·옛 대기 세트)이면 서버가 정한다:
    # 세션의 마지막 세트가 같은 종목이면 그 카드, 아니면 새 카드
    block_key: BlockKey | None = None

    @model_validator(mode="after")
    def session_target_consistent(self) -> "SetCreate":
        if self.session_id is not None and self.new_session:
            raise ValueError("session_id와 new_session=true는 함께 쓸 수 없습니다")
        return self


class SetUpdate(StrictModel):
    weight_kg: Weight | None = None
    reps: Reps | None = None
    is_warmup: bool | None = None
    # §10.2 — 명시적 null = 종목 기본 타겟으로 되돌리기 (추가 기본 타겟까지, §19)
    target: TargetCode | None = None
    # §19 추가 타겟 교체. target만 보내고 이 칸이 없으면(옛 화면) 추가 타겟은 비운다. null은 무시
    extra_targets: ExtraTargets | None = None
    # §14 — 명시적 null = 일반 세트로 되돌리기
    technique: Technique | None = None
    # §15.1 — 명시적 null = 머신 없음으로
    machine_id: int | None = None
    # §17.1 — 배수가 1 이하인 종목이면 무시(false 저장). 명시적 null은 무시
    is_one_arm: bool | None = None


class SetOut(BaseModel):
    id: int
    client_id: str | None = None
    session_id: int
    exercise_id: int
    set_index: int
    weight_kg: float
    reps: int
    is_warmup: bool
    note: str | None = None
    created_at: str
    volume_kg: float
    is_weight_pr: bool = False
    is_e1rm_pr: bool = False
    # §10.2 세트 타겟 (항상 존재) — 타겟이 여러 개면 대표 타겟
    target: str
    target_ko: str
    extra_targets: list[str] = []  # §19 추가 타겟 (고른 순서)
    extra_targets_ko: list[str] = []
    technique: str | None = None  # §14
    machine_id: int | None = None  # §15.1 (null = 머신 없음)
    machine_name: str | None = None
    is_one_arm: bool = False  # §17.1
    block_key: str | None = None  # §17.2 (null = v9 코드가 넣은 세트)


# ---------- Sessions ----------

class SessionSummary(BaseModel):
    id: int
    date: str
    note: str | None = None
    total_volume: float
    exercise_count: int
    set_count: int
    # §10.2 부위 라벨: 세트 타겟을 부위(region)로 합산해 1위(+2위가 25% 이상이면 함께).
    # main_region = 1위 코드, region_label = "하체·등" 형태. 유효 세트가 없으면 전부 null
    main_region: str | None = None
    main_region_ko: str | None = None
    region_label: str | None = None


class SessionSetOut(BaseModel):
    id: int
    client_id: str | None = None
    set_index: int
    weight_kg: float
    reps: int
    is_warmup: bool
    volume_kg: float
    note: str | None = None
    created_at: str
    target: str
    target_ko: str
    extra_targets: list[str] = []  # §19 추가 타겟 (고른 순서)
    extra_targets_ko: list[str] = []
    technique: str | None = None  # §14
    machine_id: int | None = None  # §15.1
    machine_name: str | None = None
    is_one_arm: bool = False  # §17.1


class SessionExerciseGroup(BaseModel):
    """세션 상세의 종목 카드 하나 (§17.2). 같은 종목이 한 세션에 여러 카드로 나올 수 있다."""

    block_key: str  # 카드 식별자 — 이 카드에 세트를 더할 때 POST /api/sets의 block_key로 보낸다
    exercise_id: int
    name_ko: str
    default_target: str
    load_multiplier: float  # 1보다 크면 한팔/양팔을 고를 수 있는 종목 (§17.1)
    is_assisted: bool = False  # §18 보조 머신 종목 — 세트의 weight_kg는 보조 중량
    extra_default_targets: list[str] = []  # §19 종목의 추가 기본 타겟
    sets: list[SessionSetOut]


class SessionDetail(SessionSummary):
    created_at: str
    exercises: list[SessionExerciseGroup]


class SessionUpdate(StrictModel):
    date: DateStr | None = None
    note: str | None = None

    @field_validator("date")
    @classmethod
    def date_not_null(cls, v: str | None) -> str:
        if v is None:  # NOT NULL 컬럼 — 명시적 null은 422 (§4.3)
            raise ValueError("date는 null일 수 없습니다")
        return v


# ---------- Bodyweight ----------

class BodyWeightUpsert(StrictModel):
    date: DateStr
    weight_kg: float = Field(gt=0, le=500)


class BodyWeightOut(BaseModel):
    id: int
    date: str
    weight_kg: float


# ---------- Stats ----------

class WeekVolumePoint(BaseModel):
    week_start: str
    volume_kg: float


class ThisWeekCard(BaseModel):
    week_start: str
    volume_kg: float
    prev_volume_kg: float
    change_pct: float | None = None
    in_progress: bool
    session_count: int
    set_count: int
    pr_count: int


class MuscleSetCount(BaseModel):
    """근육(level 2) 단위 세트 수 — 세부 타겟은 근육으로 합산."""

    code: str
    name_ko: str
    region: str
    set_count: int


class PrEvent(BaseModel):
    date: str
    exercise_id: int
    exercise_name_ko: str
    kind: Literal["weight", "e1rm"]
    value: float
    weight_kg: float
    reps: int
    # §15.2 PR은 (종목, 머신) 범위 — 이 갱신이 일어난 머신 (null = 머신 없이 한 기록끼리의 PR)
    machine_id: int | None = None
    machine_name: str | None = None


class FrequencyStats(BaseModel):
    days_this_week: int
    weekly_streak: int
    days_since_last: int | None = None


class TotalStats(BaseModel):
    tonnage_kg: float
    session_count: int
    set_count: int
    rep_count: int


class AnalyticsGate(BaseModel):
    """§11.1 고급 분석 데이터 준비도 — 훈련 주(웜업 아닌 세트가 있는 ISO 주) 수 기준."""

    ready: bool
    weeks_of_data: int
    required_weeks: int


class StatsSummaryOut(BaseModel):
    this_week: ThisWeekCard
    weekly_sparkline: list[WeekVolumePoint]
    muscle_sets_this_week: list[MuscleSetCount]
    recent_prs: list[PrEvent]
    frequency: FrequencyStats
    totals: TotalStats
    analytics: AnalyticsGate


class VolumePoint(BaseModel):
    period: str
    total_volume: float
    per_muscle: dict[str, float]  # 근육(level 2) 코드 → 볼륨 (세부는 근육으로 합산)
    per_region: dict[str, float]


class StatsVolumeOut(BaseModel):
    granularity: Literal["day", "week", "month"]
    points: list[VolumePoint]


class MusclePoint(BaseModel):
    """타겟 행 전부(level 2·3). level 2 값은 자기 + 세부 합산, level 3은 자기만."""

    code: str
    name_ko: str
    region: str
    level: int
    parent_code: str | None = None
    volume_kg: float
    set_count: int


class StatsMusclesOut(BaseModel):
    points: list[MusclePoint]


class ExercisePoint(BaseModel):
    date: str
    session_id: int
    volume_kg: float
    top_weight_kg: float
    e1rm: float | None = None


class PrRecord(BaseModel):
    value: float
    date: str
    weight_kg: float
    reps: int


class StatsExerciseOut(BaseModel):
    exercise_id: int
    name_ko: str
    points: list[ExercisePoint]
    weight_pr: PrRecord | None = None
    e1rm_pr: PrRecord | None = None


class ExercisePrRow(BaseModel):
    exercise_id: int
    name_ko: str
    weight_pr: PrRecord | None = None
    e1rm_pr: PrRecord | None = None


class StatsPrsOut(BaseModel):
    records: list[ExercisePrRow]
    feed: list[PrEvent]


class FamilyExercise(BaseModel):
    id: int
    name_ko: str


class FamilyPoint(BaseModel):
    date: str
    total_volume: float
    top_e1rm: float | None = None


class StatsFamilyOut(BaseModel):
    base_movement: str
    exercises: list[FamilyExercise]
    points: list[FamilyPoint]


class CalendarPoint(BaseModel):
    date: str
    volume_kg: float
    session_count: int


class StatsCalendarOut(BaseModel):
    points: list[CalendarPoint]


# ---------- Advanced analytics (§11) ----------

class MuscleWeekFrequency(BaseModel):
    """근육(level 2) 또는 부위의 주별 세션 수 + 마지막 자극 경과일."""

    code: str
    name_ko: str
    region: str
    per_week: list[int]  # weeks 순서(오래된 → 이번 주)와 같은 길이
    avg_per_week: float  # 이번 주(진행 중) 제외 평균
    days_since_last: int | None = None  # 한 번도 없으면 null
    neglected: bool  # 자극한 적 있고 NEGLECT_DAYS 이상 지남


class FrequencyOut(BaseModel):
    weeks: list[str]  # week_start (월요일) 오래된 → 이번 주
    neglect_days: int
    regions: list[MuscleWeekFrequency]
    muscles: list[MuscleWeekFrequency]


class TrendPoint(BaseModel):
    week_start: str
    volume_kg: float
    set_count: int
    ma4_kg: float | None = None  # 이번 주 포함 4주 이동평균 (첫 훈련 주부터 4주 미만이면 null)
    acwr: float | None = None  # 이번 주 / 직전 4주 평균 (직전 4주가 없거나 0이면 null)
    in_progress: bool


class TrendOut(BaseModel):
    first_week: str | None = None
    acwr_warn: float
    points: list[TrendPoint]


class RepMaxCell(BaseModel):
    reps: int
    best_weight_kg: float | None = None  # 정확히 그 횟수로 든 최고 중량
    best_date: str | None = None
    implied_weight_kg: float | None = None  # 그 횟수 이상으로 든 최고 중량 (단조 감소)


class RepPrEvent(BaseModel):
    date: str
    weight_kg: float
    reps: int
    prev_reps: int


class RepMaxOut(BaseModel):
    exercise_id: int
    name_ko: str
    cells: list[RepMaxCell]
    rep_prs: list[RepPrEvent]  # 최신순


class FatiguePoint(BaseModel):
    ordinal: int  # 세션 내 그 종목의 n번째 워킹 세트
    sessions: int  # 이 서수까지 간 세션 수
    avg_reps: float
    avg_weight_kg: float
    rel_reps: float | None = None  # 1세트 대비 횟수 비율 평균 (1세트는 1.0)


class BucketShare(BaseModel):
    bucket: str
    sets: int
    share: float  # 0~1


class FatigueOut(BaseModel):
    exercise_id: int
    name_ko: str
    sessions_used: int
    points: list[FatiguePoint]
    rep_ranges: list[BucketShare]


class IntensityOut(BaseModel):
    sets_total: int  # 강도 계산 대상 세트 (weight>0, 웜업 제외, 러닝 e1RM 존재)
    avg_intensity_pct: float | None = None
    zones: list[BucketShare]
    rep_ranges: list[BucketShare]  # 워킹 세트 전체(weight 0 포함)


class AttributionPoint(BaseModel):
    code: str
    name_ko: str
    region: str
    direct_sets: int
    indirect_sets: int  # 가중 전 세트 수
    fractional_sets: float  # direct + weight × indirect
    direct_volume_kg: float
    indirect_volume_kg: float  # 가중 전
    fractional_volume_kg: float


class AttributionOut(BaseModel):
    indirect_weight: float
    points: list[AttributionPoint]


# ---------- Admin (§10.5) ----------

class AdminUserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool
    created_at: str
    session_count: int
    set_count: int
    last_date: str | None = None
