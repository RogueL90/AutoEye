"""AutoEye launcher.

    python scripts/ae.py doctor
    python scripts/ae.py init --fixture sf-demo
    python scripts/ae.py up --mode replay [--roles geo,notification] [--no-agents]
    python scripts/ae.py replay --scenario departure
    python scripts/ae.py verify
    python scripts/ae.py reset --dataset sf-demo --yes
"""

import argparse
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.chdir(REPO)

from autoeye import config  # noqa: E402
from autoeye.contracts import Role  # noqa: E402

EXAMPLE = REPO / ".env.autoeye.example"
GENERATED = {
    "AE_LOGIN_CODE": lambda: "-".join(secrets.token_hex(3) for _ in range(4)),
    "AE_SESSION_SECRET": lambda: secrets.token_urlsafe(48),
    "AE_ASI_ROUTE_KEY": lambda: __import__("base64").urlsafe_b64encode(os.urandom(32)).decode(),
}


def ok(msg):
    print(f"[OK] {msg}")


def warn(msg):
    print(f"[--] {msg}")


def bad(msg):
    print(f"[!!] {msg}")


# ── doctor ──────────────────────────────────────────────────────────────────


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def doctor(_args) -> int:
    config.load_env()
    failures = 0
    if sys.version_info[:2] == (3, 11):
        ok(f"Python {sys.version.split()[0]}")
    else:
        bad(f"Python {sys.version.split()[0]} (need 3.11)")
        failures += 1
    node = shutil.which("node")
    if node:
        version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
        major_minor = tuple(int(x) for x in version.lstrip("v").split(".")[:2])
        (ok if (24, 14) <= major_minor < (25, 0) else bad)(f"Node {version} (need >=24.14 <25)")
        failures += 0 if (24, 14) <= major_minor < (25, 0) else 1
    else:
        bad("node not found")
        failures += 1
    for tool in ("ffmpeg", "ffprobe"):
        (ok if shutil.which(tool) else bad)(f"{tool} {'found' if shutil.which(tool) else 'missing'}")
        failures += 0 if shutil.which(tool) else 1
    if shutil.which("ffmpeg"):
        enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        h264 = [e for e in ("libx264", "h264_videotoolbox") if e in enc]
        (ok if h264 else bad)(f"H.264 encoder: {', '.join(h264) or 'none'}")
        failures += 0 if h264 else 1
    root = config.root()
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write-probe"
        probe.write_text("x")
        probe.unlink()
        ok(f"writable data dir {root.relative_to(REPO) if root.is_relative_to(REPO) else root}")
    except OSError as err:
        bad(f"data dir not writable: {err}")
        failures += 1
    free_mb = shutil.disk_usage(root).free // (1024 * 1024)
    reserve = config.get_int("AE_MIN_FREE_MB", 1024)
    minutes = max(0, (free_mb - reserve)) * 8 / 2 / 60  # 2 Mbit/s per stream
    (ok if free_mb > reserve else bad)(f"free disk {free_mb} MB (≈{minutes:.0f} recording minutes at 2 Mbit/s)")
    ports = {"api": config.get_int("AE_PORT", 8100), "web": 4173}
    ports.update({r.value: config.get_int("AE_AGENT_PORT_BASE", 8200) + r.index for r in Role})
    busy = [f"{n}:{p}" for n, p in ports.items() if not _port_free(p)]
    (warn if busy else ok)(f"ports in use: {', '.join(busy)}" if busy else "ports 8100, 4173, 8200-8207 free")
    env_file = config.ENV_FILE
    (ok if env_file.exists() else warn)(".env.autoeye present" if env_file.exists() else ".env.autoeye missing (run init)")
    for name in ("AE_LOGIN_CODE", "AE_SESSION_SECRET", "AE_ASI_ROUTE_KEY"):
        (ok if config.get(name) else warn)(f"{name} {'set' if config.get(name) else 'not set (init generates it)'}")
    print("Agents (seed → address):")
    from autoeye.agent import address_for_seed, seed_var

    for role in Role:
        seed = config.get(seed_var(role))
        addr = address_for_seed(seed) if seed else None
        print(f"  {role.value:13} {'…' + addr[-8:] if addr else 'no seed on this host'}")
    print("Providers:")
    for label, var in (("openrouteservice", "ORS_API_KEY"), ("AIsa", "AISA_API_KEY"),
                       ("Runware", "RUNWARE_API_KEY"), ("BAND", "BAND_ROOM_ID"), ("DataSF token", "SF_APP_TOKEN")):
        print(f"  {label:17} {'configured' if config.get(var) else 'off'}")
    print(f"Mode: {config.get('AE_MODE', 'replay')}  agents: {config.get('AE_AGENT_MODE', 'local')}")
    return 1 if failures else 0


