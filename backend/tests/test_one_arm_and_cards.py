"""§17 한팔 세트(is_one_arm)와 종목 카드(block_key).

- 한팔 세트는 볼륨에 종목의 중량 배수를 곱하지 않는다. 배수가 1 이하인 종목에서는 무시된다.
  PR·추정 1RM은 입력 중량 기준이라 그대로다.
- 한 세션에서 같은 종목을 다른 종목 뒤에 다시 하면 새 카드가 된다. 카드를 지정해 보내면
  그 카드에 들어간다(이전 카드에 빠뜨린 세트 보충).
"""

import csv
import io
from helpers import add_session, add_set, ex_id, post_set, seed_exercise_id

DAY = "2026-07-21"


def _ok(res):
    assert res.status_code in (200, 201), res.text
    return res.json()


def _cards(client, session_id: int) -> list[tuple[str, list[float]]]:
    """세션 상세의 카드 목록 — (종목 이름, [세트 중량…])."""
    detail = _ok(client.get(f"/api/sessions/{session_id}"))
    return [(g["name_ko"], [s["weight_kg"] for s in g["sets"]]) for g in detail["exercises"]]


# ---- 한팔 세트 (§17.1) ------------------------------------------------------


def test_one_arm_set_skips_load_multiplier(auth_client):
    curl = seed_exercise_id("덤벨 컬")  # 중량 배수 2 (덤벨 한 개 무게를 적는다)
    both = _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10))
    one = _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10, is_one_arm=True))
    assert (both["is_one_arm"], both["volume_kg"]) == (False, 100)
    assert (one["is_one_arm"], one["volume_kg"]) == (True, 50)

    detail = _ok(auth_client.get(f"/api/sessions/{one['session_id']}"))
    assert detail["total_volume"] == 150
    (group,) = detail["exercises"]
    assert group["load_multiplier"] == 2
    assert [(s["is_one_arm"], s["volume_kg"]) for s in group["sets"]] == [(False, 100), (True, 50)]


def test_one_arm_patch_toggles_volume_and_keeps_other_fields(auth_client):
    curl = seed_exercise_id("덤벨 컬")
    saved = _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10))
    one = _ok(auth_client.patch(f"/api/sets/{saved['id']}", json={"is_one_arm": True}))
    assert (one["is_one_arm"], one["volume_kg"]) == (True, 50)
    # 다른 필드만 고치면 한팔 표시는 유지된다
    heavier = _ok(auth_client.patch(f"/api/sets/{saved['id']}", json={"weight_kg": 6}))
    assert (heavier["is_one_arm"], heavier["volume_kg"]) == (True, 60)
    # 명시적 null은 무시 (NOT NULL 칸)
    same = _ok(auth_client.patch(f"/api/sets/{saved['id']}", json={"is_one_arm": None}))
    assert same["is_one_arm"] is True
    back = _ok(auth_client.patch(f"/api/sets/{saved['id']}", json={"is_one_arm": False}))
    assert (back["is_one_arm"], back["volume_kg"]) == (False, 120)


def test_one_arm_ignored_when_exercise_has_no_multiplier(auth_client):
    bench = seed_exercise_id("벤치프레스")  # 중량 배수 1
    saved = _ok(post_set(auth_client, date=DAY, exercise_id=bench, weight_kg=60, reps=10, is_one_arm=True))
    assert (saved["is_one_arm"], saved["volume_kg"]) == (False, 600)
    patched = _ok(auth_client.patch(f"/api/sets/{saved['id']}", json={"is_one_arm": True}))
    assert (patched["is_one_arm"], patched["volume_kg"]) == (False, 600)


def test_one_arm_does_not_change_pr_basis(auth_client):
    """PR·추정 1RM은 입력 중량 기준 — 한팔로 적어도 같은 중량이면 PR이 아니고, 더 무거우면 PR이다."""
    curl = seed_exercise_id("덤벨 컬")
    _ok(post_set(auth_client, date="2026-07-14", exercise_id=curl, weight_kg=10, reps=10))
    same = _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=10, reps=10, is_one_arm=True))
    assert (same["is_weight_pr"], same["is_e1rm_pr"]) == (False, False)
    heavier = _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=12, reps=10, is_one_arm=True))
    assert (heavier["is_weight_pr"], heavier["is_e1rm_pr"]) == (True, True)


def test_one_arm_in_last_record_and_csv(auth_client):
    curl = seed_exercise_id("덤벨 컬")
    _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10))
    _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10, is_one_arm=True))

    last = _ok(auth_client.get(f"/api/exercises/{curl}/last-record"))
    assert [s["is_one_arm"] for s in last["sets"]] == [False, True]

    rows = list(csv.reader(io.StringIO(auth_client.get("/api/export/csv").text.lstrip("﻿"))))
    header = rows[0]
    one_arm, volume = header.index("is_one_arm"), header.index("volume_kg")
    assert [(r[one_arm], float(r[volume])) for r in rows[1:]] == [("0", 100.0), ("1", 50.0)]


