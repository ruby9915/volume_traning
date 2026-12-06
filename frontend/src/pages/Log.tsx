import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  apiErrorMessage,
  deleteSet,
  fetchBodyweight,
  fetchExercises,
  fetchLastRecord,
  fetchSession,
  fetchSessions,
  getOutbox,
  newBlockKey,
  saveBodyweight,
  saveSet,
  subscribeOutbox,
  updateOutboxMachine,
  updateOutboxOneArm,
  updateOutboxTarget,
  updateSet,
} from "../api/client";
import type {
  Exercise,
  Machine,
  MachineRef,
  OutboxItem,
  Region,
  SessionDetail,
  TargetCode,
  WorkoutSet,
} from "../api/types";
import type { Technique } from "../api/types";
import { useTargets } from "../hooks/useTargets";
import { useAppStore } from "../store";
import { useResolvedTheme } from "../theme";
import { WEEKDAYS_KO, formatShortDate, parseDateStr, todayStr } from "../utils/date";
import { fmtClock, fmtInt, fmtWeight } from "../utils/format";
import { validateSetInput } from "../utils/setInput";
import ArmChip, { OneArmBadge, canChooseArm } from "../components/ArmChip";
import Button from "../components/Button";
import Card from "../components/Card";
import DashedAddButton from "../components/DashedAddButton";
import FlushFailuresBanner from "../components/FlushFailuresBanner";
import Modal from "../components/Modal";
import Spinner from "../components/Spinner";
import Stepper from "../components/Stepper";
import BackfillModal from "../components/backfill/BackfillModal";
import { backfillPatch, useBackfill } from "../components/backfill/useBackfill";
import ExercisePicker from "../components/exercise-picker/ExercisePicker";
import { pushRecent } from "../components/exercise-picker/recentExercises";
import MachineChipButton from "../components/machine/MachineChipButton";
import MachineSheet from "../components/machine/MachineSheet";
import { machineBadgeLabel, machineRefOf, sameMachine } from "../components/machine/machineRef";
import TargetChipButton from "../components/target/TargetChipButton";
import TechniqueChip, { TechniqueBadge } from "../components/TechniqueChip";
import TargetSheet from "../components/target/TargetSheet";
import { sameTargets, targetFields, targetList, targetsLabel } from "../components/target/targetList";

function parseTs(s: string): number {
  const iso = s.includes("T") ? s : s.replace(" ", "T") + "Z";
  const t = Date.parse(iso);
  return Number.isNaN(t) ? Date.now() : t;
}

const WEEKDAYS_EN = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

/** 다크 IRON 헤더 날짜: "07.21" */
function headerDateIron(dateStr: string): string {
  const d = parseDateStr(dateStr);
  return `${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")}`;
}