# ── init ────────────────────────────────────────────────────────────────────


def merge_env() -> list[str]:
    """Create .env.autoeye from the example, or add keys it lacks. Never overwrites values."""
    env_file = config.ENV_FILE
    existing = env_file.read_text() if env_file.exists() else ""
    have = set(re.findall(r"^([A-Z0-9_]+)=", existing, re.M))
    added, lines = [], []
    for line in EXAMPLE.read_text().splitlines():
        m = re.match(r"^([A-Z0-9_]+)=(.*)$", line)
        if m and m.group(1) not in have:
            lines.append(line)
            added.append(m.group(1))
    if lines:
        with open(env_file, "a") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write("\n".join(lines) + "\n")
    text = env_file.read_text()
    for name, make in GENERATED.items():
        if re.search(rf"^{name}=\s*$", text, re.M):
            text = re.sub(rf"^{name}=\s*$", f"{name}={make()}", text, count=1, flags=re.M)
            added.append(name + " (generated)")
    # Fill this host's own public addresses for roles whose seed lives here.
    from autoeye.agent import address_for_seed

    for role in Role:
        seed = re.search(rf"^AE_SEED_{role.name}=(\S+)", text, re.M)
        if seed and re.search(rf"^AE_ADDRESS_{role.name}=\s*$", text, re.M):
            text = re.sub(rf"^AE_ADDRESS_{role.name}=\s*$", f"AE_ADDRESS_{role.name}={address_for_seed(seed.group(1))}",
                          text, count=1, flags=re.M)
            added.append(f"AE_ADDRESS_{role.name} (from local seed)")
    env_file.write_text(text)
    os.chmod(env_file, 0o600)
    return added


def init(args) -> int:
    added = merge_env()
    if added:
        ok(f".env.autoeye updated: {len(added)} keys added")
    config.load_env()
    from autoeye.core import db, seed

    applied = db.migrate()
    ok(f"migrations applied: {', '.join(applied) if applied else 'up to date'}")
    loaded = seed.load(args.fixture)
    ok(f"fixture {args.fixture}: {loaded['owners']} new owners, domains {loaded['domains'] or 'none yet'}")
    print(f"\nLocal sign-in code: {config.get('AE_LOGIN_CODE')}  (keep it private)")
    return 0


# ── up ──────────────────────────────────────────────────────────────────────


