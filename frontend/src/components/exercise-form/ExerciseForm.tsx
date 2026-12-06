// §10.3 종목 생성·수정 폼 (v2) — 이름·계열·태그·기본 타겟·고급(체중 계수·중량 배수).
// 종목 선택 시트의 "새 종목 만들기"와 종목 관리 화면이 공용으로 쓴다.
// 속성→부위/계수 자동 유도 없음, 이름 자동 조합 없음 (§3.6 반증·사용자 결정).
// §15: 머신은 종목이 아니라 세트의 속성이라 이 폼에는 머신 칸이 없다. 머신을 고른 뒤 새 종목을
// 만들 때는 호출측이 머신의 이름·참고 타겟으로 values를 미리 채워서 넘긴다(고칠 수 있다).
import { useMemo, useState } from "react";
import type { Exercise, ExerciseCreateRequest, TargetCode } from "../../api/types";
import { useTargets } from "../../hooks/useTargets";
import TargetSheet from "../target/TargetSheet";
import { targetList } from "../target/targetList";
import { distinctBaseMovements, distinctTags, parseTags } from "./attributeUtils";

export interface ExerciseFormValues {
  name_ko: string;
  base_movement: string;
  tags: string[];
  default_target: TargetCode | null;
  extra_default_targets: TargetCode[]; // §19 추가 기본 타겟 (대표 타겟 뒤, 최대 2개)
  secondary_targets: TargetCode[]; // §11.2 보조 근육 (간접 볼륨 후보)
  bodyweight_factor: string;
  load_multiplier: string;
  is_assisted: boolean; // §18 보조 머신 종목 — 입력 중량을 체중에서 뺀다
}

export const MAX_SECONDARY = 5;

export const EMPTY_FORM: ExerciseFormValues = {
  name_ko: "",
  base_movement: "",
  tags: [],
  default_target: null,
  extra_default_targets: [],
  secondary_targets: [],
  bodyweight_factor: "0",
  load_multiplier: "1",
  is_assisted: false,
};

export function formFromExercise(ex: Exercise): ExerciseFormValues {
  return {
    name_ko: ex.name_ko,
    base_movement: ex.base_movement ?? "",
    tags: ex.tags,
    default_target: ex.default_target,
    extra_default_targets: ex.extra_default_targets,
    secondary_targets: ex.secondary_targets,
    bodyweight_factor: String(ex.bodyweight_factor),
    load_multiplier: String(ex.load_multiplier),
    is_assisted: ex.is_assisted,
  };
}

/** 검증 후 요청 본문 생성. 오류면 문자열 반환 */
export function validateForm(v: ExerciseFormValues): ExerciseCreateRequest | string {
  const name = v.name_ko.trim();
  if (name.length < 1 || name.length > 50) return "이름은 1~50자로 입력하세요";
  if (!v.default_target) return "기본 타겟 부위를 선택하세요";
  const bw = Number(v.bodyweight_factor);
  if (!Number.isFinite(bw) || bw < 0 || bw > 1) return "체중 계수는 0~1 사이 숫자여야 합니다";
  const lm = Number(v.load_multiplier);
  if (!Number.isFinite(lm) || lm <= 0) return "중량 배수는 0보다 큰 숫자여야 합니다";
  if (v.is_assisted && bw <= 0) return "보조 머신 종목은 체중 계수가 0보다 커야 합니다 (보통 1)";
  if (v.tags.length > 20) return "태그는 20개 이하로 입력하세요";
  if (v.tags.some((t) => t.length > 30)) return "태그는 30자 이하로 입력하세요";
  const secondary = v.secondary_targets.filter((c) => c !== v.default_target);
  if (secondary.length > MAX_SECONDARY) return `보조 근육은 ${MAX_SECONDARY}개 이하로 선택하세요`;
  return {
    name_ko: name,
    base_movement: v.base_movement.trim() || null,
    tags: v.tags,
    default_target: v.default_target,
    extra_default_targets: v.extra_default_targets.filter((c) => c !== v.default_target),
    secondary_targets: secondary,
    bodyweight_factor: bw,
    load_multiplier: lm,
    is_assisted: v.is_assisted,
  };
}

const INPUT_CLS =
  "mt-1 w-full rounded-field border border-transparent bg-well px-4 py-3 outline-none placeholder:text-faint focus:border-accent";

