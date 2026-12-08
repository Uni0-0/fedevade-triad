"""Job runner: one subprocess per cell, a time limit per cell, a completion check of the result files, and
automatic retry of stuck or failed cells."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from src.lib.common import REPO

WINDOWS = os.name == "nt"


def _popen(args, cwd, env, log):
    if WINDOWS:
        return subprocess.Popen([sys.executable, "-u", *args], cwd=cwd, env=env, stdout=log,
                                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    return subprocess.Popen([sys.executable, "-u", *args], cwd=cwd, env=env, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)


def _kill(p):
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, OSError):
        pass


def run_jobs(jobs, slots, timeout_s, retries=1, threads=4, poll_s=10):
    queue = [dict(j, attempt=0) for j in jobs if not Path(j["done"]).exists()]
    skipped = len(jobs) - len(queue)
    print(f"[runner] {len(jobs)} jobs, {skipped} already done, {len(queue)} to run, slots={slots}, "
          f"timeout={timeout_s}s, retries={retries}", flush=True)
    running, failed, t_all = {}, [], time.time()
    while queue or running:
        for s, gpu in enumerate(slots):
            if s in running or not queue:
                continue
            j = queue.pop(0)
            Path(j["log"]).parent.mkdir(parents=True, exist_ok=True)
            log_path = f"{j['log']}.a{j['attempt']}"
            env = dict(os.environ, PYTHONPATH=str(REPO), CUDA_VISIBLE_DEVICES=str(gpu), OMP_NUM_THREADS=str(threads),
                       MKL_NUM_THREADS=str(threads), CUBLAS_WORKSPACE_CONFIG=":4096:8", PYTHONHASHSEED="0")
            log = open(log_path, "w", encoding="utf-8")
            p = _popen(j["args"], str(REPO), env, log)
            running[s] = (j, p, time.time(), log)
        time.sleep(poll_s)
        for s, (j, p, t0, log) in list(running.items()):
            rc = p.poll()
            timed_out = rc is None and time.time() - t0 > timeout_s
            if rc is None and not timed_out:
                continue
            if timed_out:
                _kill(p)
                try:
                    p.wait(timeout=60)
                    state = "killed"
                except subprocess.TimeoutExpired:
                    state = f"kill did not finish it (pid {p.pid} left behind, likely stuck in a filesystem write)"
                print(f"[runner] STALLED {j['name']}: no finish after {timeout_s}s (attempt {j['attempt'] + 1}), {state}",
                      flush=True)
            log.close()
            del running[s]
            ok = rc == 0 and Path(j["done"]).exists()
            if ok:
                print(f"[runner] done {j['name']} in {time.time() - t0:.0f}s "
                      f"({len(queue)} queued, {len(running)} running, {time.time() - t_all:.0f}s total)", flush=True)
            elif j["attempt"] < retries:
                print(f"[runner] RETRY {j['name']} (rc={rc}, done file {'present' if Path(j['done']).exists() else 'missing'})",
                      flush=True)
                queue.append(dict(j, attempt=j["attempt"] + 1))
            else:
                print(f"[runner] FAILED {j['name']} after {j['attempt'] + 1} attempts (rc={rc}); see {j['log']}.a*", flush=True)
                failed.append(j["name"])
    return failed
