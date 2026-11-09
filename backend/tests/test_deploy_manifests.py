"""Static checks of the deployment manifests in deploy/ (nothing is built, started or deployed; the files are read as text/YAML).

They keep the security-relevant lines from being removed silently: a non-root read-only container with no published application port, a proxy that
enforces the limits the application cannot, a unit with sandboxing, and an env example that lists every security variable and passes deploycheck."""

import re
from pathlib import Path

import pytest
import yaml
from hipparchus import deploycheck as D

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
text = lambda n: (DEPLOY / n).read_text()


def code(name, trailing=False):
    """The file without comment lines (and, for nginx / systemd, without trailing comments), so a rule mentioned only in a comment does not count."""
    lines = [l for l in text(name).splitlines() if not l.lstrip().startswith("#")]
    return "\n".join(re.sub(r"\s+#.*$", "", l) for l in lines) if trailing else "\n".join(lines)


# ------------------------------------------------------------------ Dockerfile
def test_dockerfile_runs_unprivileged_with_a_healthcheck_and_the_hardened_server_flags():
    d = code("Dockerfile")
    users = re.findall(r"^USER\s+(\S+)", d, re.MULTILINE)
    assert users and users[-1] not in ("root", "0")
    assert "--shell /usr/sbin/nologin" in d and "--uid 1000" in d
    assert "HEALTHCHECK" in d
    for f in ("--no-proxy-headers", "--limit-concurrency", "--timeout-keep-alive", "--no-server-header", "exec uvicorn"):
        assert f in d, f
    assert "HIPPARCHUS_PUBLIC=1" in d and "HIPPARCHUS_PUBLIC_LIVE" not in d and "HIPPARCHUS_SYNTHETIC" not in d
    assert not re.search(r"^FROM\s+\S+:latest", d, re.MULTILINE) and "ADD http" not in d and not re.search(r"(^|[\s/])\.env\b", d)
    assert "data/runtime" in d                                                # the writable places exist for a read-only root file system
    assert "COPY data/cache" not in d and "COPY . " not in d                  # no cutout cache and no blanket copy into the image


# ------------------------------------------------------------------ compose
@pytest.fixture(scope="module")
def compose():
    return yaml.safe_load(text("docker-compose.example.yml"))


def test_compose_application_is_isolated_read_only_and_unreachable_except_through_the_proxy(compose):
    app = compose["services"]["app"]
    assert app["read_only"] is True and app["cap_drop"] == ["ALL"] and "no-new-privileges:true" in app["security_opt"]
    assert str(app["user"]).split(":")[0] not in ("0", "root")
    assert "ports" not in app and app["networks"] == ["backend"] and compose["networks"]["backend"]["internal"] is True
    assert app["mem_limit"] and app["pids_limit"] and app["cpus"] and app["memswap_limit"] == app["mem_limit"]
    assert any(t.startswith("/tmp") for t in app["tmpfs"])
    assert app["volumes"] == ["data:/app/data"]
    assert app["init"] is True and app["logging"]["options"]["max-size"]
    for name, svc in compose["services"].items():
        assert not svc.get("privileged") and svc.get("network_mode") != "host", name
        assert not any("docker.sock" in str(v) for v in svc.get("volumes", [])), name
        assert not any(str(c).upper() in ("SYS_ADMIN", "NET_ADMIN") for c in svc.get("cap_add", [])), name


def test_compose_proxy_is_the_only_published_service_and_is_hardened(compose):
    proxy = compose["services"]["proxy"]
    assert proxy["read_only"] is True and proxy["cap_drop"] == ["ALL"] and proxy["cap_add"] == ["NET_BIND_SERVICE"]
    assert {str(p) for p in proxy["ports"]} == {"443:443", "80:80"}
    assert set(proxy["networks"]) == {"backend", "edge"}
    assert any(v.endswith("/etc/nginx/nginx.conf:ro") for v in proxy["volumes"]) and any(v.endswith(":ro") and "tls" in v for v in proxy["volumes"])
    assert "image" in proxy and ":latest" not in proxy["image"]


def test_compose_env_file_is_the_example_and_declares_the_proxy_only_because_the_app_has_no_port(compose):
    env = dotenv(text("env.example"))
    assert compose["services"]["app"]["env_file"] == ["env.example"]
    assert env["HIPPARCHUS_PROXY_DECLARED"] == "1" and "ports" not in compose["services"]["app"]     # the attestation is true in this topology