/** 라이트 FRESH 헤더 날짜: "7월 21일 (화)" */
function headerDateFresh(dateStr: string): string {
  const d = parseDateStr(dateStr);
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEKDAYS_KO[d.getDay()]})`;
}

function weekdayEn(dateStr: string): string {
  return WEEKDAYS_EN[parseDateStr(dateStr).getDay()];
}

function setLabel(weight: number, reps: number, warmup: boolean): string {
  return `${warmup ? "W " : ""}${fmtWeight(weight)}×${reps}`;
}

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return now;
}

interface LSet {
  key: string;
  id: number | null;
  client_id: string | null;
  weight_kg: number;
  reps: number;
  is_warmup: boolean;
  volume_kg: number | null;
  target: TargetCode; // §10.2 세트 타겟 (전송 대기 세트는 카드 타겟 또는 종목 기본)
  extra_targets: TargetCode[]; // §19 추가 타겟
  technique: Technique | null; // §14 운동 방식
  machine_id: number | null; // §15.1 세트를 수행한 머신 (null = 머신 없음)
  machine_name: string | null;
  is_one_arm: boolean; // §17.1 한팔 세트
  created_ms: number;
  pending: boolean;
  prW: boolean;
  prE: boolean;
}

// 종목 카드 하나 (§17.2) — 같은 종목이 한 세션에 여러 카드로 있을 수 있어 key로 구분한다
interface LGroup {
  key: string;
  exercise_id: number;
  name_ko: string;
  default_target: TargetCode;
  default_extra: TargetCode[]; // §19 종목의 추가 기본 타겟
  sets: LSet[];
}

/* 시안에 없는 기존 요소 — 퀵칩과 같은 필/칩 톤으로 배치 */
function WarmupToggle({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-pressed={on}
      className={`touch-target rounded-chip border px-4 text-xs font-semibold ${
        on ? "border-accent/40 bg-accent-glow text-accent" : "border-line text-muted"
      }`}
    >
      웜업
    </button>
  );
}

function SetEditor({
  set: s,
  defaultTarget,
  defaultExtra,
  region,
  canOneArm,
  assisted,
  weightStep,
  onSaved,
  onDeleted,
  onCancel,
}: {
  set: LSet;
  defaultTarget: TargetCode;
  /** 종목의 추가 기본 타겟 (§19) */
  defaultExtra: TargetCode[];
  /** 종목의 부위 — 머신 시트에서 같은 부위 머신을 앞에 둔다 */
  region: Region | null;
  /** 중량 배수가 1보다 큰 종목 — 양팔/한팔 선택을 보여 준다 (§17.1) */
  canOneArm: boolean;
  /** §18 보조 머신 종목 — 중량 칸이 보조 중량이다 */
  assisted: boolean;
  weightStep: number;
  onSaved: (updated: WorkoutSet) => void;
  onDeleted: () => void;
  onCancel: () => void;
}) {
  const [w, setW] = useState(s.weight_kg);
  const [r, setR] = useState(s.reps);
  const [warm, setWarm] = useState(s.is_warmup);
  const [technique, setTechnique] = useState<Technique | null>(s.technique);
  const [oneArm, setOneArm] = useState(s.is_one_arm);
  // §19 이 세트의 타겟 묶음 (대표가 맨 앞)
  const [targets, setTargets] = useState<TargetCode[]>(() => targetList(s.target, s.extra_targets));
  const [machine, setMachine] = useState<MachineRef | null>(machineRefOf(s.machine_id, s.machine_name));
  const [sheetOpen, setSheetOpen] = useState(false);
  const [machineOpen, setMachineOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const save = async () => {
    const v = validateSetInput(w, r);
    if (v) {
      setErr(v);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      onSaved(
        await updateSet(s.id as number, {
          weight_kg: w,
          reps: r,
          is_warmup: warm,
          ...targetFields(targets),
          technique,
          machine_id: machine?.id ?? null,
          ...(canOneArm ? { is_one_arm: oneArm } : {}),
        }),
      );
    } catch (e) {
      setErr(apiErrorMessage(e));
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm("이 세트를 삭제할까요?")) return;
    setBusy(true);
    setErr(null);
    try {
      await deleteSet(s.id as number);
      onDeleted();
    } catch (e) {
      setErr(apiErrorMessage(e));
      setBusy(false);
    }
  };

  return (
    <div className="rounded-sub bg-well p-3 dark:bg-surface-sunken">
      {/* 모바일 가로 넘침 방지 — ± 버튼(44px 고정)×4가 한 행에 안 들어가므로 스테퍼는
          세로 스택, 웜업 토글·타겟 칩은 별도 행 배치 */}
      <div className="flex flex-col gap-2">
        <Stepper
          label={assisted ? "보조 중량(kg)" : "중량(kg)"}
          value={w}
          step={weightStep}
          onChange={setW}
          min={0}
          max={500}
        />
        <Stepper
          label="횟수"
          value={r}
          step={1}
          onChange={(v) => setR(Math.round(v))}
          min={1}
          max={100}
          inputMode="numeric"
        />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        <WarmupToggle on={warm} onToggle={() => setWarm(!warm)} />
        <TechniqueChip value={technique} onChange={setTechnique} />
        {canOneArm ? <ArmChip oneArm={oneArm} onChange={setOneArm} /> : null}
        {/* §10.2 개별 세트 타겟 변경 */}
        <TargetChipButton
          value={targets[0]}
          extra={targets.slice(1)}
          defaultCode={defaultTarget}
          defaultExtra={defaultExtra}
          onClick={() => setSheetOpen(true)}
        />
        {/* §15.1 개별 세트 머신 변경 */}
        <MachineChipButton value={machine} onClick={() => setMachineOpen(true)} />
      </div>
      {err ? <p className="mt-2 text-center text-sm text-danger">{err}</p> : null}
      <div className="mt-3 flex gap-2">
        <Button variant="danger" onClick={() => void remove()} disabled={busy}>
          삭제
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy} className="ml-auto">
          취소
        </Button>
        <Button onClick={() => void save()} disabled={busy}>
          저장
        </Button>
      </div>
      <TargetSheet
        open={sheetOpen}
        values={targets}
        defaultCodes={targetList(defaultTarget, defaultExtra)}
        onClose={() => setSheetOpen(false)}
        onConfirm={(codes) => {
          setTargets(codes);
          setSheetOpen(false);
        }}
      />
      <MachineSheet
        open={machineOpen}
        value={machine}
        region={region}
        description="이 세트 하나의 머신만 바꿉니다."
        onClose={() => setMachineOpen(false)}
        onSelect={(m) => {
          setMachine(m);
          setMachineOpen(false);
        }}
      />
    </div>
  );
}

function BodyweightModal({
  open,
  onClose,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setValue("");
      setErr(null);
      setBusy(false);
    }
  }, [open]);

  const save = async () => {
    const n = parseFloat(value);
    if (Number.isNaN(n) || n <= 0 || n > 300) {
      setErr("체중을 올바르게 입력하세요 (kg)");
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await saveBodyweight({ date: todayStr(), weight_kg: Math.round(n * 10) / 10 });
      onSaved();
    } catch (e) {
      setErr(apiErrorMessage(e));
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="체중 입력">
      <p className="text-sm text-muted">
        맨몸 운동의 볼륨 계산에 체중이 사용됩니다. 현재 체중을 입력해 주세요.
      </p>
      <div className="mt-3 flex items-center gap-2">
        <input
          type="text"
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="예: 72.5"
          className="min-h-12 w-full rounded-xl border border-line bg-bg px-4 text-lg"
        />
        <span className="text-muted">kg</span>
      </div>
      {err ? <p className="mt-2 text-sm text-danger">{err}</p> : null}
      <div className="mt-4 flex gap-2">
        <Button variant="ghost" onClick={onClose} disabled={busy}>
          나중에
        </Button>
        <Button full onClick={() => void save()} disabled={busy}>
          저장
        </Button>
      </div>
    </Modal>
  );
}

export default function Log() {
  const queryClient = useQueryClient();
  const {
    activeExerciseId,
    activeBlockKey,
    stepper,
    restStartedAt,
    weightStep,
    restTargetSeconds,
    targets,
    machines,
    setActiveExercise,
    setStepper,
    setTarget,
    setMachine,
    startRest,
    endSession,
  } = useAppStore();
  const { nameOf, regionOf } = useTargets();

  const [serverSession, setServerSession] = useState<SessionDetail | null>(null);
  const [savedSets, setSavedSets] = useState<WorkoutSet[]>([]);
  const [outbox, setOutbox] = useState<OutboxItem[]>(() => getOutbox());
  const [bwCheckPending, setBwCheckPending] = useState(false);
  const [boundary, setBoundary] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [bwModalOpen, setBwModalOpen] = useState(false);
  const [inputError, setInputError] = useState<string | null>(null);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [targetSheetOpen, setTargetSheetOpen] = useState(false);
  const [machineSheetOpen, setMachineSheetOpen] = useState(false);

  const boundaryRef = useRef(false);
  const needNewSessionRef = useRef(false);
  const postBoundaryIdsRef = useRef<Set<string>>(new Set());
  const newSessionIdRef = useRef<number | null>(null);
  const prFlagsRef = useRef(new Map<string, { w: boolean; e: boolean }>());
  // 지난 기록이 도착하면 스테퍼를 채울 종목 id (없으면 채우지 않는다)
  const awaitLastRecordRef = useRef<number | null>(null);
  // 이 카드를 연 뒤 스테퍼를 직접 만졌는가 — 만졌으면 머신을 바꿔도 값을 덮어쓰지 않는다 (§15.3)
  const stepperTouchedRef = useRef(false);
  // 이 카드를 연 뒤 양팔/한팔을 직접 골랐는가 — 골랐으면 늦게 도착한 지난 기록이 덮어쓰지 않는다 (§17.1)
  const armTouchedRef = useRef(false);
  const bwPromptedRef = useRef(false);
  const prevOutboxLen = useRef(0);

  const today = todayStr();
  const now = useNow(restStartedAt != null);
  // 스테퍼 라벨 등 토큰으로 표현 불가능한 테마별 문구 분기용
  const isDark = useResolvedTheme() === "dark";

  const refreshSession = useCallback(async () => {
    try {
      const day = todayStr();
      const sessions = await fetchSessions({ from: day, to: day, limit: 10 });
      if (sessions.length === 0) {
        if (!boundaryRef.current) setServerSession(null);
        return;
      }
      const latest = sessions.reduce((a, b) => (b.id > a.id ? b : a));
      const detail = await fetchSession(latest.id);
      const serverClientIds = new Set<string>();
      for (const g of detail.exercises)
        for (const s of g.sets) if (s.client_id) serverClientIds.add(s.client_id);
      if (boundaryRef.current) {
        const isNew =
          detail.id === newSessionIdRef.current ||
          [...postBoundaryIdsRef.current].some((cid) => serverClientIds.has(cid));
        if (!isNew) return;
        boundaryRef.current = false;
        setBoundary(false);
      }
      setServerSession(detail);
      setSavedSets((prev) =>
        prev.filter(
          (s) =>
            s.session_id === detail.id &&
            !(s.client_id != null && serverClientIds.has(s.client_id)) &&
            !detail.exercises.some((g) => g.sets.some((x) => x.id === s.id)),
        ),
      );
    } catch {
      // 오프라인 등 — 로컬 표시 유지 (§5.4)
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  useEffect(
    () =>
      subscribeOutbox((items) => {
        setOutbox(items);
        // 항목이 줄어들 때마다 재조회 — flush 부분 성공분도 즉시 화면 반영 (§5.4)
        if (items.length < prevOutboxLen.current) void refreshSession();
        prevOutboxLen.current = items.length;
      }),
    [refreshSession],
  );

  // §10.2 carry-over 금지 — 앱을 켜 둔 채 03:00 경계를 지나면 날짜가 바뀌어
  // 다음 저장이 새 lazy 세션을 만든다. 이전 날짜에 고른 카드 타겟·머신은 폐기한다.
  useEffect(() => {
    const st = useAppStore.getState();
    if (st.stickyDate != null && st.stickyDate !== todayStr()) st.clearSticky();
  }, []);

  const exercisesQuery = useQuery({ queryKey: ["exercises"], queryFn: () => fetchExercises() });
  const exercises = useMemo(() => exercisesQuery.data ?? [], [exercisesQuery.data]);
  const exMap = useMemo(() => new Map(exercises.map((e) => [e.id, e])), [exercises]);

  const bwQuery = useQuery({ queryKey: ["bodyweight"], queryFn: () => fetchBodyweight(1) });
  const latestBw = bwQuery.data?.[0]?.weight_kg ?? 0;

  const estVolume = useCallback(
    (exId: number, w: number, reps: number, oneArm: boolean) => {
      const ex = exMap.get(exId);
      const multiplier = ex?.load_multiplier ?? 1;
      const bodyweight = (ex?.bodyweight_factor ?? 0) * latestBw;
      // §18.1 보조 머신 종목은 체중에서 보조 중량을 뺀다 (0 미만이면 0)
      const load = ex?.is_assisted ? Math.max(bodyweight - w, 0) : w + bodyweight;
      // §17.1 한팔 세트는 중량 배수를 곱하지 않는다 (서버 set_volume VIEW와 같은 식)
      return load * (oneArm && multiplier > 1 ? 1 : multiplier) * reps;
    },
    [exMap, latestBw],
  );

  const activeExercise = activeExerciseId != null ? (exMap.get(activeExerciseId) ?? null) : null;
  const activeCanOneArm = canChooseArm(activeExercise?.load_multiplier);
  const activeAssisted = activeExercise?.is_assisted ?? false; // §18 보조 머신 종목
  // §10.2 활성 카드의 sticky 타겟 — 미지정이면 종목 기본 타겟
  const activeDefaultTarget = activeExercise?.default_target ?? "";
  // §19 종목의 기본 타겟 묶음(대표 + 추가)과 이 카드의 타겟 묶음
  const activeDefaultTargets = useMemo(
    () => targetList(activeDefaultTarget, activeExercise?.extra_default_targets),
    [activeDefaultTarget, activeExercise?.extra_default_targets],
  );
  const activeTargets: TargetCode[] =
    (activeExerciseId != null ? targets[activeExerciseId] : undefined) ?? activeDefaultTargets;
  const activeTarget: TargetCode = activeTargets[0] ?? activeDefaultTarget;

  const groups = useMemo<LGroup[]>(() => {
    const list: LGroup[] = [];
    const byKey = new Map<string, LGroup>();
    const seen = new Set<string>();
    // §17.2 카드 = block_key가 같은 세트. 키가 없는 세트(옛 대기 세트)는 서버와 같은 규칙으로
    // 놓는다: 맨 아래 카드가 같은 종목이면 거기에 잇고, 아니면 새 카드.
    const groupFor = (
      blockKey: string | null | undefined,
      exId: number,
      name?: string,
      defaultTarget?: TargetCode,
      defaultExtra?: TargetCode[],
    ) => {
      let key = blockKey;
      if (!key) {
        const tail = list[list.length - 1];
        key = tail && tail.exercise_id === exId ? tail.key : `local-${exId}-${list.length}`;
      }
      let g = byKey.get(key);
      if (!g) {
        const ex = exMap.get(exId);
        g = {
          key,
          exercise_id: exId,
          name_ko: name ?? ex?.name_ko ?? `종목 ${exId}`,
          default_target: defaultTarget ?? ex?.default_target ?? "",
          default_extra: defaultExtra ?? ex?.extra_default_targets ?? [],
          sets: [],
        };
        byKey.set(key, g);
        list.push(g);
      }
      return g;
    };

    if (!boundary && serverSession) {
      for (const g of serverSession.exercises) {
        const lg = groupFor(
          g.block_key, g.exercise_id, g.name_ko, g.default_target, g.extra_default_targets,
        );
        for (const s of g.sets) {
          if (s.client_id) seen.add(s.client_id);
          const pr = s.client_id ? prFlagsRef.current.get(s.client_id) : undefined;
          lg.sets.push({
            key: `srv-${s.id}`,
            id: s.id,
            client_id: s.client_id,
            weight_kg: s.weight_kg,
            reps: s.reps,
            is_warmup: s.is_warmup,
            volume_kg: s.volume_kg,
            target: s.target,
            extra_targets: s.extra_targets ?? [],
            technique: s.technique ?? null,
            machine_id: s.machine_id ?? null,
            machine_name: s.machine_name ?? null,
            is_one_arm: s.is_one_arm ?? false,
            created_ms: parseTs(s.created_at),
            pending: false,
            prW: pr?.w ?? false,
            prE: pr?.e ?? false,
          });
        }
      }
    }

    for (const s of savedSets) {
      if (s.client_id && seen.has(s.client_id)) continue;
      if (boundary && !(s.client_id != null && postBoundaryIdsRef.current.has(s.client_id))) continue;
      if (!boundary && serverSession && s.session_id !== serverSession.id) continue;
      if (s.client_id) seen.add(s.client_id);
      groupFor(s.block_key, s.exercise_id).sets.push({
        key: s.client_id ?? `srv-${s.id}`,
        id: s.id,
        client_id: s.client_id,
        weight_kg: s.weight_kg,
        reps: s.reps,
        is_warmup: s.is_warmup,
        volume_kg: s.volume_kg,
        target: s.target,
        extra_targets: s.extra_targets ?? [],
        technique: s.technique ?? null,
        machine_id: s.machine_id ?? null,
        machine_name: s.machine_name ?? null,
        is_one_arm: s.is_one_arm ?? false,
        created_ms: parseTs(s.created_at),
        pending: false,
        prW: s.is_weight_pr,
        prE: s.is_e1rm_pr,
      });
    }

    // 날짜와 무관하게 전부 표기 (§5.4-3) — 03:00 경계를 넘긴 대기 세트도 보여야 한다
    for (const o of outbox) {
      if (seen.has(o.client_id)) continue;
      if (boundary && !postBoundaryIdsRef.current.has(o.client_id)) continue;
      seen.add(o.client_id);
      const g = groupFor(o.block_key, o.exercise_id);
      g.sets.push({
        key: o.client_id,
        id: null,
        client_id: o.client_id,
        weight_kg: o.weight_kg,
        reps: o.reps,
        is_warmup: o.is_warmup,
        volume_kg: null,
        target: o.target ?? g.default_target,
        // §19 추가 타겟을 안 정한 대기 세트는 서버 규칙대로: 대표가 종목 기본이면 종목의 추가 기본 타겟
        extra_targets:
          o.extra_targets ?? (o.target == null || o.target === g.default_target ? g.default_extra : []),
        technique: o.technique ?? null,
        machine_id: o.machine_id ?? null,
        machine_name: o.machine_name ?? null,
        is_one_arm: o.is_one_arm ?? false,
        created_ms: parseTs(o.queued_at),
        pending: true,
        prW: false,
        prE: false,
      });
    }
    return list;
  }, [boundary, serverSession, savedSets, outbox, exMap]);

  const allSets = useMemo(() => groups.flatMap((g) => g.sets), [groups]);
  const hasSets = allSets.length > 0;

  const totalVolume = useMemo(
    () =>
      groups.reduce(
        (sum, g) =>
          sum +
          g.sets.reduce(
            (s2, s) =>
              s.is_warmup
                ? s2
                : s2 + (s.volume_kg ?? estVolume(g.exercise_id, s.weight_kg, s.reps, s.is_one_arm)),
            0,
          ),
        0,
      ),
    [groups, estVolume],
  );

  const elapsedMin = useMemo(() => {
    if (allSets.length < 2) return 0;
    const times = allSets.map((s) => s.created_ms);
    return Math.floor((Math.max(...times) - Math.min(...times)) / 60_000);
  }, [allSets]);

  // 진행 중인 카드 — 아직 세트가 없는 새 카드면 null (빈 카드를 맨 아래에 따로 그린다)
  const activeGroup =
    activeExerciseId != null && activeBlockKey != null
      ? (groups.find((g) => g.key === activeBlockKey && g.exercise_id === activeExerciseId) ?? null)
      : null;

  // §15.3 카드의 머신 = 이 세션에서 직접 고른 값 → 이 카드 마지막 세트의 머신 → 지난번에 쓴 머신.
  // 직접 고른 값은 null(머신 없음)도 유효하다. 다음 세트는 이 머신으로 저장된다.
  const cardMachine = useCallback(
    (exId: number, sets: LSet[]): MachineRef | null => {
      const chosen = machines[exId];
      if (chosen !== undefined) return chosen;
      const last = sets[sets.length - 1];
      if (last) return machineRefOf(last.machine_id, last.machine_name);
      const ex = exMap.get(exId);
      return machineRefOf(ex?.last_machine_id, ex?.last_machine_name);
    },
    [machines, exMap],
  );
  const activeMachine =
    activeExerciseId != null ? cardMachine(activeExerciseId, activeGroup?.sets ?? []) : null;
  const activeMachineId = activeMachine?.id ?? null;
  const activeRegion = activeDefaultTarget ? regionOf(activeDefaultTarget) : null;

  // "지난번"은 지금 기록 중인 세션을 빼고 찾는다 — 오늘 저장한 세트가 지난 기록으로 보이지 않게.
  // (새 세션 시작 직후에는 같은 날의 앞 세션이 지난 기록이 된다.) 조회 키에는 넣지 않고 요청할 때의
  // 값을 쓴다: 세션이 정해지면 아래 effect가 다시 받게 하고, 그동안은 받아 둔 값을 그대로 보여 준다.
  const currentSessionId = boundary
    ? null
    : (serverSession?.id ?? savedSets[savedSets.length - 1]?.session_id ?? null);
  const currentSessionIdRef = useRef<number | null>(null);
  currentSessionIdRef.current = currentSessionId;
  useEffect(() => {
    void queryClient.invalidateQueries({ queryKey: ["last-record"] });
  }, [currentSessionId, queryClient]);

  // §15.3 지난 기록은 카드의 머신 범위로 본다 (머신이 다르면 걸리는 무게가 다르다).
  // 그 범위에 기록이 없으면 머신과 무관한 지난 기록을 참고로 보여 준다 — 어느 머신 기록인지 밝혀서.
  const lastRecordQuery = useQuery({
    queryKey: ["last-record", activeExerciseId, activeMachineId ?? "none"],
    queryFn: () =>
      fetchLastRecord(activeExerciseId as number, activeMachineId, currentSessionIdRef.current),
    enabled: activeExerciseId != null,
  });
  const scopedMissing = lastRecordQuery.isSuccess && lastRecordQuery.data == null;
  const anyRecordQuery = useQuery({
    queryKey: ["last-record", activeExerciseId, "any"],
    queryFn: () => fetchLastRecord(activeExerciseId as number, undefined, currentSessionIdRef.current),
    enabled: activeExerciseId != null && scopedMissing,
  });
  const lastRecord = lastRecordQuery.data ?? (scopedMissing ? (anyRecordQuery.data ?? null) : null);
  const lastRecordFromOtherScope = scopedMissing && lastRecord != null;
  const lastRecordLoading =
    lastRecordQuery.isLoading || (scopedMissing && anyRecordQuery.isLoading);
  // 프리필 판정 가능 시점: 범위 조회가 끝났고, 대체 조회가 필요했다면 그것도 끝남(실패 포함)
  const lastRecordSettled =
    lastRecordQuery.isSuccess && (!scopedMissing || anyRecordQuery.isSuccess || anyRecordQuery.isError);

  useEffect(() => {
    if (activeExerciseId == null || awaitLastRecordRef.current !== activeExerciseId) return;
    if (!lastRecordSettled) return;
    awaitLastRecordRef.current = null;
    if (lastRecord && lastRecord.sets.length > 0) {
      const last = lastRecord.sets[lastRecord.sets.length - 1];
      setStepper({
        weight_kg: last.weight_kg,
        reps: last.reps,
        // §17.1 양팔/한팔도 지난번 값으로 — 이 카드에서 직접 골랐으면 그대로 둔다
        ...(armTouchedRef.current ? {} : { is_one_arm: last.is_one_arm ?? false }),
      });
    }
  }, [activeExerciseId, lastRecordSettled, lastRecord, setStepper]);

  // 스테퍼를 직접 만짐 — 늦게 도착한 지난 기록이나 머신 변경이 값을 덮어쓰지 않게 한다
  const touchStepper = () => {
    awaitLastRecordRef.current = null;
    stepperTouchedRef.current = true;
  };

  // PATCH 응답을 로컬 두 소스(savedSets·serverSession)에 반영 — 편집 종료와 분리 (타겟·머신 일괄 적용에서도 사용)
  const mergeUpdatedSet = useCallback((updated: WorkoutSet) => {
    // PR 여부는 수정으로 바뀔 수 있다(중량·머신 범위) — 응답 값이 정본
    if (updated.client_id) {
      prFlagsRef.current.set(updated.client_id, { w: updated.is_weight_pr, e: updated.is_e1rm_pr });
    }
    setSavedSets((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
    setServerSession((prev) =>
      prev
        ? {
            ...prev,
            exercises: prev.exercises.map((g) => ({
              ...g,
              sets: g.sets.map((x) =>
                x.id === updated.id
                  ? {
                      ...x,
                      weight_kg: updated.weight_kg,
                      reps: updated.reps,
                      is_warmup: updated.is_warmup,
                      volume_kg: updated.volume_kg,
                      target: updated.target,
                      target_ko: updated.target_ko,
                      extra_targets: updated.extra_targets,
                      extra_targets_ko: updated.extra_targets_ko,
                      technique: updated.technique,
                      machine_id: updated.machine_id,
                      machine_name: updated.machine_name,
                      is_one_arm: updated.is_one_arm,
                    }
                  : x,
              ),
            })),
          }
        : prev,
    );
  }, []);

  // 소급 적용 실행 (§10.2 타겟 · §15.3 머신 · §17.1 한팔/양팔) — 저장된 세트는 PATCH, 전송 대기(outbox) 세트는 id가 없어
  // PATCH 불가하므로 localStorage 큐의 값을 직접 갱신 (소급 완전성).
  // 설정(물어보기/항상 적용/적용 안 함) 분기와 확인 다이얼로그는 useBackfill이 담당.
  const backfill = useBackfill(async (t) => {
    setInputError(null);
    if (t.kind === "target") updateOutboxTarget(t.clientIds, t.codes);
    else if (t.kind === "machine") updateOutboxMachine(t.clientIds, t.machine);
    else updateOutboxOneArm(t.clientIds, t.oneArm);
    try {
      for (const id of t.ids) mergeUpdatedSet(await updateSet(id, backfillPatch(t)));
    } catch (e) {
      setInputError(apiErrorMessage(e));
    }
    // 종목 목록의 "지난번 머신"(선택 시트 칩·다음 기본값)을 새로 받는다
    if (t.kind === "machine") void queryClient.invalidateQueries({ queryKey: ["exercises"] });
  });

  // §15.3 카드의 머신을 정한다 (머신 칩 · 머신으로 찾기 공용): 이후 저장 세트에 적용,
  // 이미 저장된 이 세션 같은 종목 세트는 설정에 따라 소급. 스테퍼를 직접 만지지 않았다면
  // 새 머신의 지난 기록으로 다시 채운다.
  const chooseMachine = async (exerciseId: number, machine: MachineRef | null, sets: LSet[]) => {
    if (sameMachine(machine, cardMachine(exerciseId, sets))) return;
    setMachine(exerciseId, machine);
    if (!stepperTouchedRef.current) awaitLastRecordRef.current = exerciseId;
    const changed = sets.filter((s) => s.machine_id !== (machine?.id ?? null));
    await backfill.request({
      kind: "machine",
      machine,
      ids: changed.filter((s) => s.id != null).map((s) => s.id as number),
      clientIds: changed.filter((s) => s.id == null && s.client_id != null).map((s) => s.client_id as string),
    });
  };

  const selectExercise = (ex: Exercise, machine?: Machine) => {
    // 최근 사용 push는 ExercisePicker가 내부에서 수행
    setPickerOpen(false);
    setEditingKey(null);
    setInputError(null);
    // §17.2 맨 아래 카드가 같은 종목이면 그 카드에 잇고, 아니면 맨 아래에 새 카드를 만든다 —
    // 앞에서 한 종목을 뒤에서 다시 해도 앞 카드로 돌아가지 않는다
    const tail = groups[groups.length - 1];
    const g = tail && tail.exercise_id === ex.id ? tail : null;
    setActiveExercise(ex.id, g ? g.key : newBlockKey());
    stepperTouchedRef.current = false;
    armTouchedRef.current = false;
    // 프리필 ① 이 세션 같은 종목의 직전 세트 — 앞쪽 다른 카드에 있어도 쓴다 (§5.3)
    const prevCard = g ?? [...groups].reverse().find((x) => x.exercise_id === ex.id);
    const last = prevCard?.sets[prevCard.sets.length - 1];
    if (last) {
      setStepper({
        weight_kg: last.weight_kg,
        reps: last.reps,
        is_warmup: false,
        technique: null,
        is_one_arm: last.is_one_arm,
      });
      awaitLastRecordRef.current = null;
    } else {
      // 프리필 ③ 빈 값 (§5.3) — 임의 기본 중량을 넣지 않는다
      setStepper({ weight_kg: 0, reps: 8, is_warmup: false, technique: null, is_one_arm: false });
      awaitLastRecordRef.current = ex.id;
    }
    // §15.4 머신으로 찾아 들어왔으면 그 머신을 카드에 건다 (지난번 머신보다 우선)
    if (machine) void chooseMachine(ex.id, { id: machine.id, name_ko: machine.name_ko }, g?.sets ?? []);
    if (ex.bodyweight_factor > 0 && !bwPromptedRef.current) {
      if (bwQuery.isError) void bwQuery.refetch();
      setBwCheckPending(true); // 조회 완료 후 effect에서 판정 — 로딩 레이스 방지 (§5.6)
    }
  };

  useEffect(() => {
    if (!bwCheckPending || !bwQuery.isSuccess) return;
    setBwCheckPending(false);
    if (bwQuery.data.length === 0 && !bwPromptedRef.current) {
      bwPromptedRef.current = true;
      setBwModalOpen(true);
    }
  }, [bwCheckPending, bwQuery.isSuccess, bwQuery.data]);

  const openGroup = (g: LGroup) => {
    setEditingKey(null);
    setInputError(null);
    setActiveExercise(g.exercise_id, g.key);
    pushRecent(g.exercise_id);
    awaitLastRecordRef.current = null;
    stepperTouchedRef.current = false;
    armTouchedRef.current = false;
    const last = g.sets[g.sets.length - 1];
    if (last) {
      setStepper({
        weight_kg: last.weight_kg,
        reps: last.reps,
        is_warmup: false,
        technique: null,
        is_one_arm: last.is_one_arm,
      });
    }
  };

  const completeSet = async () => {
    if (activeExerciseId == null) return;
    const { weight_kg, reps, is_warmup, technique, is_one_arm } = stepper;
    const err = validateSetInput(weight_kg, reps);
    if (err) {
      setInputError(err);
      return;
    }
    setInputError(null);
    awaitLastRecordRef.current = null;
    const isNewSession = needNewSessionRef.current;
    needNewSessionRef.current = false;
    // §10.2 carry-over 금지 — 03:00 경계를 넘겨 날짜가 바뀌었으면 새 세션이므로
    // 이전 날짜에 고른 카드 타겟·머신을 폐기한다 (타겟은 종목 기본으로, 머신은 이 카드의 현재 값 그대로)
    const machine = activeMachine;
    const st = useAppStore.getState();
    if (st.stickyDate != null && st.stickyDate !== todayStr()) st.clearSticky();
    // §19 이 카드에서 고른 타겟 묶음 (없으면 종목 기본 — 서버가 채운다)
    const stickyTargets = useAppStore.getState().targets[activeExerciseId];
    const before = new Set(getOutbox().map((i) => i.client_id));
    const promise = saveSet({
      date: todayStr(),
      exercise_id: activeExerciseId,
      weight_kg,
      reps,
      is_warmup,
      technique,
      new_session: isNewSession || undefined,
      // §10.2 카드 sticky 타겟 — 미지정이면 필드 자체를 생략 (종목 기본 타겟 묶음, §19)
      ...(stickyTargets ? targetFields(stickyTargets) : {}),
      // §15.1 카드의 머신 (없으면 null = 머신 없음)
      machine,
      // §17.1 한팔 세트 — 고를 수 있는 종목에서만 보낸다
      is_one_arm: activeCanOneArm && is_one_arm,
      // §17.2 이 세트가 들어갈 카드
      block_key: activeBlockKey ?? undefined,
    });
    const mine = getOutbox().find((i) => !before.has(i.client_id));
    if (mine && boundaryRef.current) postBoundaryIdsRef.current.add(mine.client_id);
    startRest();
    try {
      const saved = await promise;
      if (saved) {
        if (saved.client_id) {
          prFlagsRef.current.set(saved.client_id, { w: saved.is_weight_pr, e: saved.is_e1rm_pr });
        }
        if (isNewSession) newSessionIdRef.current = saved.session_id;
        setSavedSets((prev) => [...prev, saved]);
        if (isNewSession) void refreshSession();
        // 이 종목의 "지난번 머신"이 바뀌었으면 종목 목록을 새로 받는다 (선택 시트 칩·다음 기본값)
        if (saved.machine_id !== (exMap.get(saved.exercise_id)?.last_machine_id ?? null)) {
          void queryClient.invalidateQueries({ queryKey: ["exercises"] });
        }
      }
    } catch (e) {
      if (isNewSession) needNewSessionRef.current = true;
      setInputError(apiErrorMessage(e));
    }
  };

  const finishSession = () => {
    endSession();
    setEditingKey(null);
    setInputError(null);
  };

  const startNewSession = () => {
    endSession();
    setEditingKey(null);
    setInputError(null);
    needNewSessionRef.current = true;
    postBoundaryIdsRef.current = new Set();
    newSessionIdRef.current = null;
    boundaryRef.current = true;
    setBoundary(true);
  };

  const applySetUpdate = (updated: WorkoutSet) => {
    mergeUpdatedSet(updated);
    setEditingKey(null);
    void queryClient.invalidateQueries({ queryKey: ["exercises"] }); // 머신이 바뀌었을 수 있다
  };

  // §10.2 타겟 선택 (카드 단위 sticky): 이후 저장 세트에 자동 적용.
  // 이미 저장된 이 세션 같은 종목 세트는 설정에 따라 소급 (backfill.request).
  // §19: codes는 타겟 묶음(1~3개, 대표가 맨 앞).
  const applyTarget = async (codes: TargetCode[]) => {
    setTargetSheetOpen(false);
    if (activeExerciseId == null || codes.length === 0) return;
    if (sameTargets(codes, activeTargets)) return;
    setTarget(activeExerciseId, sameTargets(codes, activeDefaultTargets) ? null : codes);
    const changed = (activeGroup?.sets ?? []).filter(
      (s) => !sameTargets(targetList(s.target, s.extra_targets), codes),
    );
    await backfill.request({
      kind: "target",
      codes,
      ids: changed.filter((s) => s.id != null).map((s) => s.id as number),
      clientIds: changed.filter((s) => s.id == null && s.client_id != null).map((s) => s.client_id as string),
    });
  };

  // §17.1 양팔/한팔 (카드 단위 sticky): 이후 저장 세트에 적용.
  // 이 카드에 이미 저장된 세트는 설정에 따라 소급 (backfill.request).
  const applyOneArm = async (oneArm: boolean) => {
    if (oneArm === stepper.is_one_arm) return;
    armTouchedRef.current = true;
    setStepper({ is_one_arm: oneArm });
    const changed = (activeGroup?.sets ?? []).filter((s) => s.is_one_arm !== oneArm);
    await backfill.request({
      kind: "one_arm",
      oneArm,
      ids: changed.filter((s) => s.id != null).map((s) => s.id as number),
      clientIds: changed.filter((s) => s.id == null && s.client_id != null).map((s) => s.client_id as string),
    });
  };

  const applyMachine = async (machine: MachineRef | null) => {
    setMachineSheetOpen(false);
    if (activeExerciseId == null) return;
    await chooseMachine(activeExerciseId, machine, activeGroup?.sets ?? []);
  };

  const applySetDelete = (id: number) => {
    setSavedSets((prev) => prev.filter((s) => s.id !== id));
    setServerSession((prev) =>
      prev
        ? {
            ...prev,
            exercises: prev.exercises
              .map((g) => ({ ...g, sets: g.sets.filter((x) => x.id !== id) }))
              .filter((g) => g.sets.length > 0),
          }
        : prev,
    );
    setEditingKey(null);
  };

  const renderSetRow = (g: LGroup, s: LSet, i: number) => {
    if (editingKey === s.key && s.id != null) {
      return (
        <li key={s.key}>
          <SetEditor
            set={s}
            defaultTarget={g.default_target}
            defaultExtra={g.default_extra}
            region={activeRegion}
            canOneArm={canChooseArm(exMap.get(g.exercise_id)?.load_multiplier)}
            assisted={exMap.get(g.exercise_id)?.is_assisted ?? false}
            weightStep={weightStep}
            onSaved={applySetUpdate}
            onDeleted={() => applySetDelete(s.id as number)}
            onCancel={() => setEditingKey(null)}
          />
        </li>
      );
    }
    return (
      <li key={s.key}>
        <button
          type="button"
          disabled={s.pending}
          onClick={() => {
            if (s.id != null) setEditingKey(s.key);
          }}
          className={`flex min-h-11 w-full items-center gap-2.5 rounded-row bg-well px-3 py-2 text-left dark:bg-surface-sunken ${
            s.pending ? "opacity-60" : "active:brightness-[0.97] dark:active:brightness-110"
          }`}
        >
          {/* 세트 번호: 라이트 = 원형 accent 체크뱃지 / 다크 = muted 숫자 */}
          <span className="flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full bg-accent text-[10px] font-bold text-on-accent dark:hidden">
            ✓
          </span>
          <span className="hidden w-4 shrink-0 text-center font-numeric text-xs text-muted dark:inline">
            {i + 1}
          </span>
          <span
            className={`shrink-0 font-numeric text-[15px] font-semibold ${s.is_warmup ? "text-muted" : "text-text"}`}
          >
            {fmtWeight(s.weight_kg)} × {s.reps}
          </span>
          {s.is_warmup ? (
            <span className="shrink-0 rounded-tag bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted">
              웜업
            </span>
          ) : null}
          <TechniqueBadge technique={s.technique} />
          <OneArmBadge on={s.is_one_arm} />
          {/* §10.2 종목 기본과 다른 타겟만 뱃지 — 기본이면 노이즈 없음 */}
          {!sameTargets(targetList(s.target, s.extra_targets), targetList(g.default_target, g.default_extra)) ? (
            <span className="shrink-0 rounded-tag bg-accent-glow px-1.5 py-0.5 text-[10px] font-semibold text-accent">
              {targetsLabel(nameOf, targetList(s.target, s.extra_targets))}
            </span>
          ) : null}
          {/* §15.1 카드의 머신과 다른 세트만 뱃지 — 같으면 카드 머신 칩이 대신 말한다 */}
          {s.machine_id !== activeMachineId ? (
            <span className="min-w-0 truncate rounded-tag bg-surface-2 px-1.5 py-0.5 text-[10px] font-semibold text-muted">
              {machineBadgeLabel(s.machine_name)}
            </span>
          ) : null}
          {s.prW || s.prE ? (
            <span className="shrink-0 rounded-tag bg-pr px-1.5 py-0.5 text-[9px] font-extrabold text-on-pr transition-opacity duration-500 starting:opacity-0 dark:text-[10px] dark:font-bold">
              PR
            </span>
          ) : null}
          <span className="ml-auto flex shrink-0 items-center font-numeric text-xs text-muted">
            {s.pending ? (
              <Spinner size="sm" />
            ) : s.volume_kg != null ? (
              <>
                {fmtInt(s.volume_kg)}
                <span className="dark:hidden">&nbsp;kg</span>
              </>
            ) : null}
          </span>
        </button>
      </li>
    );
  };

  const renderCollapsedCard = (g: LGroup) => {
    const machine = cardMachine(g.exercise_id, g.sets);
    return (
      <Card key={g.key} variant="sunken" onClick={() => openGroup(g)}>
        <div className="flex items-center justify-between gap-2">
          <h2 className="truncate font-semibold">{g.name_ko}</h2>
          <span className="flex shrink-0 items-center gap-2">
            {g.sets.some((s) => s.pending) ? <Spinner size="sm" /> : null}
            {/* 다크: "4 SETS" / 라이트: "✓ 4" */}
            <span className="hidden font-numeric text-xs font-medium tracking-widest text-muted uppercase dark:inline">
              {g.sets.length} SETS
            </span>
            <span className="text-sm font-bold text-accent dark:hidden">✓ {g.sets.length}</span>
          </span>
        </div>
        {machine ? <p className="mt-0.5 truncate text-[11px] text-faint">{machine.name_ko}</p> : null}
        <p className="mt-1 truncate font-numeric text-sm text-muted">
          {g.sets.map((s) => setLabel(s.weight_kg, s.reps, s.is_warmup)).join(" · ")}
        </p>
      </Card>
    );
  };

  const nudgeWeight = (delta: number) => {
    touchStepper();
    setStepper({
      weight_kg: Math.min(500, Math.max(0, Math.round((stepper.weight_kg + delta) * 100) / 100)),
    });
  };

  // ±증분 퀵칩 (다크: surface 사각칩 muted / 라이트: accent 8% tint 필칩)
  const quickChipCls =
    "min-h-8 flex-1 rounded-chip bg-accent-glow px-2 font-numeric text-[11px] font-semibold text-accent " +
    "active:brightness-95 dark:bg-surface dark:font-medium dark:text-muted dark:active:brightness-125";

  const renderActiveCard = (g: LGroup | null) => {
    const lr = lastRecord;
    const nextSetNo = (g?.sets.length ?? 0) + 1;
    const restTargetMs = restTargetSeconds * 1000;
    const restElapsedMs = restStartedAt != null ? Math.max(0, now - restStartedAt) : 0;
    const restOver = restStartedAt != null && restElapsedMs >= restTargetMs;
    const restPct = restStartedAt != null ? Math.min(100, (restElapsedMs / restTargetMs) * 100) : 0;
    return (
      <Card
        key={`active-${activeBlockKey ?? activeExerciseId}`}
        variant="live"
        className="flex flex-col gap-3"
      >
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <h2 className="truncate text-base font-extrabold dark:text-[17px] dark:font-bold">
              {activeExercise?.name_ko ?? g?.name_ko ?? ""}
            </h2>
            {/* §10.2 타겟 칩 — 종목 기본이 미리 선택, 탭 → 3단계 부위 시트 */}
            {activeTarget ? (
              <TargetChipButton
                value={activeTarget}
                extra={activeTargets.slice(1)}
                defaultCode={activeDefaultTarget}
                defaultExtra={activeDefaultTargets.slice(1)}
                onClick={() => setTargetSheetOpen(true)}
              />
            ) : null}
            {/* 진행중 표시: 라이트 = accent 필 뱃지 / 다크 = 오렌지 글로우 도트 */}
            <span className="shrink-0 rounded-tag bg-accent px-2.5 py-1 text-[10px] font-bold text-on-accent dark:hidden">
              진행중
            </span>
            <span
              className="hidden h-2 w-2 shrink-0 rounded-full bg-accent shadow-[0_0_8px_var(--color-accent)] dark:block"
              aria-hidden="true"
            />
          </div>
          {/* §15.3 머신 칩 — 지난번에 쓴 머신이 미리 선택, 탭 → 내 머신 시트 */}
          <div className="flex min-w-0">
            <MachineChipButton value={activeMachine} onClick={() => setMachineSheetOpen(true)} />
          </div>
        </div>
        {g && g.sets.length > 0 ? (
          <ul className="flex flex-col gap-2">{g.sets.map((s, i) => renderSetRow(g, s, i))}</ul>
        ) : null}
        {lastRecordLoading ? (
          <p className="px-1 text-[10px] text-faint">지난 기록 불러오는 중…</p>
        ) : lr && lr.sets.length > 0 ? (
          <p className="px-1 text-[10px] text-faint">
            {lastRecordFromOtherScope
              ? `${activeMachine ? "이 머신으로는 첫 기록 · " : ""}지난번(${machineBadgeLabel(lr.machine_name)}) `
              : "지난번 "}
            {formatShortDate(lr.session_date)} —{" "}
            {lr.sets.map((s) => setLabel(s.weight_kg, s.reps, s.is_warmup)).join(" · ")}
          </p>
        ) : null}
        <div className="flex items-start gap-3">
          {/* 중량 웰(flex 1.4): 스테퍼 + 퀵칩이 같은 웰 안에 보이도록 동일 bg로 감쌈 */}
          <div className="flex min-w-0 flex-[1.4] flex-col rounded-well bg-well">
            <Stepper
              label={activeAssisted ? (isDark ? "보조 KG" : "보조 kg") : isDark ? "KG" : "중량 kg"}
              value={stepper.weight_kg}
              step={weightStep}
              onChange={(v) => {
                touchStepper();
                setStepper({ weight_kg: v });
              }}
              min={0}
              max={500}
              className="w-full"
            />
            <div className="flex items-center justify-center gap-1.5 px-2.5 pb-2.5">
              <button type="button" className={quickChipCls} onClick={() => nudgeWeight(-weightStep)}>
                −{weightStep}
              </button>
              <button type="button" className={quickChipCls} onClick={() => nudgeWeight(weightStep)}>
                +{weightStep}
              </button>
            </div>
          </div>
          <Stepper
            label={isDark ? "REPS" : "횟수"}
            value={stepper.reps}
            step={1}
            onChange={(v) => {
              touchStepper();
              setStepper({ reps: Math.round(v) });
            }}
            min={1}
            max={100}
            inputMode="numeric"
            className="min-w-0 flex-1"
          />
        </div>
        {/* §18 보조 머신 종목 — 적는 중량이 보조 중량임을 알린다 */}
        {activeAssisted ? (
          <p className="px-1 text-[11px] text-muted">
            {latestBw > 0
              ? `보조 머신 — 볼륨은 (체중 ${fmtWeight(latestBw)}kg − 보조 중량) × 횟수`
              : "보조 머신 — 체중을 기록해야 볼륨이 계산됩니다 (체중 − 보조 중량)"}
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <WarmupToggle
            on={stepper.is_warmup}
            onToggle={() => setStepper({ is_warmup: !stepper.is_warmup })}
          />
          <TechniqueChip value={stepper.technique} onChange={(t) => setStepper({ technique: t })} />
          {/* §17.1 양팔/한팔 — 덤벨 한 개 무게를 적는 종목(중량 배수 > 1)에만 */}
          {activeCanOneArm ? (
            <ArmChip oneArm={stepper.is_one_arm} onChange={(v) => void applyOneArm(v)} />
          ) : null}
          {inputError ? <p className="min-w-0 text-sm text-danger">{inputError}</p> : null}
        </div>
        <Button size="lg" full onClick={() => void completeSet()}>
          <span className="dark:hidden">✓ 세트 완료 ({nextSetNo})</span>
          <span className="hidden dark:inline">세트 완료 · {nextSetNo}</span>
        </Button>
        {restStartedAt != null ? (
          <div>
            <div className="flex items-baseline justify-between">
              <span className="text-xs font-semibold text-muted dark:hidden">휴식</span>
              <span className="hidden font-numeric text-[11px] font-semibold tracking-[2px] text-muted dark:inline">
                REST
              </span>
              <span className="font-numeric text-sm font-semibold">
                <span className={restOver ? "text-accent" : "text-text"}>
                  {fmtClock(restElapsedMs)}
                </span>
                <span className="font-normal text-faint"> / {fmtClock(restTargetMs)}</span>
              </span>
            </div>
            <div className="mt-1.5 h-1 overflow-hidden rounded-[2px] bg-track dark:h-[3px]">
              <div
                className="h-full rounded-[2px] bg-accent transition-[width] duration-1000 ease-linear"
                style={{ width: `${restPct}%` }}
              />
            </div>
          </div>
        ) : null}
      </Card>
    );
  };

  const regionLabel = !boundary ? (serverSession?.region_label ?? null) : null;

  return (
    <main className="mx-auto max-w-[720px] px-[18px] py-4">
      <header className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="flex items-center gap-2">
            {/* 다크: 요일 태그 + "07.21 · 가슴" / 라이트: "7월 21일 (화) · 가슴" */}
            <span className="hidden shrink-0 rounded-tag bg-accent px-1.5 py-0.5 font-numeric text-[11px] font-semibold tracking-[2px] text-on-accent dark:inline-block">
              {weekdayEn(today)}
            </span>
            <span className="hidden truncate font-numeric text-xs tracking-[2px] text-muted dark:inline">
              {headerDateIron(today)}
              {regionLabel ? ` · ${regionLabel}` : ""}
            </span>
            <span className="truncate text-xs font-semibold text-muted dark:hidden">
              {headerDateFresh(today)}
              {regionLabel ? ` · ${regionLabel}` : ""}
            </span>
          </h1>
          <p className="mt-1 flex items-baseline gap-1">
            <span className="font-numeric text-[40px] leading-none font-bold tracking-[-1px] dark:text-[48px] dark:tracking-normal">
              {fmtInt(totalVolume)}
            </span>
            <span className="text-sm font-semibold text-muted dark:text-[15px] dark:uppercase">
              kg
            </span>
          </p>
          <p className="mt-1.5 text-xs tracking-wide text-muted">
            총 볼륨{elapsedMin > 0 ? ` · ${elapsedMin}분` : ""} · 세트 {allSets.length}
          </p>
        </div>
        {hasSets ? (
          <button
            type="button"
            onClick={finishSession}
            className="touch-target shrink-0 rounded-field bg-hero px-4 text-xs font-bold text-hero-text active:brightness-110 dark:font-semibold"
          >
            완료
          </button>
        ) : null}
      </header>

      <div className="flex flex-col gap-3">
        <FlushFailuresBanner exercises={exercises} />
        {boundary && !hasSets ? (
          <p className="text-center text-xs text-muted">새 세션 — 첫 세트를 저장하면 시작됩니다</p>
        ) : null}
        {groups.length === 0 && activeExerciseId == null ? (
          <Card className="py-10 text-center text-muted">
            <p>오늘 기록이 없습니다.</p>
            <p className="mt-1 text-sm">아래에서 종목을 추가해 첫 세트를 기록하세요.</p>
          </Card>
        ) : null}
        {groups.map((g) =>
          activeGroup != null && g.key === activeGroup.key ? renderActiveCard(g) : renderCollapsedCard(g),
        )}
        {activeExerciseId != null && !activeGroup ? renderActiveCard(null) : null}
        <DashedAddButton onClick={() => setPickerOpen(true)}>＋ 종목 추가</DashedAddButton>
        {hasSets ? (
          <Button variant="ghost" full onClick={startNewSession}>
            새 세션 시작
          </Button>
        ) : null}
      </div>

      <ExercisePicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        exercises={exercises}
        onSelect={selectExercise}
      />
      {/* §10.2 타겟 부위 선택 시트 — 카드 단위 sticky */}
      <TargetSheet
        open={targetSheetOpen}
        values={activeTargets}
        defaultCodes={activeDefaultTargets}
        description="선택하면 이 종목의 이후 세트에 자동 적용됩니다. 새 세션은 항상 종목 기본 타겟에서 시작합니다."
        onClose={() => setTargetSheetOpen(false)}
        onConfirm={(codes) => void applyTarget(codes)}
      />
      {/* §15.3 머신 선택 시트 — 카드 단위, 다음 세션에도 지난번 머신이 기본값 */}
      <MachineSheet
        open={machineSheetOpen}
        value={activeMachine}
        region={activeRegion}
        description="선택하면 이 종목의 이후 세트에 적용되고, 다음에 이 종목을 열 때도 선택돼 있습니다. PR과 지난 기록은 머신별로 따로 봅니다."
        onClose={() => setMachineSheetOpen(false)}
        onSelect={(m) => void applyMachine(m)}
      />
      {/* 소급 적용 확인 (타겟·머신·한팔) — 설정 "물어보기"일 때만 열린다 */}
      <BackfillModal
        prompt={backfill.prompt}
        onResolve={(apply, remember) => void backfill.resolve(apply, remember)}
        onClose={backfill.dismiss}
      />
      <BodyweightModal
        open={bwModalOpen}
        onClose={() => setBwModalOpen(false)}
        onSaved={() => {
          void queryClient.invalidateQueries({ queryKey: ["bodyweight"] });
          setBwModalOpen(false);
        }}
      />
    </main>
  );
}
