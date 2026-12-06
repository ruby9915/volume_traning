// SETTING.MD §4.2·§10 전 엔드포인트 request/response 타입 — 프론트·백엔드 공용 계약 (v2)

// ---------- 부위·타겟 (§10.2) ----------

export type Region = "chest" | "back" | "shoulders" | "arms" | "legs" | "core";

export const REGION_NAMES_KO: Record<Region, string> = {
  chest: "가슴",
  back: "등",
  shoulders: "어깨",
  arms: "팔",
  legs: "하체",
  core: "코어",
};

/** 타겟 코드 — 분류는 데이터(GET /api/targets)라 문자열. 유효성은 서버가 422로 판정 */
export type TargetCode = string;

export interface Target {
  code: TargetCode;
  name_ko: string;
  region: Region;
  level: 2 | 3; // 2 = 근육, 3 = 세부 (parent_code = 근육)
  parent_code: TargetCode | null;
}

// ---------- Auth (§10.1) ----------

export interface RegisterRequest {
  username: string;
  password: string;
  display_name?: string;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number; // seconds
}

export interface User {
  id: number;
  username: string;
  display_name: string;
  is_admin: boolean;
  created_at: string;
  // §13 프로필
  bio: string | null;
  avatar: string | null;
  share_with_friends: boolean;
}

// ---------- 프로필·친구 (§13) ----------

export type Relation = "self" | "friend" | "pending_in" | "pending_out" | "none";

export interface FriendUser {
  id: number;
  username: string;
  display_name: string;
  avatar: string | null;
  bio: string | null;
  created_at: string;
  relation: Relation;
  request_id: number | null;
}

export interface FriendRequest {
  request_id: number;
  user: FriendUser;
  created_at: string;
}

export interface FriendsOut {
  friends: FriendUser[];
  incoming: FriendRequest[];
  outgoing: FriendRequest[];
}

export interface ProfileStats {
  training_weeks: number;
  session_count: number;
  set_count: number;
  volume_4w: number;
  last_session_date: string | null;
}

export interface Profile extends FriendUser {
  stats: ProfileStats | null; // 본인·친구(공개 시)·관리자만
  share_with_friends: boolean | null; // 본인만
}

export interface ProfileUpdateRequest {
  display_name?: string;
  bio?: string | null;
  avatar?: string | null;
  share_with_friends?: boolean;
}

export interface PasswordChangeRequest {
  current_password: string;
  new_password: string;
}

// ---------- Machines (§10.4) ----------

export interface Machine {
  id: number;
  brand: string;
  model: string;
  name_ko: string;
  target: TargetCode | null;
}

export interface MachineCreateRequest {
  brand: string;
  model: string;
  name_ko?: string;
  target?: TargetCode;
}

export interface MachineSearchParams {
  q?: string;
  brand?: string;
  region?: string;
  limit?: number;
}

export interface BrandCount {
  brand: string;
  count: number;
}

/** 세트·종목 카드에 붙는 머신의 최소 표현 (§15) — id + 표시 이름 */
export interface MachineRef {
  id: number;
  name_ko: string;
}

export interface MachineExerciseUse {
  exercise_id: number;
  set_count: number;
  last_date: string;
}

// GET /api/machines/{id}/exercises — 머신을 먼저 골랐을 때의 종목 후보 (§15.4)
export interface MachineExercises {
  machine: Machine;
  used: MachineExerciseUse[]; // 내가 이 머신으로 기록한 종목, 최근 순
  suggested: number[]; // 추천 종목 id, 점수 순 (used의 종목은 빠진다)
}

// ---------- Exercises (§10.3) ----------