# ------------------------------------------------------------------ nginx
def test_nginx_enforces_the_limits_the_application_cannot():
    n = code("nginx.conf.example", trailing=True)
    for directive in ("client_header_timeout 10s", "client_body_timeout 10s", "send_timeout 15s", "keepalive_timeout 15s", "client_max_body_size 1k",
                      "large_client_header_buffers 4 8k", "client_header_buffer_size 2k", "server_tokens off", "limit_conn perip 20", "limit_req zone=light",
                      "limit_req zone=slow", "proxy_connect_timeout 5s", "proxy_buffering on", "ssl_protocols TLSv1.2 TLSv1.3"):
        assert directive in n, directive
    assert "limit_conn_zone $binary_remote_addr" in n and "limit_req_zone $binary_remote_addr zone=slow" in n
    assert re.search(r"proxy_set_header X-Forwarded-For \$remote_addr;", n) and "$proxy_add_x_forwarded_for" not in n      # overwritten, never appended to
    assert re.search(r"location \^~ /api/jobs \{ return 404; \}", n)
    assert re.search(r"if \(\$request_method !~ \^\(GET\|HEAD\)\$\) \{ return 405; \}", n)
    assert "TLSv1 " not in n and "TLSv1.1" not in n and "SSLv" not in n
    assert re.search(r"Strict-Transport-Security", n) and "return 301 https://" in n
    assert "$args" not in n and "$request_uri\" " not in n.split("log_format")[1].split(";")[0]                   # the access log carries no query string
    assert n.count("{") == n.count("}")
    # the long read timeout is only on the two slow routes
    slow = re.search(r"location ~ \^/api/\(analyze\|observations\)/\?\$ \{[^}]*proxy_read_timeout 450s;", n)
    assert slow and n.count("proxy_read_timeout 450s") == 1


# ------------------------------------------------------------------ systemd
def test_systemd_unit_sandboxes_the_service_and_runs_the_deployment_check_first():
    u = code("hipparchus.service.example", trailing=True)
    lines = {l.split("=", 1)[0]: l.split("=", 1)[1] for l in u.splitlines() if "=" in l and not l.startswith("[")}
    assert lines["User"] == "hipparchus" and lines["NoNewPrivileges"] == "true" and lines["ProtectSystem"] == "strict"
    for key in ("PrivateTmp", "PrivateDevices", "ProtectHome", "RestrictSUIDSGID", "LockPersonality", "ProtectKernelTunables", "ProtectControlGroups"):
        assert lines[key] == "true", key
    assert lines["CapabilityBoundingSet"].strip() == "" and lines["IPAddressDeny"] == "any" and lines["IPAddressAllow"] == "localhost"
    assert lines["MemoryMax"] and lines["TasksMax"] and lines["CPUQuota"] and lines["UMask"] == "0077"
    assert re.search(r"^ExecStartPre=/\S+ -m hipparchus\.deploycheck$", u, re.MULTILINE)                 # no leading "-": a failing check stops the start
    assert "--host 127.0.0.1" in u and "--no-proxy-headers" in u and "--limit-concurrency" in u


# ------------------------------------------------------------------ env example
def dotenv(s):
    out = {}
    for l in s.splitlines():
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            out[k.strip()] = v.strip()
    return out


# Set of HIPPARCHUS_ variable names that appear in a text.
def mentioned(s):
    return set(re.findall(r"\bHIPPARCHUS_[A-Z0-9_]+\b", s))


# Not listed in env.example on purpose: the job engine and checkpoint settings belong to the non-public operator instance, not to a deployment of
# the public demo (the example explains that the job API is refused there); the E2E / demo switches are test-only.
OPERATOR_ONLY = {"HIPPARCHUS_JOBS_DB", "HIPPARCHUS_JOBS_PUBLIC_READONLY"}


def test_env_example_lists_every_security_variable_the_application_reads():
    read = set()
    for p in (ROOT / "backend" / "hipparchus").glob("*.py"):
        read |= {m for m in mentioned(p.read_text()) if not m.endswith("_")}
    skip = {v for v in read if v.startswith(("HIPPARCHUS_JOBS_", "HIPPARCHUS_CHECKPOINT_")) or v == "HIPPARCHUS_AETHENOVA_FINAL"} - OPERATOR_ONLY
    missing = sorted(read - skip - mentioned(text("env.example")))
    assert missing == [], f"variables read by the application but absent from deploy/env.example: {missing}"


