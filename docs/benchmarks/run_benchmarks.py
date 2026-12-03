#!/usr/bin/env python3
"""Reproducible isolated benchmark suite for Overlay vs. Omawarden App.

Seeds deterministic encrypted Bitwarden vaults offline using standard
Bitwarden Type 2 (AES-256-CBC + HMAC-SHA256) cryptography, starts an isolated
Omawarden Engine daemon under temporary XDG directories with mock keyring and
clipboard providers, and measures:

- Daemon memory footprint across cipher scales (100 / 1,000 / 5,000)
- IPC path latency: Omawarden CLI subprocesses (Overlay path) vs. direct Unix
  domain socket requests (Omawarden App path)
- Real painted GUI memory (RSS, PSS, Pss_Anon, [heap]) and idle CPU% for both
  Overlay (standalone Quickshell host) and Omawarden App (Release package)
- Overlay in-memory search/filter latency and warm toggle latency
- Static distribution footprint

Zero host credentials, keyrings, clipboards, or real vaults are touched.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import platform
import random
import resource
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SYNTHETIC_EMAIL = "bench@omawarden.local"
SYNTHETIC_PASSWORD = "Bench-Synthetic-Master-Password-2026!"
SYNTHETIC_KDF_ITERATIONS = 100_000
SYNTHETIC_CREDENTIAL_ID = "11111111111111111111111111111111"

DEFAULT_SCALES = [100, 1000, 5000]
DEFAULT_WINDOW_GEOMETRY = "948x1046"
OVERLAY_DEFAULT_GEOMETRY = "880x560"

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OVERLAY_REPO = ROOT.parent / "omarchy-bitwarden"
DEFAULT_APP_REPO = ROOT.parent / "omawarden-app"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (p / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(ordered) - 1)
    frac = idx - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def summarize_ms(samples: list[float]) -> dict[str, float]:
    if not samples:
        return {"count": 0, "min": 0.0, "median": 0.0, "p95": 0.0, "max": 0.0}
    return {
        "count": len(samples),
        "min": round(min(samples), 3),
        "median": round(statistics.median(samples), 3),
        "p95": round(percentile(samples, 95), 3),
        "max": round(max(samples), 3),
    }


def _hkdf_expand_single_block(prk: bytes, info: bytes) -> bytes:
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()


def _encrypt_type2(enc_key: bytes, mac_key: bytes, plaintext: bytes, rng: random.Random) -> str:
    iv = bytes(rng.getrandbits(8) for _ in range(16))
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(enc_key), modes.CBC(iv)).encryptor()
    ct = encryptor.update(padded) + encryptor.finalize()
    mac = hmac.new(mac_key, iv + ct, hashlib.sha256).digest()
    return (
        "2."
        + base64.b64encode(iv).decode("ascii")
        + "|"
        + base64.b64encode(ct).decode("ascii")
        + "|"
        + base64.b64encode(mac).decode("ascii")
    )


def seed_synthetic_vault(data_dir: Path, config_dir: Path, cipher_count: int) -> dict[str, Any]:
    """Generate a deterministic offline-unlockable Bitwarden data.json."""
    rng = random.Random(20261203 + cipher_count)
    master_key = hashlib.pbkdf2_hmac(
        "sha256",
        SYNTHETIC_PASSWORD.encode("utf-8"),
        SYNTHETIC_EMAIL.lower().encode("utf-8"),
        SYNTHETIC_KDF_ITERATIONS,
        dklen=32,
    )
    stretched_enc = _hkdf_expand_single_block(master_key, b"enc")
    stretched_mac = _hkdf_expand_single_block(master_key, b"mac")

    user_key = bytes(rng.getrandbits(8) for _ in range(64))
    user_enc, user_mac = user_key[:32], user_key[32:]
    enc_user_key = _encrypt_type2(stretched_enc, stretched_mac, user_key, rng)

    def enc_str(text: str) -> str:
        return _encrypt_type2(user_enc, user_mac, text.encode("utf-8"), rng)

    folder_names = [
        "Work",
        "Personal",
        "Finance",
        "Cloud",
        "DevOps",
        "Social",
        "Shopping",
        "Travel",
        "Media",
        "Servers",
        "Banking",
        "Archive",
    ]
    folders = []
    for idx, fname in enumerate(folder_names):
        fid = str(uuid.UUID(int=rng.getrandbits(128), version=4))
        folders.append({"id": fid, "name": enc_str(fname)})

    domains = [
        "github.com",
        "gitlab.com",
        "aws.amazon.com",
        "cloudflare.com",
        "example-bank.test",
        "mail.proton.test",
        "linear.app",
        "vercel.com",
        "tailscale.com",
        "digitalocean.com",
        "stripe.com",
        "figma.com",
    ]
    totp_secret_b32 = "JBSWY3DPEHPK3PXP"

    ciphers = []
    login_ids: list[str] = []
    totp_ids: list[str] = []
    type_counts = {"login": 0, "note": 0, "card": 0, "identity": 0}

    for i in range(cipher_count):
        cid = str(uuid.UUID(int=rng.getrandbits(128), version=4))
        folder_id = folders[i % len(folders)]["id"] if i % 4 != 0 else None
        mod = i % 20
        if mod < 14:
            # Login (70%)
            ctype = 1
            type_counts["login"] += 1
            login_ids.append(cid)
            dom = domains[i % len(domains)]
            name = f"{dom.split('.')[0].title()} Account #{i:04d}"
            has_totp = (i % 3 == 0)
            if has_totp:
                totp_ids.append(cid)
            login_obj = {
                "username": enc_str(f"user{i:04d}@{dom}"),
                "password": enc_str(f"Synth!Pass-{i:04d}-XyZ9"),
                "totp": enc_str(totp_secret_b32) if has_totp else None,
                "uris": [
                    {"match": None, "uri": enc_str(f"https://{dom}/login")},
                    {"match": None, "uri": enc_str(f"https://app.{dom}/auth/{i}")},
                ],
            }
            cipher_obj: dict[str, Any] = {
                "id": cid,
                "organizationId": None,
                "folderId": folder_id,
                "type": ctype,
                "name": enc_str(name),
                "notes": enc_str(f"Synthetic login notes for item {i}") if i % 5 == 0 else None,
                "favorite": (i % 17 == 0),
                "login": login_obj,
                "secureNote": None,
                "card": None,
                "identity": None,
                "sshKey": None,
                "fields": [],
                "collectionIds": [],
                "revisionDate": "2026-12-01T00:00:00.000Z",
                "creationDate": "2026-01-01T00:00:00.000Z",
                "deletedDate": None,
            }
        elif mod < 17:
            # Secure Note (15%)
            ctype = 2
            type_counts["note"] += 1
            cipher_obj = {
                "id": cid,
                "organizationId": None,
                "folderId": folder_id,
                "type": ctype,
                "name": enc_str(f"Recovery Note #{i:04d}"),
                "notes": enc_str(f"Synthetic recovery codes and runbook notes for entry {i:04d}."),
                "favorite": False,
                "login": None,
                "secureNote": {"type": 0},
                "card": None,
                "identity": None,
                "sshKey": None,
                "fields": [],
                "collectionIds": [],
                "revisionDate": "2026-12-01T00:00:00.000Z",
                "creationDate": "2026-01-01T00:00:00.000Z",
                "deletedDate": None,
            }
        elif mod < 19:
            # Card (10%)
            ctype = 3
            type_counts["card"] += 1
            cipher_obj = {
                "id": cid,
                "organizationId": None,
                "folderId": folder_id,
                "type": ctype,
                "name": enc_str(f"Test Bank Card #{i:04d}"),
                "notes": None,
                "favorite": False,
                "login": None,
                "secureNote": None,
                "card": {
                    "cardholderName": enc_str("Synthetic Bench User"),
                    "brand": enc_str("Visa"),
                    "number": enc_str(f"411111111111{i % 10000:04d}"),
                    "expMonth": enc_str("12"),
                    "expYear": enc_str("2030"),
                    "code": enc_str("123"),
                },
                "identity": None,
                "sshKey": None,
                "fields": [],
                "collectionIds": [],
                "revisionDate": "2026-12-01T00:00:00.000Z",
                "creationDate": "2026-01-01T00:00:00.000Z",
                "deletedDate": None,
            }
        else:
            # Identity (5%)
            ctype = 4
            type_counts["identity"] += 1
            cipher_obj = {
                "id": cid,
                "organizationId": None,
                "folderId": folder_id,
                "type": ctype,
                "name": enc_str(f"Identity Profile #{i:04d}"),
                "notes": None,
                "favorite": False,
                "login": None,
                "secureNote": None,
                "card": None,
                "identity": {
                    "firstName": enc_str("Synthetic"),
                    "lastName": enc_str(f"User{i:04d}"),
                    "email": enc_str(f"identity{i:04d}@omawarden.local"),
                },
                "sshKey": None,
                "fields": [],
                "collectionIds": [],
                "revisionDate": "2026-12-01T00:00:00.000Z",
                "creationDate": "2026-01-01T00:00:00.000Z",
                "deletedDate": None,
            }
        ciphers.append(cipher_obj)

    vault_dir = data_dir / "omawarden"
    vault_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    payload = {
        "server_url": "https://vault.omawarden.local",
        "identity_url": "https://vault.omawarden.local/identity",
        "user_email": SYNTHETIC_EMAIL,
        "user_id": "00000000-0000-4000-8000-000000000001",
        "credential_id": SYNTHETIC_CREDENTIAL_ID,
        "kdf": 0,
        "kdf_iterations": SYNTHETIC_KDF_ITERATIONS,
        "kdf_memory": None,
        "kdf_parallelism": None,
        "enc_user_key": enc_user_key,
        "enc_private_key": None,
        "last_sync": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "folders": folders,
        "organizations": [],
        "collections": [],
        "ciphers": ciphers,
    }

    data_file = vault_dir / "data.json"
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    fd = os.open(data_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)

    cfg_dir = config_dir / "omawarden"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(
        json.dumps({"check_updates": False, "auto_lock_minutes": 60}),
        encoding="utf-8",
    )

    return {
        "cipher_count": cipher_count,
        "folder_count": len(folders),
        "type_counts": type_counts,
        "data_file_bytes": len(raw),
        "sample_login_id": login_ids[0] if login_ids else None,
        "sample_totp_id": totp_ids[0] if totp_ids else None,
    }


def read_proc_rss_mb(pid: int) -> float:
    status_path = Path(f"/proc/{pid}/status")
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("VmRSS:"):
            kb = int(line.split()[1])
            return round(kb / 1024.0, 2)
    return 0.0


def read_smaps_metrics(pid: int) -> dict[str, float]:
    """Read RSS, PSS, Pss_Anon from smaps_rollup and [heap] RSS from smaps."""
    rollup: dict[str, float] = {}
    rollup_path = Path(f"/proc/{pid}/smaps_rollup")
    for line in rollup_path.read_text(encoding="utf-8").splitlines():
        for key in ("Rss:", "Pss:", "Pss_Anon:"):
            if line.startswith(key):
                rollup[key[:-1]] = round(int(line.split()[1]) / 1024.0, 2)

    heap_kb = 0
    smaps_path = Path(f"/proc/{pid}/smaps")
    in_heap = False
    for line in smaps_path.read_text(encoding="utf-8").splitlines():
        if "-" in line and ("/" in line or "[" in line or line.endswith(" 0")):
            in_heap = line.rstrip().endswith("[heap]")
        elif in_heap and line.startswith("Rss:"):
            heap_kb += int(line.split()[1])
            in_heap = False

    return {
        "rss_mb": rollup.get("Rss", 0.0),
        "pss_mb": rollup.get("Pss", 0.0),
        "pss_anon_mb": rollup.get("Pss_Anon", 0.0),
        "heap_mb": round(heap_kb / 1024.0, 2),
    }


def sample_memory_series(pid: int, count: int = 3, interval_s: float = 2.0) -> dict[str, Any]:
    samples = []
    for idx in range(count):
        if idx > 0:
            time.sleep(interval_s)
        samples.append(read_smaps_metrics(pid))
    return {
        "samples": samples,
        "rss_mb": round(statistics.median(s["rss_mb"] for s in samples), 2),
        "pss_mb": round(statistics.median(s["pss_mb"] for s in samples), 2),
        "pss_anon_mb": round(statistics.median(s["pss_anon_mb"] for s in samples), 2),
        "heap_mb": round(statistics.median(s["heap_mb"] for s in samples), 2),
    }


def read_proc_cpu_ticks(pid: int) -> int:
    stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    after_comm = stat.rsplit(")", 1)[1].split()
    utime = int(after_comm[11])
    stime = int(after_comm[12])
    return utime + stime


def measure_idle_cpu_percent(pid: int, duration_s: float = 4.0) -> float:
    clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
    t0 = time.monotonic()
    ticks0 = read_proc_cpu_ticks(pid)
    time.sleep(duration_s)
    t1 = time.monotonic()
    ticks1 = read_proc_cpu_ticks(pid)
    elapsed = max(t1 - t0, 1e-6)
    cpu_seconds = (ticks1 - ticks0) / float(clk_tck)
    return round((cpu_seconds / elapsed) * 100.0, 3)


def send_socket_request(sock_path: Path, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
    req = dict(payload)
    if token and "token" not in req:
        req["token"] = token
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(15.0)
        s.connect(str(sock_path))
        s.sendall((json.dumps(req, separators=(",", ":")) + "\n").encode("utf-8"))
        chunks: list[bytes] = []
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\n" in chunk:
                break
        line = b"".join(chunks).split(b"\n", 1)[0]
        return json.loads(line.decode("utf-8"))


@dataclass
class IsolatedEnv:
    root: Path
    runtime_dir: Path
    data_dir: Path
    config_dir: Path
    socket_path: Path
    env: dict[str, str]
    daemon_proc: subprocess.Popen[bytes] | None = None
    daemon_token: str | None = None


def _resolve_wayland_display(base_env: dict[str, str]) -> str | None:
    wd = base_env.get("WAYLAND_DISPLAY")
    if not wd:
        return None
    if os.path.isabs(wd):
        return wd
    host_runtime = base_env.get("XDG_RUNTIME_DIR")
    if host_runtime:
        candidate = os.path.join(host_runtime, wd)
        if os.path.exists(candidate):
            return candidate
    return wd


def _terminate_proc(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=3.0)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=3.0)
        except Exception:
            pass


@contextmanager
def isolated_daemon_session(omawarden_bin: str, cipher_count: int, unlock: bool = True):
    with tempfile.TemporaryDirectory(prefix="omawarden-bench-") as tmp:
        root = Path(tmp)
        runtime_dir = root / "runtime"
        data_dir = root / "data"
        config_dir = root / "config"
        runtime_dir.mkdir(mode=0o700)
        os.chmod(runtime_dir, 0o700)
        data_dir.mkdir(mode=0o700)
        config_dir.mkdir(mode=0o700)

        seed_meta = seed_synthetic_vault(data_dir, config_dir, cipher_count)

        env = os.environ.copy()
        abs_wayland = _resolve_wayland_display(env)
        env["XDG_RUNTIME_DIR"] = str(runtime_dir)
        env["XDG_DATA_HOME"] = str(data_dir)
        env["XDG_CONFIG_HOME"] = str(config_dir)
        env["OMAWARDEN_DATA_DIR"] = str(data_dir / "omawarden")
        env["OMAWARDEN_CONFIG_DIR"] = str(config_dir / "omawarden")
        env["OMA_KEYRING_PROVIDER"] = "mock"
        env["OMA_CLIPBOARD_PROVIDER"] = "mock"
        env["OMA_DAEMON_BIN"] = omawarden_bin
        env["OMA_DAEMON_LAUNCH_STRATEGY"] = "disabled"
        if abs_wayland:
            env["WAYLAND_DISPLAY"] = abs_wayland

        socket_path = runtime_dir / "omawarden.sock"
        daemon_env = env.copy()
        daemon_env.pop("OMA_DAEMON_LAUNCH_STRATEGY", None)

        proc = subprocess.Popen(
            [omawarden_bin, "daemon", "--auto-lock", "60"],
            env=daemon_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        session = IsolatedEnv(
            root=root,
            runtime_dir=runtime_dir,
            data_dir=data_dir,
            config_dir=config_dir,
            socket_path=socket_path,
            env=env,
            daemon_proc=proc,
        )
        try:
            deadline = time.monotonic() + 10.0
            while not socket_path.exists():
                if proc.poll() is not None:
                    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                    raise RuntimeError(f"Isolated daemon exited early ({proc.returncode}): {stderr}")
                if time.monotonic() > deadline:
                    raise TimeoutError("Timed out waiting for isolated omawarden.sock")
                time.sleep(0.05)

            token_file = runtime_dir / "omawarden.token"
            if token_file.exists():
                session.daemon_token = token_file.read_text(encoding="utf-8").strip()

            unlock_ms = 0.0
            if unlock:
                t0 = time.perf_counter()
                res = subprocess.run(
                    [omawarden_bin, "auth", "unlock"],
                    input=SYNTHETIC_PASSWORD + "\n",
                    text=True,
                    capture_output=True,
                    env=env,
                    timeout=30,
                )
                unlock_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                if res.returncode != 0:
                    raise RuntimeError(f"Offline unlock failed: {res.stdout}\n{res.stderr}")

            yield session, seed_meta, unlock_ms
        finally:
            _terminate_proc(proc)
            if proc.stderr:
                proc.stderr.close()


def bench_ipc(
    session: IsolatedEnv,
    omawarden_bin: str,
    seed_meta: dict[str, Any],
    iterations: int,
) -> dict[str, Any]:
    """Compare CLI subprocess path (Overlay) vs direct Unix socket path (App)."""
    cli_list_ms: list[float] = []
    cli_status_ms: list[float] = []
    cli_totp_ms: list[float] = []
    cli_get_ms: list[float] = []
    sock_list_ms: list[float] = []
    sock_status_ms: list[float] = []
    sock_totp_ms: list[float] = []
    sock_get_ms: list[float] = []

    json_bytes = 0
    returned_count = 0

    for _ in range(iterations):
        t0 = time.perf_counter()
        p = subprocess.run(
            [omawarden_bin, "vault", "list"],
            env=session.env,
            capture_output=True,
            timeout=30,
        )
        elapsed = (time.perf_counter() - t0) * 1000.0
        if p.returncode != 0:
            raise RuntimeError(f"CLI vault list failed: {p.stderr.decode('utf-8', errors='replace')}")
        cli_list_ms.append(elapsed)
        json_bytes = len(p.stdout)
        parsed = json.loads(p.stdout)
        if isinstance(parsed, dict) and "data" in parsed:
            returned_count = len(parsed["data"])
        elif isinstance(parsed, list):
            returned_count = len(parsed)

    for _ in range(iterations):
        t0 = time.perf_counter()
        resp = send_socket_request(session.socket_path, {"action": "list"}, session.daemon_token)
        elapsed = (time.perf_counter() - t0) * 1000.0
        if isinstance(resp, dict) and resp.get("ok") is False:
            raise RuntimeError(f"Socket list failed: {resp}")
        if not isinstance(resp, (list, dict)):
            raise RuntimeError(f"Unexpected socket list response: {type(resp)}")
        sock_list_ms.append(elapsed)

    for _ in range(iterations):
        t0 = time.perf_counter()
        p = subprocess.run(
            [omawarden_bin, "auth", "status"],
            env=session.env,
            capture_output=True,
            timeout=15,
        )
        cli_status_ms.append((time.perf_counter() - t0) * 1000.0)
        if p.returncode != 0:
            raise RuntimeError(f"CLI auth status failed: {p.stderr.decode('utf-8', errors='replace')}")

    for _ in range(iterations):
        t0 = time.perf_counter()
        resp = send_socket_request(
            session.socket_path, {"action": "status", "touch": False}, session.daemon_token
        )
        sock_status_ms.append((time.perf_counter() - t0) * 1000.0)
        if isinstance(resp, dict) and resp.get("ok") is False:
            raise RuntimeError(f"Socket status failed: {resp}")

    sample_totp_id = seed_meta.get("sample_totp_id")
    if sample_totp_id:
        for _ in range(iterations):
            t0 = time.perf_counter()
            p = subprocess.run(
                [omawarden_bin, "totp", sample_totp_id],
                env=session.env,
                capture_output=True,
                timeout=15,
            )
            cli_totp_ms.append((time.perf_counter() - t0) * 1000.0)
            if p.returncode != 0:
                raise RuntimeError(f"CLI totp failed: {p.stderr.decode('utf-8', errors='replace')}")

        for _ in range(iterations):
            t0 = time.perf_counter()
            resp = send_socket_request(
                session.socket_path, {"action": "totp", "id": sample_totp_id}, session.daemon_token
            )
            sock_totp_ms.append((time.perf_counter() - t0) * 1000.0)
            if isinstance(resp, dict) and resp.get("ok") is False:
                raise RuntimeError(f"Socket totp failed: {resp}")

    sample_login_id = seed_meta.get("sample_login_id")
    if sample_login_id:
        for _ in range(iterations):
            t0 = time.perf_counter()
            p = subprocess.run(
                [omawarden_bin, "vault", "get", sample_login_id],
                env=session.env,
                capture_output=True,
                timeout=15,
            )
            cli_get_ms.append((time.perf_counter() - t0) * 1000.0)
            if p.returncode != 0:
                raise RuntimeError(f"CLI vault get failed: {p.stderr.decode('utf-8', errors='replace')}")

        for _ in range(iterations):
            t0 = time.perf_counter()
            resp = send_socket_request(
                session.socket_path, {"action": "vault_get", "target": sample_login_id}, session.daemon_token
            )
            sock_get_ms.append((time.perf_counter() - t0) * 1000.0)
            if isinstance(resp, dict) and resp.get("ok") is False:
                raise RuntimeError(f"Socket get failed: {resp}")

    # Measure isolated peak RSS of a single `omawarden vault list` invocation
    rss_probe = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import resource, subprocess, sys; "
                "subprocess.run([sys.argv[1], 'vault', 'list'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True); "
                "print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)"
            ),
            omawarden_bin,
        ],
        env=session.env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    cli_peak_rss_mb = (
        round(int(rss_probe.stdout.strip()) / 1024.0, 2)
        if rss_probe.returncode == 0 and rss_probe.stdout.strip().isdigit()
        else 0.0
    )

    return {
        "returned_count": returned_count,
        "json_bytes": json_bytes,
        "cli_list_peak_rss_mb": cli_peak_rss_mb,
        "cli_list_ms": summarize_ms(cli_list_ms),
        "socket_list_ms": summarize_ms(sock_list_ms),
        "cli_status_ms": summarize_ms(cli_status_ms),
        "socket_status_ms": summarize_ms(sock_status_ms),
        "cli_totp_ms": summarize_ms(cli_totp_ms),
        "socket_totp_ms": summarize_ms(sock_totp_ms),
        "cli_get_ms": summarize_ms(cli_get_ms),
        "socket_get_ms": summarize_ms(sock_get_ms),
    }


def bench_app_filter_micro(vault_json_bytes: bytes) -> dict[str, Any]:
    """Benchmark Omawarden App's in-memory fuzzy filter algorithm in Node/Bun."""
    runtime = shutil.which("bun") or shutil.which("node")
    if not runtime:
        return {}
    js_script = r"""
const fs = require("fs");
const raw = JSON.parse(fs.readFileSync(0, "utf8"));
const list = Array.isArray(raw) ? raw : (raw.data || []);
const rows = list.map((item) => ({
  id: item.id,
  type: item.type,
  title: item.name || "",
  subtitle: (item.login && item.login.username) || (item.card && item.card.brand) || "",
  organization: item.organizationName || "",
  folder: item.folderName || "",
  favorite: !!item.favorite,
}));

function fuzzyScore(query, haystack) {
  if (!query) return 0;
  const q = query.toLowerCase();
  const h = haystack.toLowerCase();
  let qi = 0;
  for (let hi = 0; hi < h.length && qi < q.length; hi++) {
    if (h.charCodeAt(hi) === q.charCodeAt(qi)) qi++;
  }
  return qi === q.length ? qi : null;
}

function filterRows(items, queryText) {
  const q = queryText.trim();
  if (!q) return items;
  const kept = [];
  for (const row of items) {
    const haystack = `${row.title} ${row.subtitle} ${row.organization} ${row.folder}`;
    if (fuzzyScore(q, haystack) === null) continue;
    kept.push(row);
  }
  return kept;
}

const queries = ["github", "bank", "recovery", "zzzz-nomatch", ""];
const out = {};
for (const q of queries) {
  const runs = [];
  for (let r = 0; r < 15; r++) {
    const t0 = performance.now();
    const res = filterRows(rows, q);
    const dt = performance.now() - t0;
    if (res.length < 0) throw new Error("unreachable");
    runs.push(Number(dt.toFixed(3)));
  }
  out[q === "" ? "<empty>" : q] = runs;
}
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(
        [runtime, "-e", js_script],
        input=vault_json_bytes,
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return {}
    raw_timings = json.loads(proc.stdout.decode("utf-8"))
    return {k: summarize_ms(v) for k, v in raw_timings.items()}


def _create_overlay_harness_dir(overlay_repo: Path, mode: str) -> Path:
    """Create a temporary Quickshell directory hosting either empty shell or Overlay."""
    harness_dir = Path(tempfile.mkdtemp(prefix=f"qs-bench-{mode}-"))
    if mode == "empty":
        (harness_dir / "shell.qml").write_text(
            """import QtQuick
