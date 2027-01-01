#!/usr/bin/env python3
"""Run the Blood round trip against an isolated, loopback-only Lore 0.16.0."""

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


def configure(run):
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
    (config / "local.toml").write_text(f"""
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
""")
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


def main():
    scratch = BUILD / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        run = Path(directory)
        binary = server_binary(run)
        env = dict(os.environ, PATH=f"{Path.home()}/.blood/bin:{os.environ['PATH']}")
        client = run / "integration"
        subprocess.run(["blood", "build", "integration.main", "-o", client], cwd=ROOT, env=env, check=True)
        (run / "lib").mkdir()
        shutil.copy2(ROOT / "lore/vendor/lib/liblore.dylib", run / "lib")
        config, port, health = configure(run)
        for name in ("server", "client", "tmp"):
            (run / name).mkdir()
        env.update(HOME=str(run / "server"), TMPDIR=f"{run}/tmp/", NO_PROXY=HOST)
        with (run / "server.log").open("w+") as log:
            server = subprocess.Popen([binary, "--config", config], cwd=run, env=env,
                                      stdout=log, stderr=subprocess.STDOUT)
            try:
                wait_ready(server, health)
                print(f"loreserver 0.16.0 ready on {HOST}:{port}", flush=True)
                env["HOME"] = str(run / "client")
                subprocess.run([client, run, str(port)], cwd=run, env=env, timeout=120, check=True)
                stop(server)
                print("loreserver stopped", flush=True)
                subprocess.run([client, run, str(port), "stopped"], cwd=run, env=env, timeout=120, check=True)
            except BaseException:
                log.seek(0)
                print(log.read()[-4000:], file=sys.stderr)
                raise
            finally:
                stop(server)


if __name__ == "__main__":
    main()
