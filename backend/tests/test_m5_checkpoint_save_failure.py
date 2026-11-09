import errno
import os
import stat

import pytest
from hipparchus import checkpoint as ck


@pytest.mark.parametrize("after_replace", [False, True])
def test_failed_stage_publication_requires_reopen_and_never_invents_progress(tmp_path, monkeypatch, after_replace):
    path = tmp_path / "check.json"
    opts = dict(config={}, code_file=__file__, root=tmp_path, expected_stages=("one", "two"))
    with ck.RunCheckpoint(path, "fixture", **opts) as cp:
        cp.record_stage("one", 1)
        prior = path.read_bytes()
        fsync = os.fsync
        replace = os.replace

        # Directory fsync fails, as a failed publication of the new file would.
        def fail_fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError(errno.EIO, "simulated directory fsync failure")
            return fsync(fd)

        # Rename of the temporary file onto the target fails.
        def fail_replace(src, dest):
            if dest == path:
                raise OSError(errno.EIO, "simulated temporary file publication failure")
            return replace(src, dest)

        with monkeypatch.context() as patch:
            if after_replace:
                patch.setattr(os, "fsync", fail_fsync)
            else:
                patch.setattr(os, "replace", fail_replace)
            with pytest.raises(OSError, match="simulated"):
                cp.record_stage("two", 2)
        assert cp.done_stages() == ["one"]
        assert (path.read_bytes() != prior) is after_replace
        with pytest.raises(ck.CheckpointLocked):
            cp.record_stage("two", 2)
        with ck.RunCheckpoint(path, "fixture", **opts) as reopened:
            assert reopened.is_done("two") is after_replace
            calls = []
            result = ck.run_stages({"two": lambda _: calls.append("called") or 2}, reopened)
            assert result == {"two": 2}
            assert calls == ([] if after_replace else ["called"])