def up(args) -> int:
    config.load_env()
    os.environ["AE_MODE"] = args.mode
    from autoeye.core import db

    if args.no_agents:
        from autoeye.recovery.workspace import initialize_owner

        initialize_owner()
    else:
        db.migrate()
    run_dir = config.root() / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    procs: list[tuple[str, subprocess.Popen]] = []
    host, port = config.get("AE_HOST", "127.0.0.1"), config.get("AE_PORT", "8100")
    if args.no_agents:
        # Single-process recovery for the local team demo. Keep seeded launches unchanged.
        env["AE_LOCAL_WORKSPACE"] = "true"
        env["AE_BAND_ENABLED"] = "false"
        env["AE_ALLOW_REMOTE_MEDIA"] = "false"
        if not env.get("AE_DROP_ORIGIN"):
            env["AE_DROP_ORIGIN"] = env.get("AE_ORIGIN") or "http://localhost:4173"
    procs.append(("api", subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "autoeye.api:app", "--host", host, "--port", port, "--workers", "1"],
        env=env)))
    roles = [] if args.no_agents else [Role(r) for r in (args.roles.split(",") if args.roles else [r.value for r in Role])]
    from autoeye.agent import seed_var

    for role in roles:
        if not config.get(seed_var(role)):
            warn(f"{role.value}: no seed on this host, not started")
            continue
        procs.append((role.value, subprocess.Popen([sys.executable, "-m", "autoeye.agent", "--role", role.value],
                                                   env=env)))
    (run_dir / "up.pids").write_text("\n".join(f"{n} {p.pid}" for n, p in procs))
    ok(f"started {', '.join(n for n, _ in procs)} in {args.mode} mode. API http://{host}:{port}/ae/v1/health")
    print("Run `npm run dev` in another terminal, then open http://localhost:4173/?autoeye=1. Ctrl+C stops all.")

    stopping = False

    def stop(*_):
        nonlocal stopping
        if stopping:
            return
        stopping = True
        print("\nstopping: agents drain current jobs, then the API exits")
        for name, p in reversed(procs):
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
        deadline = time.time() + 25
        for name, p in procs:
            try:
                p.wait(timeout=max(0.1, deadline - time.time()))
            except subprocess.TimeoutExpired:
                p.kill()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        while not stopping:
            for name, p in procs:
                if p.poll() is not None and not stopping:
                    bad(f"{name} exited with code {p.returncode}; stopping the rest")
                    stop()
                    return 1
            time.sleep(1)
    finally:
        stop()
        (run_dir / "up.pids").unlink(missing_ok=True)
    return 0


# ── replay / verify / reset ─────────────────────────────────────────────────


def replay(args) -> int:
    config.load_env()
    try:
        module = __import__("autoeye.parking.replay", fromlist=["run"])
    except ImportError:
        warn("replay scenarios arrive with the parking merge (autoeye.parking.replay.run)")
        return 1
    return module.run(args.scenario) or 0


def verify(_args) -> int:
    config.load_env()
    from autoeye.core import db

    db.migrate()
    with db.read() as rd:
        owners = {r[0] for r in rd.execute("SELECT id FROM owners")}
    (ok if "owner-demo" in owners else bad)("fixture owner-demo present" if "owner-demo" in owners else "run init first")
    code = subprocess.call([sys.executable, "-m", "pytest", "-q", "tests"], cwd=REPO)
    (ok if code == 0 else bad)("pytest tests" + (" passed" if code == 0 else " failed"))
    return code


def reset(args) -> int:
    config.load_env()
    if config.get("AE_MODE", "replay") == "live":
        bad("reset is fixture-only; refusing while AE_MODE=live")
        return 1
    if args.dataset != "sf-demo" or not args.yes:
        bad("reset needs --dataset sf-demo --yes")
        return 1
    root = config.root()
    for name in ("autoeye.db", "autoeye.db-wal", "autoeye.db-shm"):
        (root / name).unlink(missing_ok=True)
    for sub in ("media", "staging"):
        shutil.rmtree(root / sub, ignore_errors=True)
    ok("fixture data removed; run init again")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python scripts/ae.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    p = sub.add_parser("init")
    p.add_argument("--fixture", default="sf-demo")
    p = sub.add_parser("up")
    p.add_argument("--mode", choices=["replay", "live"], default="replay")
    p.add_argument("--roles", help="comma list, default all roles with a seed on this host")
    p.add_argument("--no-agents", action="store_true")
    p = sub.add_parser("replay")
    p.add_argument("--scenario", default="departure")
    sub.add_parser("verify")
    p = sub.add_parser("reset")
    p.add_argument("--dataset", required=True)
    p.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    return {"doctor": doctor, "init": init, "up": up, "replay": replay, "verify": verify, "reset": reset}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
