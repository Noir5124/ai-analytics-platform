"""CLI: python -m evaluation.run --datasets all|k1,k2 --tag NAME [--jobs 3] [--max-rows 12500] [--no-references]
[--autogluon] [--out docs/evaluation/runs]

One child process per dataset (at most --jobs at a time). A dataset that runs past the timeout is killed and recorded
as "timeout"; a failed dataset never stops the others."""
import argparse
import dataclasses
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

from evaluation import report

TIMEOUT_SECONDS = 360
CACHE_DIR = Path("evaluation/.cache")
DEFAULT_OUT = Path("docs/evaluation/runs")


def _child(conn, key: str, max_rows: int, with_references: bool, autogluon: bool, cache_dir: str) -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    try:
        from evaluation.datasets import REGISTRY, load_dataset
        from evaluation.runner import run_one

        spec = REGISTRY[key]
        if autogluon and "autogluon" not in spec.references:
            autogluon = False
        os.environ["EVAL_AUTOGLUON"] = "1" if autogluon else "0"
        spec = dataclasses.replace(spec, max_rows=min(spec.max_rows, max_rows))
        raw = load_dataset(key, Path(cache_dir))
        conn.send(run_one(spec, raw, with_references=with_references))
    except Exception as exc:  # noqa: BLE001 - loader failures are a result, not a crash
        conn.send({"key": key, "status": "error", "reason": f"load failed: {type(exc).__name__}"})
    finally:
        conn.close()


def run_all(keys: list[str], jobs: int, max_rows: int, with_references: bool, autogluon: bool,
            cache_dir: Path = CACHE_DIR, timeout: float = TIMEOUT_SECONDS) -> list[dict]:
    ctx = mp.get_context("spawn")
    os.environ["OMP_NUM_THREADS"] = "1"  # inherited by the children before numpy loads
    pending, running, results = list(keys), {}, {}
    while pending or running:
        while pending and len(running) < jobs:
            key = pending.pop(0)
            parent, child = ctx.Pipe(duplex=False)
            proc = ctx.Process(target=_child, args=(child, key, max_rows, with_references, autogluon, str(cache_dir)))
            proc.start()
            child.close()
            running[key] = (proc, parent, time.monotonic())
        for key, (proc, conn, started) in list(running.items()):
            if conn.poll():
                try:
                    results[key] = conn.recv()
                except EOFError:
                    results[key] = {"key": key, "status": "error", "reason": "worker exited without a result"}
            elif not proc.is_alive():
                results[key] = {"key": key, "status": "error", "reason": f"worker exited with code {proc.exitcode}"}
            elif time.monotonic() - started > timeout:
                proc.kill()
                results[key] = {"key": key, "status": "timeout", "reason": f"no result after {int(timeout)} s"}
            else:
                continue
            proc.join(5)
            conn.close()
            del running[key]
            print(f"[{len(results)}/{len(keys)}] {key}: {results[key]['status']}", flush=True)
        time.sleep(0.5)
    return [results[k] for k in keys]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m evaluation.run")
    p.add_argument("--datasets", default="all", help="all or a comma-separated list of dataset keys")
    p.add_argument("--tag", required=True)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--max-rows", type=int, default=12_500, help="total rows per dataset; 80%% train the app (10,000 by default)")
    p.add_argument("--no-references", action="store_true")
    p.add_argument("--autogluon", action="store_true")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args(argv)

    from evaluation.datasets import REGISTRY

    keys = list(REGISTRY) if args.datasets == "all" else [k.strip() for k in args.datasets.split(",") if k.strip()]
    unknown = [k for k in keys if k not in REGISTRY]
    if unknown:
        print(f"unknown dataset keys: {', '.join(unknown)}", file=sys.stderr)
        return 2
    records = run_all(keys, args.jobs, args.max_rows, not args.no_references, args.autogluon)
    report.write_run(records, args.tag, args.out, specs=REGISTRY)
    print(f"wrote {args.out / (args.tag + '.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