export interface Exercise {
  id: number;
  name_ko: string;
  name_en: string | null;
  base_movement: string | null; // 계열 — 같은 동작의 변형을 합산하는 기준
  tags: string[]; // 장비·자세·그립·각도 등 자유 태그 (이름과 무관)
  default_target: TargetCode; // 기본 타겟 — 세트 저장 시 미지정이면 이 값
  default_target_ko: string;
  // §19 추가 기본 타겟 — 이 종목의 세트가 기본으로 함께 갖는 타겟 (대표 타겟 뒤, 최대 2개)
  extra_default_targets: TargetCode[];
  extra_default_targets_ko: string[];
  // §11.2 보조(협응) 근육 — 간접 볼륨 후보. 기본 타겟과 같은 근육은 없다
  secondary_targets: TargetCode[];
  secondary_targets_ko: string[];
  // §15.3 내가 이 종목에서 마지막으로 쓴 머신 — 기록 화면 머신 칩의 기본값.
  // 종목의 속성이 아니라 내 세트에서 나온다 (내 머신에서 뺀 머신은 건너뛴다)
  last_machine_id: number | null;
  last_machine_name: string | null;
  bodyweight_factor: number;
  load_multiplier: number;
  // §18 보조 머신 종목(어시스티드 딥스·풀업) — 세트의 weight_kg는 "머신이 덜어 주는 무게".
  // 볼륨 = (체중 계수 × 체중 − 보조 중량) × 횟수, 중량 PR·추정 1RM에서는 빠진다
  is_assisted: boolean;
  is_builtin: boolean;
  is_archived: boolean;
  is_own: boolean; // 내 커스텀 종목 (수정·삭제 가능). 내장은 관리자만
  note: string | null;
  aliases: string | null; // 검색 별칭, 쉼표 구분
}

export interface ExerciseCreateRequest {
  name_ko: string;
  name_en?: string | null;
  base_movement?: string | null;
  tags?: string[];
  default_target: TargetCode;
  extra_default_targets?: TargetCode[]; // §19 ≤2 — 빈 배열 = 해제. 대표와 같은 코드는 서버가 뺀다
  secondary_targets?: TargetCode[]; // ≤5, 기본 타겟과 같으면 422
  bodyweight_factor?: number;
  load_multiplier?: number;
  is_assisted?: boolean; // §18 — true면 체중 계수가 0보다 커야 한다 (아니면 422)
  note?: string | null;
  aliases?: string | null;
}

export type ExerciseUpdateRequest = Partial<ExerciseCreateRequest> & { is_archived?: boolean };

// DELETE /api/exercises/{id}: 세트 있으면 archive, 없으면 hard delete
export interface ExerciseDeleteResponse {
  deleted: boolean;
  archived: boolean;
}

// POST /api/exercises 409 detail — 동명 아카이브 존재 시 복원 안내 (§3.5)
export interface ArchivedConflictDetail {
  code: "archived_exists";
  exercise_id: number;
  name_ko: string;
}

export interface LastRecordSet {
  weight_kg: number;
  reps: number;
  is_warmup: boolean;
  is_one_arm: boolean; // §17.1 — 기록 화면 한팔/양팔 칩의 기본값
}

// GET /api/exercises/{id}/last-record?machine= — 기록 없으면 null.
// machine 생략 = 머신과 무관, "none" = 머신 없이 한 기록, 숫자 = 그 머신으로 한 기록 (§15.3)
export interface LastRecord {
  session_id: number;
  session_date: string;
  machine_id: number | null; // 이 기록의 머신
  machine_name: string | null;
  sets: LastRecordSet[];
}

// GET/PUT /api/favorites — 순서 있는 종목 id 목록 (§10.3 즐겨찾기)
export interface Favorites {
  exercise_ids: number[];
}

// ---------- Sets ----------

