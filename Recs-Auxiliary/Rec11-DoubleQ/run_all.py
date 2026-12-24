"""Train many agents, several at the same time.

    python run_all.py --benchmark 6 9 12       which number of parallel runs is the fastest?
    python run_all.py --parallel 9             train everything
    python run_all.py --parallel 9 --seeds 3   only seed 3

Press Ctrl+C to stop. Run the same command again to continue.
"""
import argparse
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent


def start(game, agent, seed, folder, extra):
    """Start one training run. What it prints goes to output.txt in its folder."""
    run_folder = Path(folder) / f"{game}_{agent}_seed{seed}"
    run_folder.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(HERE / f"{agent}.py"),
               "--game", game, "--seed", str(seed), "--folder", str(folder), *extra]
    with open(run_folder / "output.txt", "a") as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
    return process, run_folder / "output.txt"


def last_line(file):
    lines = file.read_text().strip().splitlines()
    return lines[-1] if lines else "starting"


def stop_all(processes):
    for process in processes:
        process.terminate()
    for process in processes:
        process.wait()


def train_all(jobs, parallel, folder, steps):
    waiting, running, failures = list(jobs), {}, {}
    last_report = 0
    try:
        while waiting or running:
            while waiting and len(running) < parallel:
                job = waiting.pop(0)
                running[job] = start(*job, folder, ["--steps", str(steps)])

            time.sleep(5)
            for job, (process, output) in list(running.items()):
                if process.poll() is None:
                    continue
                del running[job]
                if process.returncode == 0:
                    print("finished:", *job)
                    continue
                failures[job] = failures.get(job, 0) + 1
                print("failed:", *job, "| see", output)
                if failures[job] < 3:                     # try again: it continues from its last checkpoint
                    time.sleep(60)
                    waiting.append(job)

            if time.time() - last_report > 60:
                last_report = time.time()
                print(f"\n{time.strftime('%H:%M')}  running {len(running)}, waiting {len(waiting)}")
                for job, (_, output) in running.items():
                    print("  ", *job, "|", last_line(output))
    except KeyboardInterrupt:
        print("\nstopping. Run the same command to continue.")
    finally:
        stop_all([process for process, _ in running.values()])

    for job, times in failures.items():
        print("failed", times, "times:", *job)


def benchmark(jobs, sizes, steps):
    """For each size: start that many runs, wait until all of them learn, and add up their speeds."""
    print(f"{'parallel':>8} {'steps/s each':>13} {'steps/s total':>14} {'hours for all ' + str(len(jobs)) + ' runs':>24}")
    for size in sizes:
        folder = Path("benchmark") / f"{time.strftime('%m%d_%H%M%S')}_{size}"
        extra = ["--learn-start", "1600", "--print-every", "4000"]
        # Double DQN is the slowest of the three
        started = [start(jobs[0][0], "double_dqn", seed, folder, extra) for seed in range(1, size + 1)]
        processes = [process for process, _ in started]
        try:
            while True:
                time.sleep(2)
                if any(process.poll() is not None for process in processes):
                    print(f"{size:>8}  a run stopped, see {folder} (not enough memory?)")
                    break
                speeds = [[float(x) for x in re.findall(r"speed (\d+)", output.read_text())] for _, output in started]
                if all(len(x) >= 8 for x in speeds):
                    each = [sum(x[-4:]) / 4 for x in speeds]
                    total = sum(each)
                    hours = len(jobs) * steps / total / 3600
                    print(f"{size:>8} {total / size:>13.0f} {total:>14.0f} {hours:>24.1f}", flush=True)
                    break
        finally:
            stop_all(processes)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)           # print right away, also into a file
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # if this script is killed, stop the runs too

    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--games", nargs="+", default=["space_invaders", "asterix"])
    p.add_argument("--agents", nargs="+", default=["dqn", "target_dqn", "double_dqn"])
    p.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    p.add_argument("--steps", type=int, default=10_000_000)
    p.add_argument("--parallel", type=int, default=1)
    p.add_argument("--folder", default="runs")
    p.add_argument("--benchmark", nargs="+", type=int, metavar="N", help="only measure the speed")
    a = p.parse_args()

    jobs = [(game, agent, seed) for seed in a.seeds for game in a.games for agent in a.agents]
    if a.benchmark:
        benchmark(jobs, a.benchmark, a.steps)
    else:
        train_all(jobs, a.parallel, a.folder, a.steps)
