"""§18 보조 머신 종목(exercise.is_assisted) — 어시스티드 딥스·풀업.

입력 중량은 머신이 덜어 주는 무게다. 볼륨은 (체중 계수 × 체중 − 보조 중량) × 횟수,
중량 PR·추정 1RM에서는 뺀다(보조 중량이 클수록 쉬운 것).
"""

from helpers import post_set, seed_exercise_id

DAY = "2026-11-10"
LATER = "2026-11-20"


def _ok(res):
    assert res.status_code in (200, 201), res.text
    return res.json()


def _bodyweight(client, date: str, kg: float) -> None:
    _ok(client.post("/api/bodyweight", json={"date": date, "weight_kg": kg}))


def test_seed_marks_assisted_exercises(auth_client):
    by_name = {e["name_ko"]: e for e in _ok(auth_client.get("/api/exercises"))}
    for name in ("어시스티드 딥스", "어시스티드 풀업"):
        assert (by_name[name]["is_assisted"], by_name[name]["bodyweight_factor"]) == (True, 1.0), name
    assert "서포트 딥스 머신" in by_name["어시스티드 딥스"]["aliases"].split(",")
    # 앉아서 하는 머신 딥스·맨몸 딥스·중량 딥스는 보조 머신이 아니다
    for name in ("머신 딥스", "딥스", "웨이티드 딥스", "풀업"):
        assert by_name[name]["is_assisted"] is False, name


def test_assisted_volume_is_bodyweight_minus_assist(auth_client):
    _bodyweight(auth_client, "2026-07-21", 72)
    dips = seed_exercise_id("어시스티드 딥스")
    a = _ok(post_set(auth_client, date=DAY, exercise_id=dips, weight_kg=20, reps=10))
    b = _ok(post_set(auth_client, date=DAY, exercise_id=dips, weight_kg=30, reps=8))
    assert a["volume_kg"] == (72 - 20) * 10
    assert b["volume_kg"] == (72 - 30) * 8

    detail = _ok(auth_client.get(f"/api/sessions/{a['session_id']}"))
    assert detail["total_volume"] == 520 + 336
    (group,) = detail["exercises"]
    assert group["is_assisted"] is True
    # 화면에는 입력한 보조 중량이 그대로 보인다
    assert [s["weight_kg"] for s in group["sets"]] == [20, 30]


def test_assisted_volume_floor_and_missing_bodyweight(auth_client):
    dips = seed_exercise_id("어시스티드 딥스")
    # 체중 기록이 없으면 뺄 체중이 없어 0
    none = _ok(post_set(auth_client, date=DAY, exercise_id=dips, weight_kg=20, reps=10))
    assert none["volume_kg"] == 0
    _bodyweight(auth_client, "2026-07-21", 72)
    again = _ok(auth_client.get(f"/api/sessions/{none['session_id']}"))
    assert again["total_volume"] == 520, "체중을 적으면 볼륨이 다시 계산된다"
    # 보조 중량이 체중보다 크면 음수가 아니라 0
    over = _ok(post_set(auth_client, date=DAY, exercise_id=dips, weight_kg=80, reps=5))
    assert over["volume_kg"] == 0


def test_seated_machine_dips_and_weighted_dips_keep_adding(auth_client):
    _bodyweight(auth_client, "2026-07-21", 72)
    seated = _ok(post_set(auth_client, date=DAY, exercise_id=seed_exercise_id("머신 딥스"), weight_kg=50, reps=10))
    weighted = _ok(post_set(auth_client, date=DAY, exercise_id=seed_exercise_id("웨이티드 딥스"), weight_kg=10, reps=5))
    assert seated["volume_kg"] == 500  # 체중과 무관
    assert weighted["volume_kg"] == (72 + 10) * 5


def test_assisted_sets_are_not_weight_prs(auth_client):
    _bodyweight(auth_client, "2026-07-21", 72)
    dips = seed_exercise_id("어시스티드 딥스")
    _ok(post_set(auth_client, date=DAY, exercise_id=dips, weight_kg=20, reps=10))
    # 보조 중량을 늘린 것(더 쉬움)이 PR로 잡히면 안 된다 — 줄인 것도 중량 PR로는 세지 않는다
    more = _ok(post_set(auth_client, date=LATER, exercise_id=dips, weight_kg=30, reps=10))
    less = _ok(post_set(auth_client, date="2026-11-25", exercise_id=dips, weight_kg=10, reps=10))
    for saved in (more, less):
        assert (saved["is_weight_pr"], saved["is_e1rm_pr"]) == (False, False)

    prs = _ok(auth_client.get("/api/stats/prs"))
    assert all(e["exercise_id"] != dips for e in prs["feed"]), prs["feed"]
    assert all(r["exercise_id"] != dips for r in prs["records"]), prs["records"]
    stats = _ok(auth_client.get(f"/api/stats/exercises/{dips}"))
    assert stats["weight_pr"] is None and stats["e1rm_pr"] is None
    assert [p["e1rm"] for p in stats["points"]] == [None, None, None]
    assert [p["volume_kg"] for p in stats["points"]] == [520, 420, 620]
    # 고급 분석은 4주 이상 기록이 있어야 열린다 — 한 달 전 세트를 하나 더 둔다
    _ok(post_set(auth_client, date="2026-10-01", exercise_id=seed_exercise_id("벤치프레스"), weight_kg=60, reps=5))
    rep_max = _ok(auth_client.get("/api/stats/advanced/rep-max", params={"exercise_id": dips}))
    assert all(c["best_weight_kg"] is None for c in rep_max["cells"]) and rep_max["rep_prs"] == []


def test_custom_exercise_can_be_assisted(auth_client):
    _bodyweight(auth_client, "2026-07-21", 70)
    bad = auth_client.post(
        "/api/exercises", json={"name_ko": "내 보조 머신", "default_target": "lats", "is_assisted": True}
    )
    assert bad.status_code == 422, bad.text  # 체중 계수 0이면 볼륨이 늘 0
    made = _ok(auth_client.post(
        "/api/exercises",
        json={"name_ko": "내 보조 머신", "default_target": "lats", "is_assisted": True, "bodyweight_factor": 1},
    ))
    assert made["is_assisted"] is True
    saved = _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=25, reps=4))
    assert saved["volume_kg"] == (70 - 25) * 4

    # 끄면 보통 체중 종목 식(체중 + 중량)으로 돌아간다
    off = _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"is_assisted": False}))
    assert off["is_assisted"] is False
    assert _ok(auth_client.get(f"/api/sessions/{saved['session_id']}"))["total_volume"] == (70 + 25) * 4
    # null은 무시, 계수를 0으로 내리면서 보조 머신으로 둘 수는 없다
    _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"is_assisted": True}))
    same = _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"is_assisted": None}))
    assert same["is_assisted"] is True
    assert auth_client.patch(
        f"/api/exercises/{made['id']}", json={"bodyweight_factor": 0}
    ).status_code == 422