function SuggestInput({
  label,
  value,
  options,
  placeholder,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  placeholder: string;
  onChange: (v: string) => void;
}) {
  const [focused, setFocused] = useState(false);
  const suggestions = useMemo(() => {
    const t = value.trim().toLowerCase();
    const list = t ? options.filter((o) => o.toLowerCase().includes(t) && o !== value.trim()) : options;
    return list.slice(0, 8);
  }, [value, options]);
  return (
    <label className="block min-w-0">
      <span className="text-sm text-muted">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        placeholder={placeholder}
        maxLength={50}
        className={INPUT_CLS}
      />
      {focused && suggestions.length > 0 ? (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {suggestions.map((o) => (
            <button
              key={o}
              type="button"
              onMouseDown={(e) => e.preventDefault()} // input blur 전에 값 선택이 동작하도록
              onClick={() => onChange(o)}
              className="rounded-chip bg-well px-3 py-1.5 text-xs text-secondary active:bg-surface-2"
            >
              {o}
            </button>
          ))}
        </div>
      ) : null}
    </label>
  );
}

/** 태그 상자 — 칩 + 입력(쉼표/Enter로 추가) + 자주 쓰는 태그 제안 */
function TagBox({
  tags,
  suggestions,
  onChange,
}: {
  tags: string[];
  suggestions: string[];
  onChange: (tags: string[]) => void;
}) {
  const [draft, setDraft] = useState("");
  const commit = () => {
    const next = parseTags(draft).filter((t) => !tags.includes(t));
    if (next.length) onChange([...tags, ...next]);
    setDraft("");
  };
  const remaining = suggestions.filter((s) => !tags.includes(s)).slice(0, 10);
  return (
    <div>
      <span className="text-sm text-muted">태그 (장비·자세·그립·각도 등, 선택)</span>
      <div className="mt-1 flex flex-wrap items-center gap-1.5 rounded-field bg-well px-3 py-2">
        {tags.map((t) => (
          <span key={t} className="flex items-center gap-1 rounded-tag bg-surface px-2 py-1 text-xs text-secondary shadow-card">
            {t}
            <button
              type="button"
              aria-label={`${t} 태그 제거`}
              className="text-muted"
              onClick={() => onChange(tags.filter((x) => x !== t))}
            >
              ✕
            </button>
          </span>
        ))}
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              commit();
            }
          }}
          onBlur={commit}
          placeholder={tags.length ? "" : "예: 바벨, 시티드"}
          className="min-w-[8ch] flex-1 bg-transparent py-1 outline-none placeholder:text-faint"
        />
      </div>
      {remaining.length > 0 ? (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {remaining.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onChange([...tags, s])}
              className="rounded-chip border border-line px-2.5 py-1 text-xs text-muted active:bg-surface-2"
            >
              + {s}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export default function ExerciseForm({
  values,
  onChange,
  exercises,
  advancedOpen,
  onToggleAdvanced,
}: {
  values: ExerciseFormValues;
  onChange: (next: ExerciseFormValues) => void;
  /** 자동완성 소스 (계열·태그) */
  exercises: Exercise[];
  advancedOpen: boolean;
  onToggleAdvanced: () => void;
}) {
  const { nameOf, muscleOf } = useTargets();
  const [targetOpen, setTargetOpen] = useState(false);
  const [secondaryOpen, setSecondaryOpen] = useState(false);
  const baseOptions = useMemo(() => distinctBaseMovements(exercises), [exercises]);
  const tagOptions = useMemo(() => distinctTags(exercises), [exercises]);
  const set = (patch: Partial<ExerciseFormValues>) => onChange({ ...values, ...patch });

  return (
    <div className="space-y-4">
      <label className="block">
        <span className="text-sm text-muted">이름</span>
        <input
          value={values.name_ko}
          onChange={(e) => set({ name_ko: e.target.value })}
          placeholder="예: 케이블 트라이셉스 푸시다운"
          maxLength={50}
          className={INPUT_CLS}
        />
      </label>

      <div>
        <span className="text-sm text-muted">
          기본 타겟 부위 (필수 — 기록할 때 세트마다 바꿀 수 있음. 두세 군데를 함께 노리는 종목은 여러 개 선택)
        </span>
        <div className="mt-1.5">
          <button
            type="button"
            onClick={() => setTargetOpen(true)}
            className={`touch-target w-full rounded-field border px-4 text-left text-sm ${
              values.default_target ? "border-accent/40 bg-accent-glow font-semibold text-accent" : "border-line text-muted"
            }`}
          >
            {values.default_target
              ? targetList(values.default_target, values.extra_default_targets)
                  .map((c) => nameOf(c))
                  .join(" · ")
              : "타겟 선택"}
          </button>
        </div>
      </div>

      <div>
        <span className="text-sm text-muted">보조 근육 (선택 — 고급 분석의 간접 볼륨에만 사용)</span>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {values.secondary_targets.map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => set({ secondary_targets: values.secondary_targets.filter((c) => c !== code) })}
              className="rounded-full border border-line bg-well px-3 py-1.5 text-xs text-secondary"
              aria-label={`${nameOf(code)} 제거`}
            >
              {nameOf(code)} ×
            </button>
          ))}
          {values.secondary_targets.length < MAX_SECONDARY ? (
            <button
              type="button"
              onClick={() => setSecondaryOpen(true)}
              className="rounded-full border border-dashed border-line-dashed px-3 py-1.5 text-xs text-muted"
            >
              + 추가
            </button>
          ) : null}
        </div>
        <span className="mt-1 block text-xs text-muted">
          기본 타겟과 같은 근육은 넣을 수 없습니다. 총볼륨·PR에는 영향이 없습니다.
        </span>
      </div>

      <SuggestInput
        label="계열 (선택 — 같은 동작끼리 분석에서 합산)"
        value={values.base_movement}
        options={baseOptions}
        placeholder="예: 푸시다운"
        onChange={(v) => set({ base_movement: v })}
      />

      <TagBox tags={values.tags} suggestions={tagOptions} onChange={(tags) => set({ tags })} />

      <div>
        <button type="button" className="touch-target text-sm text-muted" onClick={onToggleAdvanced}>
          {advancedOpen ? "▾ 고급 설정" : "▸ 고급 설정"}
        </button>
        {advancedOpen ? (
          <div className="mt-2 space-y-3 rounded-well border border-line p-3">
            <label className="block">
              <span className="text-sm text-muted">체중 계수 (0~1)</span>
              <input
                value={values.bodyweight_factor}
                onChange={(e) => set({ bodyweight_factor: e.target.value })}
                inputMode="decimal"
                className={`${INPUT_CLS} font-numeric`}
              />
              <span className="mt-1 block text-xs text-muted">맨몸 운동이 유효 중량에 포함할 체중 비율 (풀업 1, 푸시업 0.65)</span>
            </label>
            <label className="block">
              <span className="text-sm text-muted">중량 배수</span>
              <input
                value={values.load_multiplier}
                onChange={(e) => set({ load_multiplier: e.target.value })}
                inputMode="decimal"
                className={`${INPUT_CLS} font-numeric`}
              />
              <span className="mt-1 block text-xs text-muted">양손 덤벨 동시 운동은 2 (한쪽 덤벨 무게로 입력)</span>
            </label>
            {/* §18 보조 머신 종목 — 켜면서 체중 계수가 0이면 1로 맞춘다 (0이면 볼륨이 늘 0) */}
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-0.5 h-5 w-5 shrink-0 accent-accent"
                checked={values.is_assisted}
                onChange={(e) =>
                  set({
                    is_assisted: e.target.checked,
                    ...(e.target.checked && !(Number(values.bodyweight_factor) > 0)
                      ? { bodyweight_factor: "1" }
                      : {}),
                  })
                }
              />
              <span>
                <span className="text-sm text-muted">보조 머신 (어시스트)</span>
                <span className="mt-1 block text-xs text-muted">
                  무릎·발 받침이 몸을 밀어 올려 주는 머신. 적는 중량은 보조 중량이고, 볼륨은 (체중 − 보조 중량) × 횟수로
                  계산합니다. 중량 PR에는 넣지 않습니다.
                </span>
              </span>
            </label>
          </div>
        ) : null}
      </div>

      <TargetSheet
        open={targetOpen}
        values={values.default_target ? targetList(values.default_target, values.extra_default_targets) : []}
        description="이 종목을 기록할 때 기본으로 선택될 부위입니다. 기록 중에 세트마다 바꿀 수 있습니다."
        onClose={() => setTargetOpen(false)}
        onConfirm={(codes) => {
          // 기본 타겟이 바뀌어 보조 근육과 같은 근육이 되면 그 보조 근육은 뺀다 (서버 불변식과 동일)
          const muscles = codes.map((c) => muscleOf(c));
          set({
            default_target: codes[0] ?? null,
            extra_default_targets: codes.slice(1),
            secondary_targets: values.secondary_targets.filter((c) => !muscles.includes(muscleOf(c))),
          });
          setTargetOpen(false);
        }}
      />
      <TargetSheet
        open={secondaryOpen}
        value={null}
        description="이 종목이 간접적으로 쓰는 근육입니다. 고급 분석의 '관여 근육 분배'에서 간접 세트(기본 0.5)로만 집계됩니다."
        onClose={() => setSecondaryOpen(false)}
        onSelect={(code) => {
          setSecondaryOpen(false);
          const taken = values.default_target
            ? targetList(values.default_target, values.extra_default_targets).map((c) => muscleOf(c))
            : [];
          if (taken.includes(muscleOf(code))) return;
          if (values.secondary_targets.includes(code)) return;
          set({ secondary_targets: [...values.secondary_targets, code] });
        }}
      />
    </div>
  );
}
