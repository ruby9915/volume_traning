// §10.2 종목 카드·세트 편집 폼의 타겟 칩 — 탭하면 TargetSheet. 기록·세션 상세 공용.
// §19: 타겟이 여러 개면 extra로 추가 타겟을 넘긴다 ("타겟 · 상부·중부" 또는 "타겟 · 상부 +1").
import type { TargetCode } from "../../api/types";
import { useTargets } from "../../hooks/useTargets";
import { sameTargets, targetList, targetsLabel } from "./targetList";

export default function TargetChipButton({
  value,
  extra,
  defaultCode,
  defaultExtra,
  onClick,
  label = "타겟",
}: {
  /** 현재 대표 타겟 코드 */
  value: TargetCode;
  /** 추가 타겟 (§19) */
  extra?: TargetCode[];
  /** 종목 기본 타겟 — 같으면 muted, 다르면 accent 강조 (사용자가 바꿨다는 표시) */
  defaultCode?: TargetCode;
  /** 종목의 추가 기본 타겟 (§19) */
  defaultExtra?: TargetCode[];
  onClick: () => void;
  label?: string;
}) {
  const { nameOf } = useTargets();
  const codes = targetList(value, extra);
  const changed = defaultCode !== undefined && !sameTargets(codes, targetList(defaultCode, defaultExtra));
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label="세트 타겟 부위"
      className={`shrink-0 rounded-chip border px-2.5 py-1 text-[11px] font-semibold ${
        changed ? "border-accent/40 bg-accent-glow text-accent" : "border-line text-muted"
      }`}
    >
      {label} · {targetsLabel(nameOf, codes)}
    </button>
  );
}
