"""Clock-step probe for the common-engine bench (helper; hashed with the harness).

Modelled on the 2-second probe behind stream-complexity/PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md
(`clockprobe-2s.tsv`: one row per ~2 s sleep). Construction differs in one documented way: each row also
carries CLOCK_MONOTONIC, and the step between two samples is
    step_ms = (wall_i+1 - wall_i) - (mono_i+1 - mono_i)
so sleep-overshoot jitter (2.014 to 2.038 s observed in the 12-04 probe) cannot masquerade as a step.
The literal Addendum-2 deviation (wall delta minus 2000 ms) is recorded alongside as a second view.
Threshold: the freeze ruling's 10 ms. A probe gap longer than 10 s inside a trial also voids it.
Run as a separate process (inherits the harness's taskset pin):  python -I -B clockprobe.py out.tsv
"""
import sys
import time

THRESH_MS = 10.0
GAP_MS = 10_000.0


def run_probe(path):
    with open(path, "w") as f:
        f.write("utc\twall_ns\tmono_ns\n")
        while True:
            w = time.time_ns()
            m = time.monotonic_ns()
            utc = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(w / 1e9)) + f".{w % 10**9:09d}Z"
            f.write(f"{utc}\t{w}\t{m}\n")
            f.flush()
            time.sleep(2.0)


def read_probe(path):
    out = []
    try:
        with open(path) as f:
            next(f, None)
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) == 3:
                    out.append((int(p[1]), int(p[2])))
    except OSError:
        pass
    return out


def trial_check(samples, m0, m1, thresh_ms=THRESH_MS):
    """samples: [(wall_ns, mono_ns)]; m0/m1: trial start/end CLOCK_MONOTONIC ns.
    Needs a sample at or before m0 and one at or after m1, else returns None (cannot judge)."""
    before = [i for i, s in enumerate(samples) if s[1] <= m0]
    after = [i for i, s in enumerate(samples) if s[1] >= m1]
    if not before or not after:
        return None
    i0, i1 = before[-1], after[0]
    max_step = 0.0
    max_dev2s = 0.0
    max_gap = 0.0
    for i in range(i0, i1):
        dw = (samples[i + 1][0] - samples[i][0]) / 1e6
        dm = (samples[i + 1][1] - samples[i][1]) / 1e6
        max_step = max(max_step, abs(dw - dm))
        max_dev2s = max(max_dev2s, abs(dw - 2000.0))
        max_gap = max(max_gap, dm)
    return {
        "intervals": i1 - i0,
        "max_step_ms": round(max_step, 3),
        "max_dev_from_2s_ms": round(max_dev2s, 3),
        "max_gap_ms": round(max_gap, 1),
        "step_void": max_step >= thresh_ms,
        "gap_void": max_gap > GAP_MS,
        "literal_50ms_flag": max_dev2s > 50.0,
    }


if __name__ == "__main__":
    run_probe(sys.argv[1])