import Quickshell

ShellRoot {
    FloatingWindow {
        id: win
        visible: true
        implicitWidth: 880
        implicitHeight: 560
        color: "#1e1e2e"
        Text {
            anchors.centerIn: parent
            text: "Empty Quickshell Baseline"
            color: "#cdd6f4"
        }
        Component.onCompleted: console.log("BENCH_READY " + Date.now())
    }
}
""",
            encoding="utf-8",
        )
        return harness_dir

    # Symlink OmarchyBitwarden.qml and components/ plus Commons (for qs.Commons)
    os.symlink(overlay_repo / "OmarchyBitwarden.qml", harness_dir / "OmarchyBitwarden.qml")
    os.symlink(overlay_repo / "components", harness_dir / "components")
    os.symlink(overlay_repo / "tests" / "stubs" / "qs" / "Commons", harness_dir / "Commons")

    hide_after_load = "true" if mode == "hidden" else "false"
    (harness_dir / "shell.qml").write_text(
        f"""import QtQuick
import Quickshell

ShellRoot {{
    property double bootMs: Date.now()
    property double openMs: 0
    property bool benchRan: false

    Timer {{
        id: openTimer
        interval: 350
        repeat: false
        onTriggered: {{
            openMs = Date.now()
            overlay.opened = true
        }}
    }}

    property var host: OmarchyBitwarden {{
        id: overlay
        manifest: ({{ id: "icyleaf.bitwarden", version: "0.20.0" }})
        lastSyncTime: Date.now()
        onRawVaultItemsChanged: {{
            if (!benchRan && overlay.rawVaultItems && overlay.rawVaultItems.length > 0) {{
                benchRan = true
                const loadMs = Date.now() - (openMs > 0 ? openMs : bootMs)
                console.log("BENCH_LOADED count=" + overlay.rawVaultItems.length + " ms=" + loadMs)

                const queries = ["github", "bank", "recovery", "zzzz-nomatch", ""]
                const timings = {{}}
                for (let qIdx = 0; qIdx < queries.length; qIdx++) {{
                    const q = queries[qIdx]
                    const runs = []
                    for (let r = 0; r < 10; r++) {{
                        overlay.searchQuery = q
                        const t0 = Date.now()
                        overlay.filterVaultItems(true)
                        const dt = Date.now() - t0
                        runs.push(dt)
                    }}
                    timings[q === "" ? "<empty>" : q] = runs
                }}
                console.log("BENCH_FILTER " + JSON.stringify(timings))

                const toggleRuns = []
                for (let t = 0; t < 5; t++) {{
                    overlay.opened = false
                    const ts = Date.now()
                    overlay.opened = true
                    toggleRuns.push(Date.now() - ts)
                }}
                console.log("BENCH_TOGGLE " + JSON.stringify(toggleRuns))

                if ({hide_after_load}) {{
                    overlay.opened = false
                    console.log("BENCH_HIDDEN " + (Date.now() - bootMs))
                }}
            }}
        }}
        Component.onCompleted: {{
            console.log("BENCH_READY " + (Date.now() - bootMs))
            openTimer.start()
        }}
    }}
}}
""",
        encoding="utf-8",
    )
    return harness_dir


def bench_overlay_gui(
    qs_bin: str,
    overlay_repo: Path,
    env: dict[str, str],
    mode: str,
    sample_count: int = 3,
    settle_s: float = 3.0,
) -> dict[str, Any]:
    """Launch a fresh standalone Quickshell process and sample memory/timings."""
    harness_dir = _create_overlay_harness_dir(overlay_repo, mode)
    qs_env = env.copy()
    qs_env["QML_IMPORT_PATH"] = str(harness_dir)
    proc = subprocess.Popen(
        [qs_bin, "-n", "-p", str(harness_dir)],
        env=qs_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    markers: dict[str, Any] = {}
    try:
        # Wait for startup / vault load
        deadline = time.monotonic() + (25.0 if mode in ("unlocked", "hidden") else 8.0)
        assert proc.stdout is not None
        os.set_blocking(proc.stdout.fileno(), False)
        buf = ""
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            try:
                chunk = proc.stdout.read()
            except BlockingIOError:
                chunk = None
            if chunk:
                buf += chunk
                for line in chunk.splitlines():
                    if "BENCH_READY" in line:
                        markers["ready_line"] = line.strip()
                    elif "BENCH_LOADED" in line:
                        markers["loaded_line"] = line.strip()
                    elif "BENCH_HIDDEN" in line:
                        markers["hidden_line"] = line.strip()
                    elif "BENCH_FILTER" in line:
                        raw = line.split("BENCH_FILTER", 1)[1].strip()
                        try:
                            markers["filter_ms"] = json.loads(raw)
                        except json.JSONDecodeError:
                            markers["filter_raw"] = raw
                    elif "BENCH_TOGGLE" in line:
                        raw = line.split("BENCH_TOGGLE", 1)[1].strip()
                        try:
                            markers["toggle_ms"] = json.loads(raw)
                        except json.JSONDecodeError:
                            pass
            if mode == "unlocked" and "filter_ms" in markers:
                break
            if mode == "hidden" and "hidden_line" in markers:
                break
            if mode not in ("unlocked", "hidden") and "ready_line" in markers:
                break
            time.sleep(0.1)

        time.sleep(settle_s)
        if proc.poll() is not None:
            raise RuntimeError(f"qs ({mode}) exited early ({proc.returncode}): {buf[-1000:]}")

        mem = sample_memory_series(proc.pid, count=sample_count, interval_s=2.0)
        idle_cpu = measure_idle_cpu_percent(proc.pid, duration_s=3.0)
        return {
            "mode": mode,
            "geometry": OVERLAY_DEFAULT_GEOMETRY,
            "memory": mem,
            "idle_cpu_pct": idle_cpu,
            "markers": markers,
        }
    finally:
        _terminate_proc(proc)
        if proc.stdout:
            proc.stdout.close()
        shutil.rmtree(harness_dir, ignore_errors=True)


def bench_app_gui(
    app_bin: Path,
    env: dict[str, str],
    mode: str,
    sample_count: int = 3,
    settle_s: float = 4.0,
) -> dict[str, Any]:
    """Launch a fresh Omawarden App Release process and sample memory/idle CPU."""
    proc = subprocess.Popen(
        [str(app_bin), "--window-size", DEFAULT_WINDOW_GEOMETRY],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        time.sleep(settle_s)
        if proc.poll() is not None:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"omawarden-app ({mode}) exited early ({proc.returncode}): {err[-1000:]}")
        mem = sample_memory_series(proc.pid, count=sample_count, interval_s=2.0)
        idle_cpu = measure_idle_cpu_percent(proc.pid, duration_s=3.0)
        return {
            "mode": mode,
            "geometry": DEFAULT_WINDOW_GEOMETRY,
            "memory": mem,
            "idle_cpu_pct": idle_cpu,
        }
    finally:
        _terminate_proc(proc)
        if proc.stderr:
            proc.stderr.close()


def collect_environment_info(omawarden_bin: str, overlay_repo: Path, app_repo: Path) -> dict[str, Any]:
    def run_out(cmd: list[str]) -> str:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            return r.stdout.strip()
        except Exception:
            return "unknown"

    cpu_model = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass

    ram_gib = 0.0
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                ram_gib = round(int(line.split()[1]) / (1024 * 1024), 1)
                break
    except Exception:
        pass

    monitors = run_out(["hyprctl", "monitors", "-j"])
    monitor_summary = []
    try:
        for m in json.loads(monitors):
            monitor_summary.append(
                {
                    "name": m.get("name"),
                    "width": m.get("width"),
                    "height": m.get("height"),
                    "scale": m.get("scale"),
                    "refreshRate": m.get("refreshRate"),
                }
            )
    except Exception:
        pass

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "cpu": cpu_model,
        "cpu_cores": os.cpu_count(),
        "ram_gib": ram_gib,
        "kernel": platform.release(),
        "omawarden_version": run_out([omawarden_bin, "--version"]),
        "quickshell_version": run_out(["qs", "--version"]),
        "overlay_commit": run_out(["git", "-C", str(overlay_repo), "rev-parse", "--short", "HEAD"]),
        "app_commit": run_out(["git", "-C", str(app_repo), "rev-parse", "--short", "HEAD"]),
        "monitors": monitor_summary,
    }


def _resolve_app_binary(app_repo: Path) -> Path:
    candidates = [
        app_repo / ".nsh" / "out" / "Omawarden" / "Omawarden",
        app_repo / ".nsh" / "out" / "omawarden-app" / "omawardenapp",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def collect_static_footprint(omawarden_bin: str, overlay_repo: Path, app_repo: Path) -> dict[str, Any]:
    def dir_size_bytes(path: Path) -> int:
        total = 0
        if not path.exists():
            return 0
        for p in path.rglob("*"):
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
        return total

    overlay_qml_bytes = (overlay_repo / "OmarchyBitwarden.qml").stat().st_size if (overlay_repo / "OmarchyBitwarden.qml").exists() else 0
    overlay_components_bytes = dir_size_bytes(overlay_repo / "components")
    overlay_manifest_bytes = (overlay_repo / "manifest.json").stat().st_size if (overlay_repo / "manifest.json").exists() else 0
    overlay_total = overlay_qml_bytes + overlay_components_bytes + overlay_manifest_bytes

    app_bin = _resolve_app_binary(app_repo)
    app_pkg_dir = app_bin.parent
    app_tarball = app_repo / ".nsh" / "out" / f"{app_pkg_dir.name}.tar.gz"
    app_bin_bytes = app_bin.stat().st_size if app_bin.exists() else 0
    app_pkg_bytes = dir_size_bytes(app_pkg_dir) if app_pkg_dir.exists() else 0
    app_tarball_bytes = app_tarball.stat().st_size if app_tarball.exists() else 0

    engine_bin_bytes = Path(omawarden_bin).stat().st_size if Path(omawarden_bin).exists() else 0

    return {
        "omawarden_cli_engine_mb": round(engine_bin_bytes / (1024 * 1024), 2),
        "overlay_plugin_kb": round(overlay_total / 1024.0, 1),
        "app_binary_mb": round(app_bin_bytes / (1024 * 1024), 2),
        "app_package_dir_mb": round(app_pkg_bytes / (1024 * 1024), 2),
        "app_tarball_mb": round(app_tarball_bytes / (1024 * 1024), 2),
    }


@contextmanager
def hyprland_silent_workspace(workspace: str | None):
    """Route benchmark GUI windows silently to a dedicated Hyprland workspace."""
    if not workspace or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or not shutil.which("hyprctl"):
        yield False
        return

    rule_var = f"omawarden_bench_rule_{os.getpid()}"
    rule_name = f"omawarden-bench-{os.getpid()}"
    class_regex = "(org.quickshell.*|quickshell|qs|org.qt-project.qml.*|Omawarden|com.icyleaf.omawarden|nsh-app-.*)"
    eval_expr = (
        f'if {rule_var} then {rule_var}:set_enabled(false) end; '
        f'{rule_var} = hl.window_rule({{ match = {{ class = "{class_regex}" }}, '
        f'workspace = "{workspace} silent", no_initial_focus = true }})'
    )
    res = subprocess.run(
        ["hyprctl", "eval", eval_expr],
        capture_output=True,
        text=True,
        timeout=5,
    )
    out = (res.stdout or "").strip().lower()
    mode = None
    if res.returncode == 0 and out == "ok":
        mode = "eval"
    else:
        rule_spec = f"name {rule_name}, match:class ^{class_regex}$, workspace {workspace} silent, no_initial_focus on"
        res2 = subprocess.run(
            ["hyprctl", "keyword", "windowrule", rule_spec],
            capture_output=True,
            text=True,
            timeout=5,
        )
        out2 = (res2.stdout or "").strip().lower()
        if res2.returncode == 0 and "error" not in out2 and "invalid" not in out2 and "can't work" not in out2:
            mode = "keyword"
        else:
            raise RuntimeError(
                f"Failed to register silent Hyprland rule for workspace '{workspace}': "
                f"eval={res.stdout.strip()!r} keyword={res2.stdout.strip()!r}"
            )

    try:
        yield True
    finally:
        if mode == "eval":
            subprocess.run(
                ["hyprctl", "eval", f"if {rule_var} then {rule_var}:set_enabled(false); {rule_var} = nil end"],
                capture_output=True,
                text=True,
                timeout=5,
            )
        elif mode == "keyword":
            subprocess.run(
                ["hyprctl", "keyword", f"windowrule[{rule_name}]:enable", "false"],
                capture_output=True,
                text=True,
                timeout=5,
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark Overlay vs. Omawarden App.")
    parser.add_argument("--smoke", action="store_true", help="Fast smoke test (10 ciphers, 2 iterations).")
    parser.add_argument("--skip-gui", action="store_true", help="Skip GUI window benchmarks (daemon/IPC only).")
    parser.add_argument(
        "--workspace",
        type=str,
        default="special:bench",
        help="Hyprland workspace for silent GUI rendering without stealing focus (default: special:bench).",
    )
    parser.add_argument("--scales", type=str, default="", help="Comma-separated cipher counts (default: 100,1000,5000).")
    parser.add_argument("--iterations", type=int, default=7, help="IPC benchmark iterations per metric.")
    parser.add_argument("--overlay-repo", type=Path, default=DEFAULT_OVERLAY_REPO)
    parser.add_argument("--app-repo", type=Path, default=DEFAULT_APP_REPO)
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path.")
    args = parser.parse_args(argv)

    omawarden_bin = shutil.which("omawarden")
    if not omawarden_bin:
        raise SystemExit("omawarden binary not found in PATH")

    if args.smoke:
        scales = [10]
        iterations = 2
        mem_samples = 1
    elif args.scales:
        scales = [int(x.strip()) for x in args.scales.split(",") if x.strip()]
        iterations = args.iterations
        mem_samples = 3
    else:
        scales = list(DEFAULT_SCALES)
        iterations = args.iterations
        mem_samples = 3

    results: dict[str, Any] = {
        "environment": collect_environment_info(omawarden_bin, args.overlay_repo, args.app_repo),
        "static_footprint": collect_static_footprint(omawarden_bin, args.overlay_repo, args.app_repo),
        "baselines": {},
        "scales": {},
    }

    qs_bin = shutil.which("qs") or shutil.which("quickshell")
    app_bin = _resolve_app_binary(args.app_repo)

    with hyprland_silent_workspace(None if args.skip_gui else (args.workspace or None)):
        if not args.skip_gui:
            if qs_bin:
                with isolated_daemon_session(omawarden_bin, scales[0], unlock=False) as (sess, _, _):
                    results["baselines"]["qs_empty"] = bench_overlay_gui(
                        qs_bin, args.overlay_repo, sess.env, "empty", sample_count=mem_samples, settle_s=2.5
                    )
                with isolated_daemon_session(omawarden_bin, scales[0], unlock=False) as (sess, _, _):
                    results["baselines"]["overlay_locked"] = bench_overlay_gui(
                        qs_bin, args.overlay_repo, sess.env, "locked", sample_count=mem_samples, settle_s=3.0
                    )
            if app_bin.exists():
                with isolated_daemon_session(omawarden_bin, scales[0], unlock=False) as (sess, _, _):
                    results["baselines"]["app_locked"] = bench_app_gui(
                        app_bin, sess.env, "locked", sample_count=mem_samples, settle_s=4.0
                    )

        for scale in scales:
            with isolated_daemon_session(omawarden_bin, scale, unlock=True) as (session, seed_meta, unlock_ms):
                daemon_pid = session.daemon_proc.pid if session.daemon_proc else None
                daemon_rss = read_proc_rss_mb(daemon_pid) if daemon_pid else 0.0
                ipc_stats = bench_ipc(session, omawarden_bin, seed_meta, iterations=iterations)
                daemon_rss_after = read_proc_rss_mb(daemon_pid) if daemon_pid else 0.0

                vault_list_raw = subprocess.run(
                    [omawarden_bin, "vault", "list"],
                    env=session.env,
                    capture_output=True,
                    timeout=30,
                    check=True,
                ).stdout
                app_filter_micro = bench_app_filter_micro(vault_list_raw)

                scale_entry: dict[str, Any] = {
                    "vault": {
                        "cipher_count": seed_meta["cipher_count"],
                        "folder_count": seed_meta["folder_count"],
                        "type_counts": seed_meta["type_counts"],
                        "data_file_bytes": seed_meta["data_file_bytes"],
                        "json_bytes": ipc_stats["json_bytes"],
                    },
                    "daemon": {
                        "pid": daemon_pid,
                        "unlock_ms": unlock_ms,
                        "rss_mb": daemon_rss_after or daemon_rss,
                    },
                    "ipc": ipc_stats,
                    "app_filter_micro_ms": app_filter_micro,
                }

                if not args.skip_gui:
                    if qs_bin:
                        scale_entry["overlay_unlocked"] = bench_overlay_gui(
                            qs_bin, args.overlay_repo, session.env, "unlocked", sample_count=mem_samples, settle_s=3.0
                        )
                        scale_entry["overlay_hidden"] = bench_overlay_gui(
                            qs_bin, args.overlay_repo, session.env, "hidden", sample_count=mem_samples, settle_s=3.0
                        )
                    if app_bin.exists():
                        scale_entry["app_unlocked"] = bench_app_gui(
                            app_bin, session.env, "unlocked", sample_count=mem_samples, settle_s=4.0
                        )

                results["scales"][str(scale)] = scale_entry

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
