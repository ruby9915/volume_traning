"""§19 세트 타겟 여러 개 — 대표 타겟 + 추가 타겟(최대 2개).

- 볼륨은 타겟 수로 똑같이 나눠 귀속한다(타겟별 합계 = 총볼륨). 세트 수는 근육마다 1세트
  (타겟 둘이 같은 근육의 세부면 그 근육에 1세트).
- 종목도 추가 기본 타겟을 가질 수 있다 — 세트에 타겟을 따로 고르지 않으면 그 묶음이 들어간다.
"""

import csv
import io

import pytest
from helpers import post_set, seed_exercise_id

DAY = "2026-11-10"


def _ok(res):
    assert res.status_code in (200, 201), res.text
    return res.json()


def _muscles(client) -> dict[str, tuple[float, int]]:
    points = _ok(client.get("/api/stats/muscles"))["points"]
    return {p["code"]: (p["volume_kg"], p["set_count"]) for p in points if p["set_count"] or p["volume_kg"]}


def test_set_with_two_targets_splits_volume_and_counts_once_per_muscle(auth_client):
    tbar = seed_exercise_id("티바 로우")  # 기본 타겟 back(등, level 2)
    saved = _ok(post_set(
        auth_client, date=DAY, exercise_id=tbar, weight_kg=30, reps=10,
        target="upper_traps", extra_targets=["mid_traps"],
    ))
    assert (saved["target"], saved["extra_targets"]) == ("upper_traps", ["mid_traps"])
    assert saved["extra_targets_ko"] == ["승모근 중부"]
    assert saved["volume_kg"] == 300, "세트 자체의 볼륨은 나누지 않는다"

    # 같은 근육(등)의 세부 둘 → 세부는 150씩·1세트씩, 근육 등은 300·1세트(두 번 세지 않는다)
    assert _muscles(auth_client) == {"back": (300, 1), "upper_traps": (150, 1), "mid_traps": (150, 1)}

    detail = _ok(auth_client.get(f"/api/sessions/{saved['session_id']}"))
    (group,) = detail["exercises"]
    assert group["sets"][0]["extra_targets"] == ["mid_traps"]
    assert (detail["total_volume"], detail["set_count"]) == (300, 1)


def test_targets_in_different_muscles_each_get_a_set_and_half_volume(auth_client):
    dead = seed_exercise_id("데드리프트")  # 기본 타겟 glutes
    saved = _ok(post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5,
        target="erector_spinae", extra_targets=["hamstrings"],
    ))
    muscles = _muscles(auth_client)
    assert muscles == {"lower_back": (250, 1), "erector_spinae": (250, 1), "hamstrings": (250, 1)}
    # 부위 라벨: 등·하체가 절반씩
    summary = _ok(auth_client.get("/api/sessions", params={"limit": 1}))[0]
    assert summary["id"] == saved["session_id"]
    assert set(summary["region_label"].split("·")) == {"등", "하체"}
    # 총볼륨·세트 수는 그대로
    assert (summary["total_volume"], summary["set_count"]) == (500, 1)


def test_three_targets_sum_back_to_total(auth_client):
    dead = seed_exercise_id("데드리프트")
    _ok(post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=1,
        target="glutes", extra_targets=["hamstrings", "erector_spinae"],
    ))
    muscles = _muscles(auth_client)
    level2 = {k: v for k, v in muscles.items() if k in ("glutes", "hamstrings", "lower_back")}
    # 응답은 소수 둘째 자리로 반올림된다(33.33 × 3)
    assert sum(v for v, _ in level2.values()) == pytest.approx(100, abs=0.02)
    assert all(v == pytest.approx(100 / 3, abs=0.01) and n == 1 for v, n in level2.values())


