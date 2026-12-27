"""Run one experiment from a clean, short-lived Compose project."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

CACHE = Path(".artifacts")
FIXTURES = Path("tests/fixtures")


def run(module, *args, stdout=None):
    subprocess.run([sys.executable, "-m", module, *args], check=True, stdout=stdout)


@contextmanager
def database(service, config, password_var):
    """Own only this random project, including cleanup on failed startup."""
    os.environ[password_var] = secrets.token_hex(18)
    command = ["docker", "compose", "-p", "tgl-" + secrets.token_hex(8), "-f", config]
    try:
        subprocess.run(
            [*command, "up", "-d", "--wait", "--wait-timeout", "150", service],
            check=True,
        )
        yield
    finally:
        subprocess.run([*command, "down", "-v"], check=True)


def check(expected, actual, report, *options):
    try:
        with report.open("w", encoding="utf-8") as file:
            run("bench.compare", "--expected", expected, "--actual", actual, *options, stdout=file)
    except subprocess.CalledProcessError:
        print(report.read_text(encoding="utf-8"), file=sys.stderr)
        raise
    print(f"Matched {expected} and {actual}. See {report}", flush=True)


def sources(output, small):
    if small:
        events = FIXTURES / "events.csv"
    else:
        events = CACHE / "events.csv"
        run("data.prepare", "--source", CACHE / "CollegeMsg.txt.gz", "--output", events)
    run("reference.run", "--events", events, "--out", output)
    if small:
        check(FIXTURES / "expected", output / "python", output / "manual.json")
    check(output / "python", output / "sqlite", output / "sqlite.json")
    return events


def fixtures():
    for directory in ("reference", "tests"):
        run("unittest", "discover", "-s", directory)


@contextmanager
def checked_run(name):
    """Only mark success after checks, measurements and database cleanup."""
    output = CACHE / name
    output.mkdir(parents=True, exist_ok=True)
    marker = output / "success.json"
    marker.unlink(missing_ok=True)
    fixtures()
    yield output
    marker.write_text(json.dumps({"completed": name}) + "\n")


def experiment(mode, output):
    small = mode == "integration"
    events = sources(output, small)
    with database("graph", "compose.neo4j.yaml", "NEO4J_PASSWORD"):
        extra = ["--skip-profile"] if small else []
        run("cypher.run", "--events", events, "--out", output, *extra)
        check(output / "python", output / "neo4j", output / "neo4j.json")
        if small:
            # Reuse the loaded fixture to check idempotence and reject a changed event.
            os.environ["TGL_NEO4J_TESTS"] = "1"
            run("unittest", "cypher.test_run")
        if mode == "benchmark":
            run("bench.counts", "--out", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fixtures", "integration", "verify", "benchmark"))
    mode = parser.parse_args().mode
    if mode == "fixtures":
        fixtures()
    else:
        with checked_run(mode) as output:
            experiment(mode, output)