export interface SaveSetInput {
  date: string; // 'YYYY-MM-DD' — 클라이언트가 03:00 경계로 산출 (todayStr)
  exercise_id: number;
  weight_kg: number;
  reps: number;
  is_warmup?: boolean;
  new_session?: boolean;
  note?: string;
  // §10.2 세트 타겟 — 미지정/null = 종목 기본 타겟
  target?: TargetCode | null;
  // §19 추가 타겟(≤2). 미지정이면 대표 타겟이 종목 기본일 때 종목의 추가 기본 타겟을 따른다.
  // 빈 배열 = 대표 타겟 하나만
  extra_targets?: TargetCode[];
  technique?: Technique | null; // §14 운동 방식 — 미지정/null = 일반 세트
  machine?: MachineRef | null; // §15.1 세트를 수행한 머신 — 미지정/null = 머신 없음
  // §3.7B 세션 직접 귀속 — 지정 시 lazy 생성 생략, 그 세션에 직접 추가 (date 불일치 시 422)
  session_id?: number;
  // §17.1 한팔 세트 — 볼륨에 종목의 중량 배수를 곱하지 않는다 (배수 1 이하 종목이면 서버가 무시)
  is_one_arm?: boolean;
  // §17.2 이 세트가 들어갈 종목 카드 — 미지정이면 서버가 정한다(마지막 세트가 같은 종목이면 그 카드)
  block_key?: string;
}

// POST /api/sets 본문 — 머신은 id만 보낸다
export interface SetCreateRequest extends Omit<SaveSetInput, "machine"> {
  client_id: string; // UUID — 멱등 키 (§5.4)
  machine_id?: number | null;
}

// §14 운동 방식 — 세트 태그. 볼륨·PR 무관. null = 일반 세트
export type Technique = "drop" | "superset" | "compound" | "giant" | "rest_pause";
export const TECHNIQUES: Technique[] = ["drop", "superset", "compound", "giant", "rest_pause"];
export const TECHNIQUE_NAMES_KO: Record<Technique, string> = {
  drop: "드롭",
  superset: "슈퍼세트",
  compound: "컴파운드",
  giant: "자이언트",
  rest_pause: "레스트포즈",
};
export const TECHNIQUE_HINTS_KO: Record<Technique, string> = {
  drop: "같은 종목, 중량을 낮추며 쉬지 않고 이어서",
  superset: "다른 부위 두 종목을 쉬지 않고 번갈아",
  compound: "같은 부위 두 종목을 쉬지 않고 이어서",
  giant: "세 종목 이상을 쉬지 않고 연달아",
  rest_pause: "실패 후 10~20초 쉬고 같은 중량으로 추가 반복",
};

export interface OutboxItem {
  client_id: string;
  date: string;
  exercise_id: number;
  weight_kg: number;
  reps: number;
  is_warmup: boolean;
  technique?: Technique | null;
  new_session: boolean;
  note?: string;
  // v1 큐 항목(intent_muscle)은 무시된다 — 서버가 종목 기본 타겟을 채운다
  target?: TargetCode | null;
  extra_targets?: TargetCode[]; // §19 — 옛 큐 항목에는 없다(서버가 정한다)
  // §15.1 — 옛 큐 항목에는 없다(= 머신 없음). 이름은 대기 세트 표시용이고 전송하지 않는다
  machine_id?: number | null;
  machine_name?: string | null;
  session_id?: number;
  // §17 — 옛 큐 항목에는 없다 (= 양팔, 카드는 서버가 정함)
  is_one_arm?: boolean;
  block_key?: string;
  queued_at: string; // ISO datetime
}

export interface WorkoutSet {
  id: number;
  client_id: string | null;
  session_id: number;
  exercise_id: number;
  set_index: number;
  weight_kg: number;
  reps: number;
  is_warmup: boolean;
  note: string | null;
  created_at: string;
  volume_kg: number;
  is_weight_pr: boolean;
  is_e1rm_pr: boolean;
  target: TargetCode; // 항상 존재 — 타겟이 여러 개면 대표 타겟
  target_ko: string;
  extra_targets: TargetCode[]; // §19 추가 타겟 (고른 순서)
  extra_targets_ko: string[];
  technique: Technique | null; // §14
  machine_id: number | null; // §15.1 (null = 머신 없음)
  machine_name: string | null;
  is_one_arm: boolean; // §17.1
  block_key: string | null; // §17.2 (null = v9 서버가 저장한 세트)
}

