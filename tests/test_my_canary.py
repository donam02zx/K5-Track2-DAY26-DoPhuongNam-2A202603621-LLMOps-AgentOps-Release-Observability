"""B1: test riêng cho StickyRouter (canary giữ nguyên bundle theo session)."""

from lab.canary import StickyRouter
from lab.drift import psi

SESSIONS = [f"TCK-{i:04d}" for i in range(400)]


def test_ramp_up_never_moves_open_session():
    """Tăng 5% -> 25% -> 50%: session đã gán không bao giờ đổi cohort.

    Nếu assign bốc thăm lại theo tỉ lệ hiện tại, các session stable có bucket trong [5, 50) sẽ nhảy sang canary.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in SESSIONS}
    assert 0 < sum(c == "canary" for c in first.values()) < len(SESSIONS)
    for pct in (25, 50):
        r.set_percent(pct)
        for s in SESSIONS:
            assert r.assign(s) == first[s], f"{s} đổi cohort khi tăng lên {pct}%"


def test_new_sessions_follow_current_percent():
    r = StickyRouter()
    r.set_percent(50)
    for s in SESSIONS:
        assert r.assign(s) == ("canary" if r.bucket(s) < 50 else "stable")


def test_ramp_down_keeps_canary_sessions():
    r = StickyRouter()
    r.set_percent(50)
    before = {s: r.assign(s) for s in SESSIONS}
    r.set_percent(0)
    assert {s: r.assign(s) for s in SESSIONS} == before


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(25)
    first = {s: r.assign(s) for s in SESSIONS[:200]}
    drained = r.abort()
    assert drained == sorted(s for s, c in first.items() if c == "canary")
    assert r.canary_percent == 0 and r.aborted
    # session mới -> stable, kể cả bucket rất nhỏ
    assert all(r.assign(s) == "stable" for s in SESSIONS[200:])
    # session cũ vẫn giữ cohort cũ (drain có kiểm soát, không cắt ngang)
    assert all(r.assign(s) == first[s] for s in SESSIONS[:200])


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("A") == "canary"
    r.end_session("A")
    r.set_percent(0)
    assert r.assign("A") == "stable"


def test_psi_zero_on_same_distribution_and_positive_otherwise():
    e = {"a": 0.5, "b": 0.3, "c": 0.2}
    assert abs(psi(e, e)) < 1e-12
    assert psi(e, {"a": 0.2, "b": 0.3, "c": 0.5}) > 0.1
    assert psi({"a": 1.0}, {"a": 0.5, "b": 0.5}) > 0  # key thiếu được coi là 0 rồi áp eps
