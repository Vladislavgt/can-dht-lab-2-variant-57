import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

from experiments.run import run_scenario
from simulator.churn import SCENARIOS


ROOT = Path(__file__).resolve().parent


def run_job(output, config, job):
    scenario, seed = job
    run_scenario(config, output / "raw" / scenario / str(seed), scenario, seed)


def main():
    parser = argparse.ArgumentParser(description="CAN and ping-pong laboratory")
    parser.add_argument("command", choices=("run", "analyze", "report", "all"))
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "variant_57.json")
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--report-file", type=Path, default=ROOT / "report" / "ЛР2_Охота_Владислав_57.docx")
    parser.add_argument("--scenario", choices=SCENARIOS, nargs="+")
    parser.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    scenarios = args.scenario or SCENARIOS
    seeds = args.seeds or config["seeds"]
    jobs = [(scenario, seed) for scenario in dict.fromkeys(scenarios)
            for seed in dict.fromkeys(seeds)]
    if args.jobs < 1:
        parser.error("--jobs must be positive")

    if args.command in ("run", "all"):
        execute = partial(run_job, args.results, config)
        if args.jobs == 1:
            for job in jobs:
                execute(job)
        else:
            with ProcessPoolExecutor(max_workers=args.jobs) as executor:
                list(executor.map(execute, jobs))

    if args.command in ("analyze", "all"):
        from analysis.statistics import analyze
        from analysis.plots import plot_all

        datasets = analyze(args.results, jobs, config)
        plot_all(args.results, datasets, config)

    if args.command in ("report", "all"):
        from analysis.report import build_report

        build_report(args.results, args.report_file, config)


if __name__ == "__main__":
    main()