export interface SetUpdateRequest {
  weight_kg?: number;
  reps?: number;
  is_warmup?: boolean;
  target?: TargetCode | null; // null 전송 = 종목 기본 타겟으로 되돌리기
  // §19 추가 타겟 교체. target만 보내고 이 칸을 빼면 서버가 추가 타겟을 비운다
  extra_targets?: TargetCode[];
  technique?: Technique | null; // §14 null 전송 = 일반 세트
  machine_id?: number | null; // §15.1 null 전송 = 머신 없음
  is_one_arm?: boolean; // §17.1
}

// ---------- Sessions ----------

export interface SessionListParams {
  from?: string;
  to?: string;
  limit?: number;
  offset?: number;
  user_id?: number; // §13 친구 열람
}

export interface SessionSummary {
  id: number;
  date: string;
  note: string | null;
  total_volume: number;
  exercise_count: number;
  set_count: number;
  // 부위 라벨 (§10.2): 세트 타겟을 부위로 합산해 1위(+2위가 25% 이상이면 함께 "하체·등").
  // 분할표를 두지 않고 그날 수행한 운동에서 도출. 유효 세트 없으면 전부 null
  main_region: Region | null;
  main_region_ko: string | null;
  region_label: string | null;
}

export interface SessionSetRecord {
  id: number;
  client_id: string | null;
  set_index: number;
  weight_kg: number;
  reps: number;
  is_warmup: boolean;
  volume_kg: number;
  note: string | null;
  created_at: string;
  target: TargetCode;
  target_ko: string;
  extra_targets: TargetCode[]; // §19 추가 타겟
  extra_targets_ko: string[];
  technique: Technique | null; // §14
  machine_id: number | null; // §15.1
  machine_name: string | null;
  is_one_arm: boolean; // §17.1
}

// 세션 상세의 종목 카드 하나 (§17.2) — 같은 종목이 한 세션에 여러 카드로 나올 수 있다
export interface SessionExerciseGroup {
  block_key: string; // 카드 식별자 — 이 카드에 세트를 더할 때 block_key로 보낸다
  exercise_id: number;
  name_ko: string;
  default_target: TargetCode; // 종목 기본 타겟 — 세트 타겟과 다를 때만 뱃지 표시
  load_multiplier: number; // 1보다 크면 한팔/양팔을 고를 수 있는 종목 (§17.1)
  is_assisted: boolean; // §18 보조 머신 종목 — 세트의 weight_kg는 보조 중량
  extra_default_targets: TargetCode[]; // §19 종목의 추가 기본 타겟
  sets: SessionSetRecord[];
}

// GET /api/sessions/{id} — 요약 필드(SessionSummary) + created_at + 종목 카드 목록(입력 순서)
export interface SessionDetail extends SessionSummary {
  created_at: string;
  exercises: SessionExerciseGroup[];
}

export interface SessionUpdateRequest {
  date?: string;
  note?: string | null;
}

// ---------- Bodyweight ----------

export interface BodyWeightEntry {
  id: number;
  date: string;
  weight_kg: number;
}

export interface BodyWeightCreateRequest {
  date: string;
  weight_kg: number;
}

// ---------- Stats (§4.2 6종) ----------

export interface RangeParams {
  from?: string;
  to?: string;
  include_warmup?: boolean;
  user_id?: number; // §13 친구 열람
}

export interface WeekVolumePoint {
  week_start: string; // 그 주 월요일 (§6.1)
  volume_kg: number;
}

export interface PrEvent {
  date: string;
  exercise_id: number;
  exercise_name_ko: string;
  kind: "weight" | "e1rm";
  value: number;
  weight_kg: number;
  reps: number;
  // §15.2 PR은 (종목, 머신) 범위 — 이 갱신이 일어난 머신 (null = 머신 없이 한 기록끼리)
  machine_id: number | null;
  machine_name: string | null;
}