def test_env_example_values_are_the_safe_defaults_and_pass_the_deployment_check(tmp_path):
    env = dotenv(text("env.example"))
    assert env["HIPPARCHUS_PUBLIC"] == "1" and "HIPPARCHUS_PUBLIC_LIVE" not in env and "HIPPARCHUS_JOBS_DB" not in env
    assert "HIPPARCHUS_SYNTHETIC_CUTOUTS" not in env and "HIPPARCHUS_OPERATOR_TOKEN_FILE" not in env and "HIPPARCHUS_CORS_ORIGINS" not in env
    assert env["HIPPARCHUS_TRUSTED_PROXY_HOPS"] == "1"
    findings = D.check(env)
    assert findings == [], findings                                           # stored-only, declared proxy, persistent cache: no error and no warning
    # the commented live and operator lines, switched on, are what deploycheck exists to judge
    assert not any(f.severity == "error" for f in D.check({**env, "HIPPARCHUS_PUBLIC_LIVE": "1", "HIPPARCHUS_LIVE_BUDGET": "1",
                                                           "HIPPARCHUS_LIVE_BUDGET_FILE": str(tmp_path / "b.json")}))


def test_no_manifest_contains_a_secret_or_a_hosting_credential():
    for p in DEPLOY.iterdir():
        if p.is_file() and p.name not in ("deploy_space.sh",):
            s = p.read_text()
            assert not re.search(r"(?i)(password|secret|token|api[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9/+_-]{16,}", s), p.name
            assert "BEGIN PRIVATE KEY" not in s and not re.search(r"\bhf_[A-Za-z0-9]{20,}", s), p.name


# ------------------------------------------------------------------ live Dockerfile (Hugging Face Space)
def test_live_dockerfile_is_bounded_unprivileged_and_limited_to_the_archive_and_catalogues():
    d = code("Dockerfile.live")
    assert "HIPPARCHUS_PUBLIC=1" in d and "HIPPARCHUS_PUBLIC_LIVE=1" in d and "HIPPARCHUS_LIVE_BUDGET=1" in d
    users = re.findall(r"^USER\s+(\S+)", d, re.MULTILINE)
    assert users and users[-1] not in ("root", "0") and "HEALTHCHECK" in d and "EXPOSE 7860" in d
    hosts = re.search(r"HIPPARCHUS_EGRESS_ALLOW=(\S+)", d).group(1).rstrip("\\").split(",")
    from hipparchus import egress
    assert tuple(hosts) == egress.LIVE_HOSTS
    for f in ("--no-proxy-headers", "--limit-concurrency", "exec uvicorn", "HIPPARCHUS_RATE_ANALYZE", "HIPPARCHUS_MAX_ANALYSES"):
        assert f in d, f
    assert "HIPPARCHUS_SYNTHETIC" not in d and "HIPPARCHUS_JOBS_DB" not in d and "COPY data/cache" not in d


def test_live_dockerfile_passes_the_deployment_check_without_errors():
    from hipparchus import deploycheck
    d = code("Dockerfile.live")
    env = dict(re.findall(r"(HIPPARCHUS_\w+)=(\S+?)\s*\\?$", d, re.MULTILINE))
    env["HIPPARCHUS_RUNTIME_MANIFEST_DIR"] = "/nonexistent-root/data/runtime/manifests"
    findings = [f for f in deploycheck.check(env) if f.severity == "error" and f.rule != "BUDGET-FILE"]
    assert findings == []


def test_images_carry_the_staged_commit_for_the_reproduce_card():
    """Round A8, item 6: the image has no .git, so the staging script writes COMMIT and both Dockerfiles copy it where repro_card.repo_commit() reads it."""
    script = (ROOT / "deploy" / "deploy_space.sh").read_text()
    assert 'rev-parse HEAD' in script and '"$OUT/COMMIT"' in script
    for name in ("Dockerfile", "Dockerfile.live"):
        assert "COPY COMMI[T] /app/" in (ROOT / "deploy" / name).read_text(), name
