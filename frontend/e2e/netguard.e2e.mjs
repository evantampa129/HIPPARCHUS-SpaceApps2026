// The network isolation of the E2E harness itself: the guard must refuse a deliberate outbound connection, must be on in every guarded backend, and
// the harness must refuse to start a backend whose interpreter has no guard. Nothing here connects outside: the probe checks that the guard module is
// loaded BEFORE it tries anything, so an unguarded interpreter is reported, never used.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, test } from "node:test";
import { spawnSync } from "node:child_process";
import { assertGuardRefuses, guardedEnv, pythonPath, required, root } from "./harness.mjs";
import { existsSync } from "node:fs";

// Skip when the backend interpreter is not installed.
const missing = existsSync(pythonPath()) ? null : "backend/.venv is missing (or set HIPPARCHUS_PYTHON)";

describe("E2E network guard", { skip: required ? false : (missing ?? false) }, () => {
  // A fresh temporary log file for the guard.
  const log = () => join(mkdtempSync(join(tmpdir(), "hip-ng-")), "g.log");

  test("a deliberate outbound connection, name resolution and raw connect are refused and logged; loopback is allowed", () => {
    const env = guardedEnv({ guardLog: log() });
    assert.equal(env.HIPPARCHUS_OFFLINE, "1");
    assert.doesNotThrow(() => assertGuardRefuses(env));
    const l = log();
    const r = spawnSync(pythonPath(), ["-c", "import socket\ntry: socket.create_connection(('203.0.113.9', 443), 1)\nexcept OSError as e: print(type(e).__name__)"],
      { env: { ...env, NETWORK_GUARD_LOG: l }, encoding: "utf8", cwd: join(root, "backend") });
    assert.equal(r.stdout.trim(), "NetworkBlocked");
    assert.match(readFileSync(l, "utf8"), /create_connection:203\.0\.113\.9/);
  });

  test("the harness refuses a backend interpreter without the guard (fail closed) and inherits no HIPPARCHUS_ variable", () => {
    process.env.HIPPARCHUS_CACHE_DIR = "/should/not/leak";
    try {
      const env = guardedEnv({ guardLog: log() });
      assert.equal(env.HIPPARCHUS_CACHE_DIR, undefined);
      delete env.HIPPARCHUS_E2E_NET_GUARD;                 // the guard is not installed in this interpreter
      assert.throws(() => assertGuardRefuses(env), /outbound guard is not active/);
    } finally { delete process.env.HIPPARCHUS_CACHE_DIR; }
  });
});
