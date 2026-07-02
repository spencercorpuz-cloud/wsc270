from flyover.runway import angle_diff, classify_runway


def test_angle_diff_wraparound():
    assert angle_diff(350, 10) == 20
    assert angle_diff(10, 350) == 20
    assert angle_diff(0, 180) == 180


def test_classify_runway_05():
    assert classify_runway(50) == "05"
    assert classify_runway(35) == "05"
    assert classify_runway(65) == "05"


def test_classify_runway_23():
    assert classify_runway(230) == "23"
    assert classify_runway(210) == "23"
    assert classify_runway(250) == "23"


def test_classify_runway_out_of_tolerance():
    assert classify_runway(140) is None  # crosswind / pattern, not aligned
    assert classify_runway(0) is None


def test_classify_runway_none_heading():
    assert classify_runway(None) is None


def test_classify_runway_custom_tolerance():
    assert classify_runway(90, tolerance_deg=45) == "05"
    assert classify_runway(90, tolerance_deg=30) is None
