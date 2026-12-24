"""Verify the synthetic practice records and independent join fixture."""

import contextlib
import io
import json
import tempfile
from pathlib import Path

import join_counter
from replay import audit
from runner import SMOKE, write_run
from stages import PILOT
from pilot_report import pilot_report

ROOT = Path(__file__).resolve().parent / "results"
SMOKE_HASH = "650d9fd1bdfcc6a7d583e3f5a8f51d0dab7e9d4a5e0137cf5e53babde4cb6d24"
GRID_HASH = "8390bc3f0398105f4b1698058d28c0aff717db455b8cc1ccd5952321ea4071cb"


PILOT_HASH = "7e6f98ab8cc6633d06f86c00cf1c1adb31f0da03ed99e03ca4b1b0c829855db5"


def condensed(result):
    tables = result["cells"]
    counts = {
        key: sum(cell["counts"][key] for cell in tables.values())
        for key in tables["A/wipe/soft/4"]["counts"]
    }
    if (
        result["run"]["log_sha256"] != GRID_HASH
        or not result["synthetic"]
        or len(tables) != 64
        or counts["attempted"] != 128000
        or counts["calls"] != result["run"]["test_double_calls"]
    ):
        raise ValueError("unexpected local grid")
    return dict(
        run=result["run"],
        counts=counts,
        settings=len(tables),
        trajectories=len(tables) * 10,
        surface_characters=result["surface_characters"],
        terminal_block_periods=result["block_h3"]["periods"],
        defined_local_settings=sum(t["late_step"] is not None for t in tables.values()),
        all_terminal_block_hits=sum(sum(t["late_hits"]) for t in tables.values()),
        numeric_fits=sum(t["probe"]["r2"] is not None for t in tables.values()),
    )


def check():
    audit(ROOT / "smoke", SMOKE_HASH)
    with tempfile.TemporaryDirectory() as folder:
        regenerated = Path(folder) / "smoke"
        write_run(regenerated, SMOKE, 5, inject=True)
        for name in ("manifest.json", "steps.jsonl"):
            if (regenerated / name).read_bytes() != (
                ROOT / "smoke" / name
            ).read_bytes():
                raise ValueError(f"changed smoke record {name}")
        pilot = Path(folder) / "pilot"
        write_run(pilot, PILOT, 200)
        if json.dumps(pilot_report(pilot, PILOT_HASH), sort_keys=True) != json.dumps(
            json.loads((ROOT / "pilot-summary.json").read_text()), sort_keys=True
        ):
            raise ValueError("pilot fixture mismatch")
    f = io.StringIO()
    with contextlib.redirect_stdout(f):
        join_counter.main()
    if f.getvalue() != (ROOT / "join-output.txt").read_text():
        raise ValueError("SQLite fixture mismatch")
    sizing = json.loads((ROOT / "sizing.json").read_bytes())
    if not sizing["synthetic"] or sizing["initial_extractions"] != 128000:
        raise ValueError("size metadata mismatch")
    fixture = json.loads((ROOT / "grid-summary.json").read_bytes())
    if fixture["run"]["log_sha256"] != GRID_HASH:
        raise ValueError("unexpected grid digest")
    print(
        "PASS  smoke and 10×200 pilot regenerated and replayed, 512-seed join check reproduced"
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description="Reproduce the practice records")
    cli.add_argument(
        "--grid", type=Path, help="replay and analyze a fresh full synthetic log"
    )
    args = cli.parse_args()
    check()
    if args.grid:
        from analyze import analyze

        computed = condensed(analyze(args.grid, GRID_HASH))
        if computed != json.loads((ROOT / "grid-summary.json").read_bytes()):
            raise ValueError("grid summary mismatch")
        print(
            "PASS  128000 periods and all prompt digests replayed, 64 settings analyzed"
        )