def test_one_arm_volume_reaches_stats(auth_client):
    curl = seed_exercise_id("덤벨 컬")
    _ok(post_set(auth_client, date=DAY, exercise_id=curl, weight_kg=5, reps=10, is_one_arm=True))
    points = _ok(auth_client.get(f"/api/stats/exercises/{curl}"))["points"]
    assert [p["volume_kg"] for p in points] == [50]


# ---- 종목 카드 (§17.2) ------------------------------------------------------


def test_same_exercise_later_in_session_gets_new_card(auth_client):
    """block_key를 안 보내는 클라이언트(옛 화면·옛 대기 세트): 마지막 세트가 같은 종목일 때만 잇는다."""
    pulldown, pullup = seed_exercise_id("스트레이트 암 풀다운"), seed_exercise_id("풀업")
    a1 = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=20, reps=15))
    a2 = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=25, reps=12))
    b1 = _ok(post_set(auth_client, date=DAY, exercise_id=pullup, weight_kg=0, reps=8))
    a3 = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=30, reps=10))

    assert a1["block_key"] == a2["block_key"], "이어서 한 세트는 같은 카드"
    assert len({a1["block_key"], b1["block_key"], a3["block_key"]}) == 3, "다시 하면 새 카드"
    assert _cards(auth_client, a1["session_id"]) == [
        ("스트레이트 암 풀다운", [20, 25]),
        ("풀업", [0]),
        ("스트레이트 암 풀다운", [30]),
    ]
    # 종목 수는 카드 수가 아니라 서로 다른 종목 수
    assert _ok(auth_client.get(f"/api/sessions/{a1['session_id']}"))["exercise_count"] == 2


def test_block_key_from_client_decides_the_card(auth_client):
    pulldown, pullup = seed_exercise_id("스트레이트 암 풀다운"), seed_exercise_id("풀업")
    a1 = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=20, reps=15, block_key="card-a"))
    _ok(post_set(auth_client, date=DAY, exercise_id=pullup, weight_kg=0, reps=8, block_key="card-b"))
    # 이전 카드를 눌러 세트를 보충 — 입력은 나중이지만 그 카드에 들어간다
    late = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=25, reps=12, block_key="card-a"))
    # 같은 종목을 새 카드로
    again = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=30, reps=10, block_key="card-c"))
    assert (a1["block_key"], late["block_key"], again["block_key"]) == ("card-a", "card-a", "card-c")

    detail = _ok(auth_client.get(f"/api/sessions/{a1['session_id']}"))
    assert [(g["block_key"], g["name_ko"], [s["weight_kg"] for s in g["sets"]]) for g in detail["exercises"]] == [
        ("card-a", "스트레이트 암 풀다운", [20, 25]),
        ("card-b", "풀업", [0]),
        ("card-c", "스트레이트 암 풀다운", [30]),
    ]


def test_block_key_of_another_exercise_is_not_reused(auth_client):
    """한 카드는 한 종목 — 다른 종목의 카드 키를 보내면 무시하고 서버가 카드를 정한다."""
    pulldown, pullup = seed_exercise_id("스트레이트 암 풀다운"), seed_exercise_id("풀업")
    a1 = _ok(post_set(auth_client, date=DAY, exercise_id=pulldown, weight_kg=20, reps=15, block_key="card-a"))
    b1 = _ok(post_set(auth_client, date=DAY, exercise_id=pullup, weight_kg=0, reps=8, block_key="card-a"))
    assert b1["block_key"] != "card-a"
    b2 = _ok(post_set(auth_client, date=DAY, exercise_id=pullup, weight_kg=0, reps=6, block_key="card-a"))
    assert b2["block_key"] == b1["block_key"], "마지막 세트가 같은 종목이라 그 카드에 잇는다"
    assert _cards(auth_client, a1["session_id"]) == [("스트레이트 암 풀다운", [20]), ("풀업", [0, 0])]


def test_block_key_replay_is_idempotent(auth_client):
    pulldown = seed_exercise_id("스트레이트 암 풀다운")
    payload = {
        "client_id": "card-replay", "date": DAY, "exercise_id": pulldown, "weight_kg": 20, "reps": 15,
        "block_key": "card-a",
    }
    first = auth_client.post("/api/sets", json=payload)
    replay = auth_client.post("/api/sets", json={**payload, "block_key": "card-z"})
    assert (first.status_code, replay.status_code) == (201, 200)
    assert replay.json()["id"] == first.json()["id"] and replay.json()["block_key"] == "card-a"


def test_sets_without_block_key_fall_back_to_one_card_per_exercise(auth_client, db):
    """v9 코드가 넣은 세트(block_key NULL)는 예전처럼 종목당 카드 하나로 보인다."""
    pulldown, pullup = ex_id(db, "스트레이트 암 풀다운"), ex_id(db, "풀업")
    session = add_session(db, DAY)
    add_set(db, session, pulldown, 20, 15)
    add_set(db, session, pullup, 0, 8)
    add_set(db, session, pulldown, 30, 10)
    assert _cards(auth_client, session) == [("스트레이트 암 풀다운", [20, 30]), ("풀업", [0])]
    keys = [g["block_key"] for g in _ok(auth_client.get(f"/api/sessions/{session}"))["exercises"]]
    assert len(set(keys)) == 2 and all(keys)
