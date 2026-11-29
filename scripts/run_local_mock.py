"""Run the built web UI, API, and Mock worker with an isolated local database."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

from redis import Redis
from redis.exceptions import RedisError


ROOT = Path(__file__).resolve().parents[1]


def port_is_free(port: int) -> bool:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def database_is_ready(base_url: str) -> bool:
    try:
        with urlopen(f"{base_url}/api/v1/health/db", timeout=1) as response:
            return response.status == 200
    except (URLError, TimeoutError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18086)
    parser.add_argument("--redis-port", type=int, default=16383, help="Dedicated local Redis instance")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "local-mock")
    args = parser.parse_args()
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        parser.error("Build the frontend first (npm run build in frontend).")
    if not port_is_free(args.port):
        parser.error(f"Port {args.port} is already in use.")

    redis_url = f"redis://127.0.0.1:{args.redis_port}/0"
    redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        redis.ping()
        previous_workers = redis.smembers("rq:workers:recon")
    except RedisError as error:
        parser.error(f"Start a dedicated local Redis on port {args.redis_port} first. {error}")

    data = args.data_dir.resolve()
    data.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "RECON_ENV_FILE": str(data / ".env"),
        "RECON_MODE": "mock",
        "RECON_USE_GPU": "0",
        "DATABASE_URL": f"sqlite:///{(data / 'mock.db').as_posix()}",
        "DATA_DIR": str(data / "files"),
        "SCRATCH_DIR": str(data / "scratch"),
        "REDIS_URL": redis_url,
        "PYTHONUNBUFFERED": "1",
        "PYTHONUTF8": "1",
    }
    base_url = f"http://127.0.0.1:{args.port}"
    processes: list[tuple[str, subprocess.Popen]] = []
    commands = {
        "api": ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(args.port)],
        "worker": ["-m", "app.workers.rq_worker"],
    }
    try:
        for name, command in commands.items():
            with (data / f"{name}.log").open("wb") as log:
                process = subprocess.Popen(
                    [sys.executable, *command], cwd=ROOT / "backend", env=env,
                    stdout=log, stderr=subprocess.STDOUT,
                )
            processes.append((name, process))

        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            for name, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} stopped. See {data / (name + '.log')}")
            if database_is_ready(base_url) and (redis.smembers("rq:workers:recon") - previous_workers):
                print(f"Local Mock workspace ready at {base_url}", flush=True)
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(f"API or worker did not become ready. See logs in {data}")

        while all(process.poll() is None for _, process in processes):
            time.sleep(0.5)
        raise RuntimeError(f"A local process stopped. See logs in {data}")
    except KeyboardInterrupt:
        return 0
    except (OSError, RedisError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        for _, process in reversed(processes):
            if process.poll() is not None:
                continue
            if os.name == "nt":
                # The venv's Windows python launcher can spawn a separate interpreter.
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                )
            else:
                process.terminate()
        for _, process in reversed(processes):
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
