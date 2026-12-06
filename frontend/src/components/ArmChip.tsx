// §17.1 양팔/한팔 선택 — 중량 배수가 1보다 큰 종목(덤벨 한 개 무게를 적는 종목)의 기록 카드와
// 세트 편집 폼에만 보인다. 양팔(기본) = 입력 중량 × 배수, 한팔 = 입력 중량 그대로(한쪽만 한 세트).
// PR·추정 1RM은 입력 중량 기준이라 어느 쪽이든 같다.

/** 이 종목에서 양팔/한팔을 고를 수 있는가 — 배수가 1 이하면 고를 것이 없다 */
export function canChooseArm(loadMultiplier: number | null | undefined): boolean {
  return (loadMultiplier ?? 1) > 1;
}

export function OneArmBadge({ on }: { on: boolean | null | undefined }) {
  if (!on) return null;
  return (
    <span className="shrink-0 rounded-tag border border-accent/30 px-1.5 py-0.5 text-[10px] font-semibold text-accent">
      한팔
    </span>
  );
}

export default function ArmChip({
  oneArm,
  onChange,
}: {
  oneArm: boolean;
  onChange: (oneArm: boolean) => void;
}) {
  const option = (label: string, value: boolean) => {
    const selected = oneArm === value;
    return (
      <button
        type="button"
        role="radio"
        aria-checked={selected}
        onClick={() => {
          if (!selected) onChange(value);
        }}
        className={`touch-target px-3 text-xs font-semibold ${
          selected ? "bg-accent-glow text-accent" : "text-muted"
        }`}
      >
        {label}
      </button>
    );
  };
  return (
    <div
      role="radiogroup"
      aria-label="양팔 또는 한팔"
      className={`flex shrink-0 overflow-hidden rounded-chip border ${
        oneArm ? "border-accent/40" : "border-line"
      }`}
    >
      {option("양팔", false)}
      {option("한팔", true)}
    </div>
  );
}
