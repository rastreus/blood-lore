#!/usr/bin/env python3
"""Run the Blood round trip against isolated, loopback-only Lore 0.16.0 servers, one of which checks tokens."""

import concurrent.futures
import contextlib
import hashlib
import http.client
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tests/integration"))
import identity  # noqa: E402

BUILD = ROOT / "build"
HOST = "127.0.0.1"
ASSET = "loreserver-v0.16.0-aarch64-apple-darwin.tar.gz"
# Same release and digest as lore-swift/Scripts/fetch-loreserver.sh.
SHA256 = "d1b34e49ed2e888c38aae05e5e8bb8139525ecf2682195aed9a57041a66bf0ce"


def server_binary(run):
    archive = Path(os.environ.get("LORESERVER_ARCHIVE", BUILD / ASSET))
    if not archive.is_file():
        sys.exit(f"Missing {archive}. Set LORESERVER_ARCHIVE to the local {ASSET}.")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        sys.exit(f"SHA-256 mismatch for {archive}")
    binary = run / "loreserver"
    with tarfile.open(archive) as release:
        member = next(m for m in release if m.isfile() and Path(m.name).name == "loreserver")
        with release.extractfile(member) as src, binary.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    binary.chmod(0o700)
    return binary


def configure(run, provider=None):
    with socket.socket() as grpc, socket.socket() as http_port, socket.socket(type=socket.SOCK_DGRAM) as quic:
        grpc.bind((HOST, 0))
        port = grpc.getsockname()[1]
        quic.bind((HOST, port))
        http_port.bind((HOST, 0))
        health = http_port.getsockname()[1]
    config = run / "config"
    config.mkdir()
    store = run / "store"
    store.mkdir()
    text = f"""
[server.quic]
host = "{HOST}"
port = {port}
[server.grpc]
host = "{HOST}"
port = {port}
[server.http]
host = "{HOST}"
port = {health}
[immutable_store.local]
path = "{store}"
[mutable_store.local]
path = "{store}"
"""
    if provider:
        text += f"""
[server.auth]
jwt_issuer = ["{provider.issuer}"]
jwt_audience = ["{identity.AUDIENCE}"]
[server.auth.jwk]
endpoint = "{provider.issuer}/jwks.json"
[server.auth.oidc]
client_id = "{identity.AUDIENCE}"
"""
    (config / "local.toml").write_text(text)
    return config, port, health


def wait_ready(server, port):
    deadline = time.monotonic() + 30
    while server.poll() is None and time.monotonic() < deadline:
        conn = http.client.HTTPConnection(HOST, port, timeout=1)
        try:
            conn.request("GET", "/health_check")
            if conn.getresponse().status == 200:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(0.1)
    sys.exit("loreserver failed its health check")


def stop(server):
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


@contextlib.contextmanager
def loreserver(build, run, name, env, provider=None):
    """Run a server with its own stores, and yield it, its port, and how to run the Blood client."""
    run = run / name
    for part in ("", "server", "client", "work", "tmp"):
        (run / part).mkdir()
    config, port, health = configure(run, provider)
    # Without the fallback Lore would put the token store's key in the login keychain.
    env = dict(env, TMPDIR=f"{run}/tmp/", NO_PROXY=HOST, LORE_AUTH_STORE="fallback")
    with (run / "server.log").open("w+") as log:
        server = subprocess.Popen([build / "loreserver", "--config", config], cwd=run, env=dict(env, HOME=str(run / "server")),
                                  stdout=log, stderr=subprocess.STDOUT)

        def client(*args):
            return subprocess.Popen([build / "integration", run / "work", str(port), *args], cwd=run,
                                    env=dict(env, HOME=str(run / "client")))
        try:
            wait_ready(server, health)
            print(f"loreserver 0.16.0 ({name}) ready on {HOST}:{port}", flush=True)
            yield server, run / "work", client
        except BaseException:
            log.seek(0)
            print(log.read()[-4000:], file=sys.stderr)
            raise
        finally:
            stop(server)


def finish(client):
    try:
        status = client.wait(timeout=120)
    finally:
        client.kill()
    if status:
        raise subprocess.CalledProcessError(status, client.args[3:] or "round trip")


def open_server(build, run, env):
    """A server that takes everyone, then none at all."""
    with loreserver(build, run, "open", env) as (server, _, client):
        finish(client())
        stop(server)
        print("loreserver (open) stopped", flush=True)
        finish(client("stopped"))


def auth_server(build, run, env):
    """A server that demands tokens from a provider of ours."""
    secrets = run / "tokens"
    secrets.mkdir(mode=0o700)
    provider = identity.Provider(secrets)
    provider.script = [{"subject": "dana"}, {"error": "access_denied"}, {"error": "expired_token"},
                       {"subject": "erin", "lifetime": -30}]
    for who in ("alice", "bob"):
        (secrets / who).write_text(provider.token(who))
    (secrets / "expired").write_text(provider.token("expired", lifetime=-30))
    body, _, signature = provider.token("forged").rpartition(".")
    (secrets / "forged").write_text(f"{body}.{signature[::-1]}")
    with loreserver(build, run, "auth", env, provider) as (server, work, client):
        finish(client("auth", secrets))
        revoked = sorted(token.split("-")[1] for token in provider.revoked)
        if revoked != ["erin"] or "refresh_token" not in provider.grants or provider.script:
            sys.exit(f"provider saw revocations {revoked}, grants {provider.grants}, {len(provider.script)} logins left")
        print("ok   log_out revoked erin's refresh token, and log_out_at left dana's alone", flush=True)
        restart = client("auth-restart")
        while restart.poll() is None and not (work / "watching").exists():
            time.sleep(0.05)
        stop(server)
        print("loreserver (auth) stopped", flush=True)
        finish(restart)


def main():
    scratch = BUILD / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        run = Path(directory)
        server_binary(run)
        env = dict(os.environ, PATH=f"{Path.home()}/.blood/bin:{os.environ['PATH']}")
        for key in ("LORE_GLOBAL_PATH", "LORE_USE_SERVICE", "LORE_SERVICE_EXECUTABLE", "LORE_AUTH_PATH"):
            env.pop(key, None)
        env["LORE_SERVICE_SOCKET"] = f"blood_lore_{run.name}"
        subprocess.run(["blood", "build", "integration.main", "-o", run / "integration"], cwd=ROOT, env=env, check=True)
        (run / "lib").mkdir()
        shutil.copy2(ROOT / "lore/vendor/lib/liblore.dylib", run / "lib")
        # Two servers that share nothing, so test them at the same time.
        with concurrent.futures.ThreadPoolExecutor() as pool:
            for check in [pool.submit(part, run, run, env) for part in (open_server, auth_server)]:
                check.result()


if __name__ == "__main__":
    main()