export interface StatsSummary {
  this_week: {
    week_start: string;
    volume_kg: number;
    prev_volume_kg: number;
    change_pct: number | null; // 전주 볼륨 0이면 null
    in_progress: boolean;
    session_count: number;
    set_count: number;
    pr_count: number;
  };
  weekly_sparkline: WeekVolumePoint[]; // 최근 8주
  muscle_sets_this_week: {
    code: TargetCode; // 근육(level 2) — 세부는 근육으로 합산
    name_ko: string;
    region: Region;
    set_count: number;
  }[];
  recent_prs: PrEvent[]; // 최근 3건
  frequency: {
    days_this_week: number;
    weekly_streak: number; // 주 1회 이상 연속 주 수
    days_since_last: number | null;
  };
  totals: {
    tonnage_kg: number;
    session_count: number;
    set_count: number;
    rep_count: number;
  };
  analytics: AnalyticsGate; // §11.1 고급 분석 준비도
}

// ---------- Advanced analytics (§11) ----------

/** 훈련 주(웜업 아닌 세트가 있는 ISO 주) 수 기준 게이트. ready=false면 고급 엔드포인트는 403 */
export interface AnalyticsGate {
  ready: boolean;
  weeks_of_data: number;
  required_weeks: number;
}

/** 고급 분석 403 detail — 프론트는 잠금 카드로 바꿔 보여 준다 */
export interface InsufficientDataDetail {
  code: "insufficient_data";
  weeks_of_data: number;
  required_weeks: number;
}

export interface MuscleWeekFrequency {
  code: TargetCode | Region;
  name_ko: string;
  region: Region;
  per_week: number[]; // weeks 순서(오래된 → 이번 주)와 같은 길이 — 그 부위를 자극한 세션 수
  avg_per_week: number; // 이번 주(진행 중) 제외 평균
  days_since_last: number | null; // 한 번도 없으면 null
  neglected: boolean; // 자극한 적 있고 neglect_days 이상 지남
}

// GET /api/stats/advanced/frequency?weeks=
export interface AdvancedFrequency {
  weeks: string[]; // week_start 오래된 → 이번 주
  neglect_days: number;
  regions: MuscleWeekFrequency[];
  muscles: MuscleWeekFrequency[]; // 근육(level 2)
}

export interface TrendPoint {
  week_start: string;
  volume_kg: number;
  set_count: number;
  ma4_kg: number | null; // 이번 주 포함 4주 이동평균 (첫 훈련 주부터 4주 미만이면 null)
  acwr: number | null; // 이번 주 / 직전 4주 평균 (직전 4주가 없거나 0이면 null)
  in_progress: boolean;
}

// GET /api/stats/advanced/trend?weeks=
export interface TrendStats {
  first_week: string | null;
  acwr_warn: number; // 이 값 초과 = 급증 경고 (완료 주만 판정)
  points: TrendPoint[];
}

export interface RepMaxCell {
  reps: number;
  best_weight_kg: number | null; // 정확히 그 횟수로 든 최고 중량
  best_date: string | null;
  implied_weight_kg: number | null; // 그 횟수 이상으로 든 최고 중량 (단조 감소)
}

export interface RepPrEvent {
  date: string;
  weight_kg: number;
  reps: number;
  prev_reps: number;
}

// GET /api/stats/advanced/rep-max?exercise_id=
export interface RepMaxStats {
  exercise_id: number;
  name_ko: string;
  cells: RepMaxCell[]; // reps 1..12
  rep_prs: RepPrEvent[]; // 최신순, 최대 20
}

export interface FatiguePoint {
  ordinal: number; // 세션 내 그 종목의 n번째 워킹 세트
  sessions: number;
  avg_reps: number;
  avg_weight_kg: number;
  rel_reps: number | null; // 1세트 대비 횟수 비율 평균
}

export interface BucketShare {
  bucket: string;
  sets: number;
  share: number; // 0~1
}

