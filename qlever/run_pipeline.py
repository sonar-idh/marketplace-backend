#!/usr/bin/env python3
"""Runs the SoNAR QLever workflow (README steps 1-6) end to end.

Usage (from anywhere):
    python3 -u run_pipeline.py [--download-gnd] [--from-step STEP]

Needs QLEVER_ACCESS_TOKEN in the environment. Standard library only, so it runs with the system python3 (no venv).

Exit codes: 0 = success, 1 = a step failed, 2 = precondition not met (missing token or input data, another run in progress).
"""

import argparse
import fcntl
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPORT_INDEX = HERE / "export_index"
FULL_INDEX = HERE / "full_index"
SCRIPTS = HERE / "sparql_queries"
GND_DIR = HERE / "input_data" / "gnd_data"
EXPORT_DIR = HERE / "input_data" / "export_data"
LOCK_FILE = HERE / ".pipeline.lock"

GND_URLS = [
    "https://data.dnb.de/opendata/authorities-gnd-koerperschaft_lds.ttl.gz",
    "https://data.dnb.de/opendata/authorities-gnd-person_lds.ttl.gz",
    "https://data.dnb.de/opendata/authorities-gnd-sachbegriff_lds.ttl.gz",
]
KEEP_IN_INDEX_DIR = {"Qleverfile", "Qleverfile-ui.yml"}
STEPS = ["build-export", "insert", "export", "check", "build-full"]


class PipelineError(Exception):
    """A step failed; the message says why."""


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n", flush=True)


def run(cmd: list, cwd: Path = HERE, check: bool = True) -> int:
    log(f"$ {' '.join(map(str, cmd))}  (in {cwd.relative_to(HERE.parent)})")
    env = {**os.environ, "NO_COLOR": "1", "ANSI_COLORS_DISABLED": "1"}
    result = subprocess.run(cmd, cwd=cwd, env=env)
    if check and result.returncode != 0:
        raise PipelineError(f"command failed with exit code {result.returncode}: {cmd}")
    return result.returncode


# --- QLever servers --------------------------------------------------------

running: set[Path] = set()  # servers this run has started and not stopped yet


def start(index_dir: Path) -> None:
    if index_dir not in running:
        run(["qlever", "start"], cwd=index_dir)
        running.add(index_dir)


def stop(index_dir: Path) -> None:
    # qlever stop fails if no server is running, which is fine here.
    run(["qlever", "stop"], cwd=index_dir, check=False)
    running.discard(index_dir)


def has_index(index_dir: Path) -> bool:
    return any(index_dir.glob("*.index-log.txt"))


def rebuild_index(index_dir: Path) -> None:
    # Old files have to go: PERSIST_UPDATES keeps the results of earlier insert runs.
    for p in index_dir.iterdir():
        if p.name not in KEEP_IN_INDEX_DIR:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    run(["qlever", "index"], cwd=index_dir)
    check_index_log(index_dir)


def check_index_log(index_dir: Path) -> None:
    # On a syntax error QLever drops the rest of the input file, logs it only as INFO and still builds the index (same check as the integration tests).
    for log_file in index_dir.glob("*.index-log.txt"):
        lines = log_file.read_text(errors="replace").splitlines()
        for i, line in enumerate(lines):
            if "Parsing of line has Failed" in line:
                context = "\n".join(lines[i : i + 3])
                raise PipelineError(
                    f"QLever could not parse the input ({log_file.name}):\n{context}"
                )


# --- Steps -----------------------------------------------------------------


def download_gnd() -> None:
    """Saves GND data as *.tt.gz.part and renames after succesful download."""
    GND_DIR.mkdir(parents=True, exist_ok=True)
    for url in GND_URLS:
        target = GND_DIR / url.rsplit("/", 1)[1]
        part = target.with_name(target.name + ".part")  # not matched by *.ttl.gz
        run(["curl", "-fL", "--retry", "3", "-o", part, url])
        part.replace(target)


def step_build_export() -> None:
    rebuild_index(EXPORT_INDEX)


def step_insert() -> None:
    start(EXPORT_INDEX)
    run(["bash", SCRIPTS / "insert_statements.sh"])


def step_export() -> None:
    start(EXPORT_INDEX)
    run(["bash", SCRIPTS / "export_statements.sh"])
    stop(EXPORT_INDEX)


# Subject and predicate are IRIs, the object is an IRI or a quoted literal
# (README, step 5), and the line ends with the graph IRI and " .".
NQ_LINE = re.compile(r'<[^>]*> <[^>]*> (<|").* <[^>]*> \.')
MAX_SAMPLES = 5


