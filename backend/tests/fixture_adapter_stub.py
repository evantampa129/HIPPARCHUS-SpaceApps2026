"""STUB adapter used only by tests (deliberately NOT in the contract package).

It does not link anything: it enforces the ingress/egress invariants of OFFLINE_ADAPTER.md on a request and emits one
terminal line per expected hypothesis. No engine, no network, no truth access.
"""
import hashlib
import os
import stat
from fractions import Fraction

from m3_contracts import adapter, common, generator
from m3_contracts.constants import RESOURCE_LIMIT_MAX


# Raised when the stub refuses a request; carries the plain reason.
class Rejected(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# Minimal stand-in adapter that enforces the path and request rules without any real science code.
class StubAdapter:
    def __init__(self, mount_root, out_root, allowlist=None):
        self.mount = os.path.realpath(mount_root)
        self.out = os.path.realpath(out_root)
        self.allow = [os.path.realpath(p) for p in (allowlist or [mount_root])]

    # Read the detections blob named in the request, after the path policy and the size and hash checks.
    def _read_blob(self, request):
        blob = request["detections_blob"]
        rel = blob["relative_path"]
        errs = adapter.path_policy_errors(rel)
        if errs:
            raise Rejected("; ".join(errs))
        full = os.path.join(self.mount, rel)
        real = os.path.realpath(full)
        if not any(real == a or real.startswith(a + os.sep) for a in self.allow):
            raise Rejected("path is outside the read allowlist")
        probe = self.mount
        for part in rel.split("/"):
            probe = os.path.join(probe, part)
            if os.path.islink(probe):
                raise Rejected("symlink component rejected")
        try:
            fd = os.open(full, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        except OSError as exc:
            raise Rejected(f"cannot open input: {exc.strerror}") from exc
        try:
            st = os.fstat(fd)  # checked on the descriptor that is actually read
            if not stat.S_ISREG(st.st_mode):
                raise Rejected("not a regular file")
            if st.st_nlink != 1:
                raise Rejected("hard-linked file rejected")
            if st.st_size > RESOURCE_LIMIT_MAX["max_input_bytes"]:
                raise Rejected("input exceeds the byte cap")
            data = os.read(fd, RESOURCE_LIMIT_MAX["max_input_bytes"] + 1)
        finally:
            os.close(fd)
        if hashlib.sha256(data).hexdigest() != blob["sha256"]:
            raise Rejected("hash of the consumed bytes differs from the manifest")
        try:
            doc = common.loads_strict(data.decode("utf-8"))
        except ValueError as exc:
            raise Rejected(f"input is not strict JSON: {exc}") from exc
        errs = generator.validate_detections(doc)
        if errs:
            raise Rejected("detections schema ingress: " + errs[0])
        if len(doc["rows"]) != blob["n_detections"]:
            raise Rejected("n_detections differs from the table")
        return doc

    # Validate the request and return a status record: INPUT_REJECTED, or the result of the stub run.
    def run(self, request):
        errs = adapter.validate_request(request)
        if errs:
            return {"status": "INPUT_REJECTED", "reason": errs[0]}
        try:
            self._read_blob(request)
        except Rejected as exc:
            return {"status": "INPUT_REJECTED", "reason": exc.reason}
        qs = request["q_inverse_au_exact"]
        lines = [{"index": i, "q_exact": q, "q_float_hex": float(Fraction(q)).hex(), "status": "OK"}
                 for i, q in enumerate(qs)] or [{"index": 0, "q_exact": None, "q_float_hex": None, "status": "OK"}]
        payload = common.canonical_bytes({"job_id": request["job_id"], "lines": lines})
        name = f"out-{request['job_id']}-{request['attempt_id']}.json"
        final = os.path.join(self.out, name)
        tmp = os.path.join(self.out, f".tmp-{name}-{os.getpid()}")
        with open(tmp, "wb") as handle:
            handle.write(payload)
        try:
            os.link(tmp, final)  # fails if the name exists: no overwrite
        except FileExistsError:
            return {"status": "INPUT_REJECTED", "reason": "output name exists; overwrite refused"}
        finally:
            os.unlink(tmp)
        return {"status": "OK", "lines": lines, "output_name": name,
                "output_sha256": hashlib.sha256(payload).hexdigest()}

    # Wrap a stub result in the adapter output record the contract describes.
    def to_output_record(self, request, result):
        n = max(1, len(request["q_inverse_au_exact"]))
        ok = result["status"] == "OK"
        return {"record_kind": "adapter_job_output", "schema_version": "m3.adapter.output/1",
                "run_id": request["run_id"], "job_id": request["job_id"], "attempt_id": request["attempt_id"],
                "profile_sha256": request["resolved_params_sha256"], "input_sha256": request["detections_blob"]["sha256"],
                "output_name": result.get("output_name", "none"), "output_sha256": result.get("output_sha256"),
                "status": result["status"], "expected_hypotheses": n,
                "hypothesis_terminal_lines": len(result.get("lines", [])) if ok else n,
                "atomic_write": {"temp_then_rename": True, "overwrite_refused": True, "overwrote_existing": False},
                "partial_tracklets": {"available_for_evaluation": False, "debug_count": 0}}