def test_extra_targets_validation(auth_client):
    dead = seed_exercise_id("데드리프트")
    too_many = post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5,
        target="glutes", extra_targets=["hamstrings", "erector_spinae", "lats"],
    )
    assert too_many.status_code == 422, too_many.text
    unknown = post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5, extra_targets=["nope"],
    )
    assert unknown.status_code == 422, unknown.text
    # 대표와 같은 코드·중복은 조용히 뺀다
    saved = _ok(post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5,
        target="glutes", extra_targets=["glutes", "hamstrings", "hamstrings"],
    ))
    assert saved["extra_targets"] == ["hamstrings"]


def test_patch_rules_for_targets(auth_client):
    dead = seed_exercise_id("데드리프트")
    saved = _ok(post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5,
        target="erector_spinae", extra_targets=["hamstrings"],
    ))
    sid = saved["id"]
    # 다른 칸만 고치면 타겟은 그대로
    kept = _ok(auth_client.patch(f"/api/sets/{sid}", json={"reps": 6}))
    assert (kept["target"], kept["extra_targets"]) == ("erector_spinae", ["hamstrings"])
    # 추가 타겟만 교체
    swapped = _ok(auth_client.patch(f"/api/sets/{sid}", json={"extra_targets": ["glutes", "hamstrings"]}))
    assert (swapped["target"], swapped["extra_targets"]) == ("erector_spinae", ["glutes", "hamstrings"])
    # null은 무시
    same = _ok(auth_client.patch(f"/api/sets/{sid}", json={"extra_targets": None}))
    assert same["extra_targets"] == ["glutes", "hamstrings"]
    # 대표와 추가를 함께 — 대표가 된 코드는 추가에서 빠진다
    both = _ok(auth_client.patch(
        f"/api/sets/{sid}", json={"target": "hamstrings", "extra_targets": ["hamstrings", "glutes"]}
    ))
    assert (both["target"], both["extra_targets"]) == ("hamstrings", ["glutes"])
    # target만 보내면(옛 화면) 타겟 하나로
    single = _ok(auth_client.patch(f"/api/sets/{sid}", json={"target": "lats"}))
    assert (single["target"], single["extra_targets"]) == ("lats", [])
    # 빈 배열 = 대표 하나만
    _ok(auth_client.patch(f"/api/sets/{sid}", json={"extra_targets": ["glutes"]}))
    cleared = _ok(auth_client.patch(f"/api/sets/{sid}", json={"extra_targets": []}))
    assert cleared["extra_targets"] == []
    assert auth_client.patch(f"/api/sets/{sid}", json={"extra_targets": ["a", "b", "c"]}).status_code == 422


def test_exercise_extra_default_targets(auth_client):
    made = _ok(auth_client.post("/api/exercises", json={
        "name_ko": "내 티바 로우", "default_target": "upper_traps",
        "extra_default_targets": ["mid_traps", "upper_traps"],
    }))
    assert (made["default_target"], made["extra_default_targets"]) == ("upper_traps", ["mid_traps"])
    assert made["extra_default_targets_ko"] == ["승모근 중부"]

    # 타겟을 고르지 않은 세트(옛 화면 포함)는 종목의 기본 묶음을 받는다
    plain = _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=30, reps=10))
    assert (plain["target"], plain["extra_targets"]) == ("upper_traps", ["mid_traps"])
    # 대표 타겟만 보내도 그것이 종목 기본이면 같다
    same = _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=30, reps=10, target="upper_traps"))
    assert same["extra_targets"] == ["mid_traps"]
    # 다른 타겟을 고르면 추가 기본 타겟을 따라가지 않는다. 빈 배열을 보내면 대표 하나만
    other = _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=30, reps=10, target="lats"))
    only = _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=30, reps=10, extra_targets=[]))
    assert (other["extra_targets"], only["extra_targets"]) == ([], [])
    # target: null = 종목 기본 묶음으로 되돌리기
    back = _ok(auth_client.patch(f"/api/sets/{other['id']}", json={"target": None}))
    assert (back["target"], back["extra_targets"]) == ("upper_traps", ["mid_traps"])

    detail = _ok(auth_client.get(f"/api/sessions/{plain['session_id']}"))
    assert detail["exercises"][0]["extra_default_targets"] == ["mid_traps"]

    # 종목 수정: 교체·해제, 대표가 추가와 같아지면 그 추가만 빠진다
    two = _ok(auth_client.patch(
        f"/api/exercises/{made['id']}", json={"extra_default_targets": ["mid_traps", "rhomboids"]}
    ))
    assert two["extra_default_targets"] == ["mid_traps", "rhomboids"]
    moved = _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"default_target": "mid_traps"}))
    assert (moved["default_target"], moved["extra_default_targets"]) == ("mid_traps", ["rhomboids"])
    ignored = _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"extra_default_targets": None}))
    assert ignored["extra_default_targets"] == ["rhomboids"]
    none = _ok(auth_client.patch(f"/api/exercises/{made['id']}", json={"extra_default_targets": []}))
    assert none["extra_default_targets"] == []
    assert auth_client.patch(
        f"/api/exercises/{made['id']}", json={"extra_default_targets": ["lats", "rhomboids", "teres_major"]}
    ).status_code == 422
    # 이미 저장된 세트의 타겟은 종목 기본을 바꿔도 그대로다
    again = _ok(auth_client.get(f"/api/sessions/{plain['session_id']}"))
    assert again["exercises"][0]["sets"][0]["extra_targets"] == ["mid_traps"]


