// §10.2 타겟 선택 시트 — 부위 → 근육 → 세부 3단계를 한 화면에. 어느 단계에서 골라도 된다.
// 기록·세션 상세(세트 타겟)와 종목 폼(기본 타겟)이 공용으로 쓴다.
//
// 두 가지 쓰임:
//  - 하나만 고르기: value + onSelect — 누르면 바로 닫힌다 (머신 참고 타겟·보조 근육 추가).
//  - 여러 개까지 (§19): values + onConfirm — 평소에는 하나만 고르기처럼 누르면 바로 끝나고,
//    "여러 개 선택"을 켜면 최대 3개까지 체크한 뒤 "완료"로 확정한다. 지금 타겟이 둘 이상이면 켜진 채 열린다.
import { useEffect, useState } from "react";
import type { Region, TargetCode } from "../../api/types";
import { REGION_NAMES_KO } from "../../api/types";
import { useTargets } from "../../hooks/useTargets";
import BottomSheet from "../BottomSheet";
import Button from "../Button";
import { MAX_TARGETS, sameTargets } from "./targetList";

const REGION_ORDER = Object.keys(REGION_NAMES_KO) as Region[];

export default function TargetSheet({
  open,
  value,
  values,
  defaultCode,
  defaultCodes,
  description,
  onClose,
  onSelect,
  onConfirm,
}: {
  open: boolean;
  /** 현재 선택 (체크 표시) — 하나만 고르기 */
  value?: TargetCode | null;
  /** 현재 선택 묶음 — 여러 개까지 (onConfirm과 함께) */
  values?: TargetCode[];
  /** 있으면 맨 위에 "기본 (종목 기본 타겟: OOO)" 항목을 둔다 — 세트 타겟용 */
  defaultCode?: TargetCode;
  /** 종목 기본 타겟 묶음 — 여러 개까지 쓸 때의 "기본" 항목 */
  defaultCodes?: TargetCode[];
  description?: string;
  onClose: () => void;
  onSelect?: (code: TargetCode) => void;
  /** 주면 여러 개 선택이 가능해진다 — 확정된 묶음(1~3개, 고른 순서)을 받는다 */
  onConfirm?: (codes: TargetCode[]) => void;
}) {
  const { muscles, childrenOf, nameOf, muscleOf } = useTargets();
  const canMulti = onConfirm !== undefined;
  const current: TargetCode[] = values ?? (value ? [value] : []);
  const defaults: TargetCode[] = defaultCodes ?? (defaultCode !== undefined ? [defaultCode] : []);
  const [multi, setMulti] = useState(false);
  const [picked, setPicked] = useState<TargetCode[]>([]);
  const currentKey = current.join(",");
  // 열릴 때마다 지금 선택에서 시작한다
  useEffect(() => {
    if (!open) return;
    const now = currentKey ? currentKey.split(",") : [];
    setPicked(now);
    setMulti(canMulti && now.length > 1);
  }, [open, currentKey, canMulti]);

  const shown = multi ? picked : current;
  const isOn = (code: TargetCode) => shown.includes(code);
  const full = multi && picked.length >= MAX_TARGETS;

  const tap = (code: TargetCode) => {
    if (!multi) {
      if (onConfirm) onConfirm([code]);
      else onSelect?.(code);
      return;
    }
    setPicked((prev) => {
      if (prev.includes(code)) return prev.filter((c) => c !== code);
      // 근육과 그 세부를 함께 두지 않는다 — 세부를 고르면 그 근육(전체)은 빠지고, 근육을 고르면 세부가 빠진다
      const kept = prev.filter((c) => (muscleOf(code) === code ? muscleOf(c) !== code : c !== muscleOf(code)));
      return kept.length >= MAX_TARGETS ? prev : [...kept, code];
    });
  };
  const tapDefault = () => {
    if (onConfirm) onConfirm(defaults);
    else if (defaults[0] !== undefined) onSelect?.(defaults[0]);
  };

  const rowCls = (on: boolean, dim: boolean) =>
    `flex min-h-11 w-full items-center justify-between gap-2 rounded-row px-2 text-left active:bg-surface-2 ${
      on ? "bg-accent-glow font-semibold text-accent" : dim ? "opacity-40" : ""
    }`;
  const chipCls = (on: boolean, dim: boolean) =>
    `rounded-full border px-3 py-1.5 text-xs ${
      on ? "border-accent bg-accent/10 font-semibold text-accent" : `border-line text-secondary ${dim ? "opacity-40" : ""}`
    }`;
  const defaultOn = defaults.length > 0 && sameTargets(shown, defaults);

  return (
    <BottomSheet open={open} onClose={onClose} title="타겟 부위">
      {description ? <p className="mb-2 text-xs text-muted">{description}</p> : null}
      {canMulti ? (
        <label className="mb-2 flex min-h-11 items-center gap-2 rounded-row bg-well px-3 text-sm">
          <input
            type="checkbox"
            className="h-5 w-5 accent-accent"
            checked={multi}
            onChange={(e) => {
              setMulti(e.target.checked);
              setPicked(current);
            }}
          />
          <span>
            여러 개 선택{" "}
            <span className="text-xs text-muted">
              한 세트가 두세 군데를 함께 노릴 때 (최대 {MAX_TARGETS}개, 볼륨은 똑같이 나눠 셉니다)
            </span>
          </span>
        </label>
      ) : null}
      {defaults.length > 0 ? (
        <button type="button" onClick={tapDefault} className={rowCls(defaultOn, false)}>
          <span>
            기본{" "}
            <span className="text-xs font-normal text-muted">
              종목 기본 타겟 · {defaults.map((c) => nameOf(c)).join(" · ")}
            </span>
          </span>
          {defaultOn ? <span aria-hidden="true">✓</span> : null}
        </button>
      ) : null}
      <div className="mt-2 flex flex-col gap-4 pb-2">
        {REGION_ORDER.map((region) => {
          const list = muscles.filter((m) => m.region === region);
          if (list.length === 0) return null;
          return (
            <section key={region}>
              <h3 className="mb-1 px-2 text-[11px] font-semibold tracking-wide text-faint uppercase">
                {REGION_NAMES_KO[region]}
              </h3>
              <ul className="flex flex-col gap-1">
                {list.map((m) => {
                  const details = childrenOf(m.code);
                  return (
                    <li key={m.code}>
                      <button
                        type="button"
                        onClick={() => tap(m.code)}
                        aria-pressed={multi ? isOn(m.code) : undefined}
                        className={rowCls(isOn(m.code), full && !isOn(m.code))}
                      >
                        <span>{m.name_ko}</span>
                        {isOn(m.code) ? <span aria-hidden="true">✓</span> : null}
                      </button>
                      {details.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5 px-2 pt-1 pb-1.5">
                          {details.map((d) => (
                            <button
                              key={d.code}
                              type="button"
                              onClick={() => tap(d.code)}
                              aria-pressed={multi ? isOn(d.code) : undefined}
                              className={chipCls(isOn(d.code), full && !isOn(d.code))}
                            >
                              {d.name_ko}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>
      {multi ? (
        <div className="sticky bottom-0 -mx-4 border-t border-hairline bg-surface px-4 pt-3 pb-1">
          <p className="mb-2 truncate text-xs text-muted" aria-live="polite">
            {picked.length === 0
              ? "타겟을 하나 이상 고르세요"
              : `${picked.length}/${MAX_TARGETS} · ${picked.map((c) => nameOf(c)).join(" · ")}`}
          </p>
          <Button full disabled={picked.length === 0} onClick={() => onConfirm?.(picked)}>
            완료
          </Button>
        </div>
      ) : null}
    </BottomSheet>
  );
}
