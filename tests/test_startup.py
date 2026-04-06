import time


def test_startup_captures_timestamps():
    from my_claw import _startup

    assert isinstance(_startup.t0_ns, int)
    assert _startup.t0_ns > 0
    assert isinstance(_startup.t0_monotonic, float)
    assert _startup.t0_monotonic > 0
    # t0 should be in the past
    assert _startup.t0_ns <= time.time_ns()