def test_delete_set_removes_extra_targets_and_csv_lists_them(auth_client, db):
    dead = seed_exercise_id("데드리프트")
    saved = _ok(post_set(
        auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5,
        target="erector_spinae", extra_targets=["hamstrings", "glutes"],
    ))
    _ok(post_set(auth_client, date=DAY, exercise_id=dead, weight_kg=100, reps=5))
    rows = list(csv.reader(io.StringIO(auth_client.get("/api/export/csv").text.lstrip("\\ufeff"))))
    header = rows[0]
    assert header[-1] == "extra_targets"
    target_col = header.index("target")
    assert [(r[target_col], r[-1]) for r in rows[1:]] == [("erector_spinae", "hamstrings|glutes"), ("glutes", "")]

    assert auth_client.delete(f"/api/sets/{saved['id']}").status_code == 204
    assert db.execute("SELECT COUNT(*) FROM workout_set_extra_target").fetchone()[0] == 0


def test_indirect_excludes_every_target_of_the_set(auth_client):
    """간접 후보(종목 기본 타겟·보조 근육) 중 세트의 타겟과 같은 근육은 간접으로 세지 않는다."""
    made = _ok(auth_client.post("/api/exercises", json={
        "name_ko": "내 데드리프트", "default_target": "glutes",
        "extra_default_targets": ["hamstrings"], "secondary_targets": ["erector_spinae"],
    }))
    # 고급 분석은 기록이 있는 주가 4주 이상이어야 열린다
    for day in ("2026-10-01", "2026-10-08", "2026-10-15"):
        _ok(post_set(auth_client, date=day, exercise_id=seed_exercise_id("벤치프레스"), weight_kg=60, reps=5))
    # 세트 1: 기본 묶음(둔근+햄스트링) → 간접은 허리만. 세트 2: 허리만 타겟 → 간접은 둔근·햄스트링
    _ok(post_set(auth_client, date=DAY, exercise_id=made["id"], weight_kg=100, reps=5))
    _ok(post_set(
        auth_client, date=DAY, exercise_id=made["id"], weight_kg=100, reps=5,
        target="erector_spinae", extra_targets=[],
    ))
    points = {
        p["code"]: p
        for p in _ok(auth_client.get(
            "/api/stats/advanced/attribution", params={"from": DAY, "to": DAY}
        ))["points"]
    }
    got = {
        code: (points[code]["direct_sets"], points[code]["indirect_sets"])
        for code in ("glutes", "hamstrings", "lower_back")
    }
    assert got == {"glutes": (1, 1), "hamstrings": (1, 1), "lower_back": (1, 1)}
