"""Run the reversible health gate against a local-only release."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


@contextmanager
def release(build, ready=True):
    env = {**os.environ, "APP_HOST": "127.0.0.1", "APP_PORT": "0",
           "APP_READY": "1" if ready else "0", "BUILD_ID": build}
    with subprocess.Popen([sys.executable, str(ROOT / "app.py")], env=env, text=True, stdout=subprocess.PIPE) as child:
        try:
            port = int(child.stdout.readline())
            yield f"http://127.0.0.1:{port}"
        finally:
            if child.poll() is None:
                child.terminate()


def probe(url, expected_build):
    try:
        with urlopen(f"{url}/health", timeout=2) as response:
            payload = json.load(response)
            return response.status == 200 and payload == {"build": expected_build, "ready": True}, response.status
    except HTTPError as e:
        return False, e.code
    except (URLError, TimeoutError, ValueError):
        return False, 0


def rollout(ready=True):
    # Keep current process serving until candidate has passed real HTTP checks.
    with release("stable") as stable:
        stable_ok, stable_code = probe(stable, "stable")
        if not stable_ok:
            raise SystemExit(f"Baseline not healthy: {stable_code}")
        with release("candidate", ready) as candidate:
            allowed, code = probe(candidate, "candidate")
            if allowed:
                return {"candidate_http_status": code, "active_build": "candidate", "decision": "promoted"}
        still_ready, old_code = probe(stable, "stable")
        if not still_ready:
            raise SystemExit(f"Rollback not healthy: {old_code}")
        return {"candidate_http_status": code, "active_build": "stable", "stable_http_status": old_code,
                "decision": "candidate_rejected_rollback_verified"}


def main():
    opts = argparse.ArgumentParser(description=__doc__)
    opts.add_argument("--simulate-unhealthy", action="store_true")
    opts.add_argument("--require-promotion", action="store_true")
    args = opts.parse_args()
    result = rollout(not args.simulate_unhealthy)
    print(json.dumps(result))
    if args.require_promotion and result["decision"] != "promoted":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
