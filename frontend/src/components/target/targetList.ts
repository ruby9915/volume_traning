// §19 세트·종목의 타겟 묶음 — 대표 타겟이 맨 앞, 그 뒤에 추가 타겟(최대 2개).
// API는 대표(target / default_target)와 추가(extra_targets / extra_default_targets)를 따로 주고받고,
// 화면에서는 한 배열로 다룬다.
import type { TargetCode } from "../../api/types";

/** 타겟은 모두 합쳐 이 개수까지 (서버 schemas.MAX_EXTRA_TARGETS + 1) */
export const MAX_TARGETS = 3;

/** 대표 + 추가 → 한 배열 (대표와 같은 코드·중복은 뺀다) */
export function targetList(primary: TargetCode, extra?: TargetCode[] | null): TargetCode[] {
  const out: TargetCode[] = primary ? [primary] : [];
  for (const code of extra ?? []) if (code && !out.includes(code)) out.push(code);
  return out;
}

/** 같은 타겟 묶음인지 — 순서는 따지지 않는다 (볼륨은 똑같이 나누므로 순서에 뜻이 없다) */
export function sameTargets(a: TargetCode[], b: TargetCode[]): boolean {
  return a.length === b.length && a.every((code) => b.includes(code));
}

/** 요청 본문 조각 — 대표와 추가로 다시 나눈다 */
export function targetFields(codes: TargetCode[]): { target: TargetCode; extra_targets: TargetCode[] } {
  return { target: codes[0], extra_targets: codes.slice(1) };
}

/** 칩·뱃지용 짧은 이름: 둘이고 짧으면 "상부·중부", 길면 "상부 +1" */
export function targetsLabel(nameOf: (code: TargetCode) => string, codes: TargetCode[]): string {
  if (codes.length === 0) return "";
  const names = codes.map((c) => nameOf(c));
  const joined = names.join("·");
  if (codes.length === 1 || (codes.length === 2 && joined.length <= 12)) return joined;
  return `${names[0]} +${codes.length - 1}`;
}
