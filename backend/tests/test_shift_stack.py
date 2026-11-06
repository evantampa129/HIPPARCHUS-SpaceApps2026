from hipparchus.shift_stack import depth_gain


def test_stack_recovers_velocity_and_gains_depth():
    r = depth_gain(seed=1)
    assert r["recovered_velocity"] == r["true_velocity"]
    assert r["label"] == "EXPERIMENTAL_SIMULATION"
    assert r["gain"] > 2.0
