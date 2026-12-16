"""Lance une plateforme éphémère sans monter le planning ni les secrets habituels."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--qualify", action="store_true", help="Charge et panne sur la base temporaire")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("DEMO_SECRET", "DEMO_DB_PASS", "DEMO_INTERNAL", "DEMO_STAFF"):
        env[key] = secrets.token_hex(32)
    base = ["docker", "compose", "-p", "m1demo" + secrets.token_hex(5), "-f", "compose.demo.yaml"]

    def run(*args):
        return subprocess.run([*base, *args], cwd=root, env=env).returncode

    try:
        code = run("up", "--build", "-d", "--wait", "--wait-timeout", "120", "m1")
        if not code and args.qualify:
            runner = ["run", "--rm", "--no-deps", "m4", "python", "/simulation/load_m1.py"]
            # La base est en mémoire. Son redémarrage réinitialise uniquement le projet temporaire.
            code = (run(*runner) or run("stop", "db") or run(*runner, "outage")
                    or run("stop", "m1") or run("up", "-d", "--wait", "--wait-timeout", "120", "m1"))
        if not code:
            code = run("run", "--rm", "--no-deps", "m4")
        run("logs", "--tail", "18", "m1")
    finally:
        cleanup = run("down", "--volumes", "--rmi", "local")
    return code or cleanup


if __name__ == "__main__":
    sys.exit(main())