def step_check() -> None:
    errors = []
    for name in ["relations.nq", "aggRel.ttl"]:
        path = EXPORT_DIR / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"{name} is missing or empty")
            continue
        with path.open(errors="replace") as f:
            n = sum("An error has occurred" in line for line in f)
        if n:
            errors.append(f"{name}: {n} line(s) with 'An error has occurred'")

    relations = EXPORT_DIR / "relations.nq"
    if relations.is_file():
        bad_count, samples, total = 0, [], 0
        with relations.open(errors="replace") as f:
            for line in f:
                total += 1
                line = line.rstrip("\n")
                if not NQ_LINE.fullmatch(line):
                    bad_count += 1
                    if len(samples) < MAX_SAMPLES:  # keep only a few, not all bad lines
                        samples.append(line)
        if bad_count:
            sample = "\n  ".join(samples)
            errors.append(
                f"relations.nq: {bad_count} invalid line(s), e.g.:\n  {sample}"
            )
        log(f"relations.nq: {total} quads")

    if errors:
        raise PipelineError("export check failed:\n" + "\n".join(errors))


def step_build_full() -> None:
    stop(EXPORT_INDEX)  # both indexes use the same port
    rebuild_index(FULL_INDEX)
    start(FULL_INDEX)


STEP_FUNCS = {
    "build-export": step_build_export,
    "insert": step_insert,
    "export": step_export,
    "check": step_check,
    "build-full": step_build_full,
}


# --- Main ------------------------------------------------------------------


def preconditions(args) -> list[str]:
    problems = []
    if not os.environ.get("QLEVER_ACCESS_TOKEN"):
        problems.append("QLEVER_ACCESS_TOKEN is not set")
    if not shutil.which("qlever"):
        problems.append("qlever CLI not found in PATH")
    if not args.download_gnd and not any(GND_DIR.glob("*.ttl.gz")):
        problems.append(f"no GND dumps in {GND_DIR} (run with --download-gnd)")
    if args.from_step in ("insert", "export") and not has_index(EXPORT_INDEX):
        problems.append(f"--from-step {args.from_step} needs a built export index")
    return problems


def on_sigterm(signum, frame):
    raise SystemExit(128 + signum)  # runs the finally block below (stops servers)


def main() -> int:
    parser = argparse.ArgumentParser(description="Runs the SoNAR QLever workflow.")
    parser.add_argument(
        "--download-gnd",
        action="store_true",
        help="download the GND dumps first (README step 1)",
    )
    parser.add_argument(
        "--from-step",
        choices=STEPS,
        default=STEPS[0],
        help="skip the steps before this one, e.g. after a failed run",
    )
    args = parser.parse_args()

    problems = preconditions(args)
    if problems:
        for p in problems:
            log(f"ERROR: {p}")
        return 2

    lock = LOCK_FILE.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log(f"ERROR: another run is in progress ({LOCK_FILE})")
        return 2

    signal.signal(signal.SIGTERM, on_sigterm)
    steps = STEPS[STEPS.index(args.from_step) :]
    durations = []
    full_index_touched = False
    t_total = time.monotonic()
    try:
        # A full index from an earlier run may still be serving on the same port.
        stop(FULL_INDEX)
        stop(EXPORT_INDEX)

        if args.download_gnd:
            steps = ["download-gnd"] + steps
        for name in steps:
            log(f"=== {name} ===")
            t = time.monotonic()
            if name == "build-full":
                full_index_touched = True
            (download_gnd if name == "download-gnd" else STEP_FUNCS[name])()
            durations.append((name, time.monotonic() - t))
    except (PipelineError, subprocess.SubprocessError, OSError) as e:
        log(f"FAILED: {e}")
        return 1
    finally:
        for d in list(running):
            if d != FULL_INDEX:
                stop(d)
        # On failure before the full index was rebuilt, bring the old one back.
        if (
            FULL_INDEX not in running
            and not full_index_touched
            and has_index(FULL_INDEX)
        ):
            log("restarting the previous full index")
            run(["qlever", "start"], cwd=FULL_INDEX, check=False)
        for name, secs in durations:
            log(f"  {name:<13} {secs / 60:6.1f} min")
        log(f"total {(time.monotonic() - t_total) / 60:.1f} min")

    log("SUCCESS: full index is running")
    return 0


if __name__ == "__main__":
    sys.exit(main())
