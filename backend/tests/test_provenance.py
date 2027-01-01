import pytest
from hipparchus import provenance as p

# A valid-looking 64-character digest for building chains.
SHA = "a" * 64


# Build a provenance chain from fixed defaults; keyword arguments override them.
def _chain(**kw):
    a = dict(exposure_id="2025W1_1B_0001", cutout_file="c.fits", cutout_sha256=SHA, header_keys={"B": 1, "A": 2},
             qc_flags=["z", "y"], measurement="forced_photometry", source="IRSA SPHEREx")
    a.update(kw)
    return p.build_chain(**a)


def test_roundtrip_and_determinism():
    c = _chain()
    assert p.verify_chain(c) and c == _chain(header_keys={"A": 2, "B": 1}, qc_flags=["y", "z"])


def test_tamper_detected():
    c = _chain()
    c["cutout"]["file"] = "other.fits"
    assert not p.verify_chain(c)
    assert not p.verify_chain({})


def test_bad_inputs():
    with pytest.raises(ValueError):
        _chain(cutout_sha256="xyz")
    with pytest.raises(ValueError):
        _chain(exposure_id="")


def test_attach_no_overwrite():
    e = p.attach({"x": 1}, _chain())
    assert "provenance_chain" in e
    with pytest.raises(ValueError):
        p.attach(e, _chain())