// GET /api/stats/advanced/fatigue?exercise_id=&from=&to=
export interface FatigueStats {
  exercise_id: number;
  name_ko: string;
  sessions_used: number;
  points: FatiguePoint[];
  rep_ranges: BucketShare[]; // 1-5 · 6-12 · 13-20 · 21+
}

// GET /api/stats/advanced/intensity?exercise_id?&from=&to=
export interface IntensityStats {
  sets_total: number; // 강도 계산 대상 세트 (weight>0, 웜업 제외, 러닝 e1RM 존재)
  avg_intensity_pct: number | null;
  zones: BucketShare[]; // <60% · 60-70% · 70-80% · 80-90% · 90%+
  rep_ranges: BucketShare[];
}

export interface AttributionPoint {
  code: TargetCode; // 근육(level 2)
  name_ko: string;
  region: Region;
  direct_sets: number; // = /stats/muscles level 2 set_count
  indirect_sets: number; // 가중 전
  fractional_sets: number; // direct + weight × indirect
  direct_volume_kg: number;
  indirect_volume_kg: number; // 가중 전
  fractional_volume_kg: number;
}

// GET /api/stats/advanced/attribution?from=&to=&include_warmup=&indirect_weight=
export interface AttributionStats {
  indirect_weight: number;
  points: AttributionPoint[];
}

export type VolumeGranularity = "day" | "week" | "month";

export interface VolumeStatsParams extends RangeParams {
  granularity: VolumeGranularity;
}

export interface VolumePoint {
  period: string; // day: 'YYYY-MM-DD' / week: week_start / month: 'YYYY-MM'
  total_volume: number;
  per_muscle: Record<TargetCode, number>; // 근육(level 2) 코드 → 볼륨 (100% 귀속)
  per_region: Record<Region, number>;
}

export interface VolumeStats {
  granularity: VolumeGranularity;
  points: VolumePoint[];
}

// 타겟 행 전부(level 2·3). level 2 = 자기 + 세부 합산, level 3 = 자기만
export interface MusclePoint {
  code: TargetCode;
  name_ko: string;
  region: Region;
  level: 2 | 3;
  parent_code: TargetCode | null;
  volume_kg: number;
  set_count: number;
}

export interface MuscleStats {
  points: MusclePoint[];
}

export interface PrRecord {
  value: number;
  date: string;
  weight_kg: number;
  reps: number;
}

export interface ExerciseStatPoint {
  date: string;
  session_id: number;
  volume_kg: number;
  top_weight_kg: number;
  e1rm: number | null;
}

export interface ExerciseStats {
  exercise_id: number;
  name_ko: string;
  points: ExerciseStatPoint[];
  weight_pr: PrRecord | null;
  e1rm_pr: PrRecord | null;
}

export interface ExercisePrs {
  exercise_id: number;
  name_ko: string;
  weight_pr: PrRecord | null;
  e1rm_pr: PrRecord | null;
}

export interface PrStats {
  records: ExercisePrs[];
  feed: PrEvent[]; // 최근 PR 피드 (하루×종목×종류당 1건)
}

// GET /api/stats/family?base_movement= — §3.6 계열 합산 (웜업 제외, e1RM은 §6.1 규칙)
export interface FamilyExercise {
  id: number;
  name_ko: string;
}

export interface FamilyPoint {
  date: string;
  total_volume: number;
  top_e1rm: number | null; // 유효 세트(1≤reps≤12, weight>0) 없으면 null
}

export interface FamilyStats {
  base_movement: string;
  exercises: FamilyExercise[]; // 참여 활성 종목 (없으면 빈 배열 + points도 빈 배열, 404 아님)
  points: FamilyPoint[];
}

export interface CalendarPoint {
  date: string;
  volume_kg: number;
  session_count: number;
}

export interface CalendarStats {
  points: CalendarPoint[];
}

// ---------- Admin (§10.5, 읽기 전용) ----------

export interface AdminUser {
  id: number;
  username: string;
  display_name: string;
  is_admin: boolean;
  created_at: string;
  session_count: number;
  set_count: number;
  last_date: string | null;
}
