from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "report"

# имя метрики AIPerf -> (короткое имя, перевод в секунды/как есть)
METRICS = {
    "request_latency": "latency",
    "time_to_first_token": "ttft",
    "inter_token_latency": "itl",
    "request_throughput": "req_tput",
    "output_token_throughput": "tok_tput",
}
TIME_METRICS = {"latency", "ttft", "itl"}


# ---------------------------------------------------------------- parsing
def _find(obj, key):
    """Рекурсивно ищет dict-значение по ключу key (или с полем tag/name == key)."""
    if isinstance(obj, dict):
        if key in obj and isinstance(obj[key], dict):
            return obj[key]
        if obj.get("tag") == key or obj.get("name") == key:
            return obj
        for v in obj.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def _to_sec(stat: dict, value):
    unit = str(stat.get("unit", "ms")).lower()
    if unit in ("ms", "milliseconds"):
        return value / 1e3
    if unit in ("us", "microseconds"):
        return value / 1e6
    if unit in ("ns", "nanoseconds"):
        return value / 1e9
    return value


def _count(data, *keys):
    for k in keys:
        v = _find(data, k)
        if isinstance(v, dict):
            for f in ("avg", "value", "count", "sum"):
                if isinstance(v.get(f), (int, float)):
                    return v[f]

    # плоские числовые поля
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in keys and isinstance(v, (int, float)):
                    return v
                r = walk(v)
                if r is not None:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = walk(v)
                if r is not None:
                    return r
        return None

    return walk(data)


def parse_aiperf(run_dir: Path) -> dict | None:
    # основной экспорт лежит в profile/; phases/warmup и phases/profiling — по фазам
    files = [
        p
        for p in run_dir.rglob("profile_export_aiperf.json")
        if "phases" not in p.parts
    ]
    files = files or sorted(
        run_dir.rglob("phases/profiling/profile_export_aiperf.json")
    )
    if not files:
        return None
    data = json.loads(files[0].read_text())
    data.pop("warmup_metrics", None)  # не путать метрики прогрева с основными
    row: dict = {}
    for name, short in METRICS.items():
        stat = _find(data, name)
        if not stat:
            continue
        for agg in ("avg", "p50", "p90", "p99"):
            if isinstance(stat.get(agg), (int, float)):
                v = stat[agg]
                row[f"{short}_{agg}"] = _to_sec(stat, v) if short in TIME_METRICS else v
    row["requests"] = _count(data, "request_count")
    errs = data.get("error_summary")
    if isinstance(errs, list):
        row["errors"] = sum(
            int(e.get("count", 1)) if isinstance(e, dict) else 1 for e in errs
        )
    else:
        row["errors"] = _count(data, "error_request_count", "error_count") or 0
    row.update(parse_spec_metrics(run_dir / "metrics.prom"))
    return row


def parse_spec_metrics(path: Path) -> dict:
    """Acceptance спекдека из Prometheus-метрик vLLM (если спекдек включён)."""
    if not path.exists():
        return {}
    sums: dict[str, float] = {}
    for line in path.read_text().splitlines():
        m = re.match(
            r"^(vllm:spec_decode_num_(?:accepted_tokens|draft_tokens|drafts)_total)(?:\{.*\})?\s+([0-9.eE+-]+)$",
            line,
        )
        if m:
            sums[m.group(1)] = sums.get(m.group(1), 0.0) + float(m.group(2))
    acc = sums.get("vllm:spec_decode_num_accepted_tokens_total")
    draft = sums.get("vllm:spec_decode_num_draft_tokens_total")
    drafts = sums.get("vllm:spec_decode_num_drafts_total")
    out = {}
    if acc is not None and draft:
        out["accept_rate"] = acc / draft
    if acc is not None and drafts:
        out["accept_len"] = 1 + acc / drafts  # токенов за один шаг целевой модели
    return out


def rpm_of(p: Path) -> int:
    return int(re.sub(r"\D", "", p.name))


# ---------------------------------------------------------------- output helpers
def fmt(v, nd=2):
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def write_table(name: str, header: list[str], rows: list[list]):
    OUT.mkdir(parents=True, exist_ok=True)
    md = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    md += ["| " + " | ".join(fmt(c) for c in r) + " |" for r in rows]
    (OUT / f"{name}.md").write_text("\n".join(md) + "\n")
    with open(OUT / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"\n## {name}\n" + "\n".join(md))


def plt_mod():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


# ---------------------------------------------------------------- task 1
def task1(baseline: str):
    root = RESULTS / "task1"
    if not root.exists():
        return
    agg = {}
    for cfg_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        runs = [
            r
            for r in (
                parse_aiperf(d) for d in sorted(cfg_dir.glob("run*")) if d.is_dir()
            )
            if r
        ]
        if not runs:
            continue
        keys = {k for r in runs for k in r}
        mean = {
            k: statistics.mean(r[k] for r in runs if r.get(k) is not None)
            for k in keys
            if any(r.get(k) is not None for r in runs)
        }
        mean["n_runs"] = len(runs)
        mean["latency_std"] = (
            statistics.stdev([r["latency_avg"] for r in runs])
            if len(runs) > 1
            else None
        )
        agg[cfg_dir.name] = mean
    if not agg:
        return
    base = agg.get(baseline, {}).get("latency_avg")
    header = [
        "config",
        "runs",
        "mean latency, s",
        "± std",
        "P90 latency, s",
        "mean TTFT, s",
        "P90 TTFT, s",
        "mean ITL, ms",
        "out tok/s",
        "accept rate",
        "accept len",
        "S",
    ]
    rows = []
    for cfg, m in sorted(agg.items(), key=lambda kv: kv[1].get("latency_avg", 1e9)):
        s = base / m["latency_avg"] if base and m.get("latency_avg") else None
        itl = m.get("itl_avg")
        rows.append(
            [
                cfg,
                m["n_runs"],
                m.get("latency_avg"),
                m.get("latency_std"),
                m.get("latency_p90"),
                m.get("ttft_avg"),
                m.get("ttft_p90"),
                itl * 1e3 if itl else None,
                m.get("tok_tput_avg"),
                m.get("accept_rate"),
                m.get("accept_len"),
                s,
            ]
        )
    write_table("task1_configs", header, rows)

    plt = plt_mod()
    names = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(10, max(4, 0.35 * len(names))))
    y = range(len(names))
    ax.barh([i + 0.2 for i in y], [r[2] or 0 for r in rows], 0.4, label="Mean latency")
    ax.barh([i - 0.2 for i in y], [r[4] or 0 for r in rows], 0.4, label="P90 latency")
    ax.set_yticks(list(y), names)
    ax.invert_yaxis()
    ax.set_xlabel("E2E latency, s (120 RPM)")
    if base:
        ax.axvline(base, color="gray", ls="--", lw=1, label="baseline mean")
    ax.legend()
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "task1_configs.png", dpi=150)


# ---------------------------------------------------------------- task 2
def sweep(task: str) -> dict[str, list[tuple[int, dict]]]:
    root = RESULTS / task
    res = {}
    if not root.exists():
        return res
    for cfg_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        pts = []
        for d in sorted((p for p in cfg_dir.glob("rpm*") if p.is_dir()), key=rpm_of):
            r = parse_aiperf(d)
            if r:
                pts.append((rpm_of(d), r))
        if pts:
            res[cfg_dir.name] = pts
    return res


def task2(nospec: str | None, spec: str | None):
    data = sweep("task2")
    if not data:
        return
    cfgs = list(data)
    nospec = nospec or next(
        (c for c in cfgs if "eagle" not in c and "ngram" not in c and "draft" not in c),
        cfgs[0],
    )
    spec = spec or next((c for c in cfgs if c != nospec), None)

    header = [
        "config",
        "RPM",
        "mean latency, s",
        "P90 latency, s",
        "P90 TTFT, s",
        "mean ITL, ms",
        "req/s",
        "errors",
        "accept len",
    ]
    rows = []
    for cfg in (nospec, spec):
        for rpm, r in data.get(cfg, []):
            itl = r.get("itl_avg")
            rows.append(
                [
                    cfg,
                    rpm,
                    r.get("latency_avg"),
                    r.get("latency_p90"),
                    r.get("ttft_p90"),
                    itl * 1e3 if itl else None,
                    r.get("req_tput_avg"),
                    r.get("errors"),
                    r.get("accept_len"),
                ]
            )
    write_table("task2_spec_vs_load", header, rows)

    if not spec or spec not in data:
        return
    a = {rpm: r["latency_p90"] for rpm, r in data[nospec] if "latency_p90" in r}
    b = {rpm: r["latency_p90"] for rpm, r in data[spec] if "latency_p90" in r}
    common = sorted(set(a) & set(b))
    ratio = [a[x] / b[x] for x in common]

    # точка пересечения: линейная интерполяция ratio между соседними точками, где он пересекает 1
    cross = None
    for (x0, r0), (x1, r1) in zip(zip(common, ratio), zip(common[1:], ratio[1:])):
        if r0 >= 1 > r1:
            cross = x0 + (r0 - 1) * (x1 - x0) / (r0 - r1)
            break

    plt = plt_mod()
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(9, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )
    ax1.plot(
        sorted(a), [a[x] for x in sorted(a)], "o-", label=f"без спекдека ({nospec})"
    )
    ax1.plot(sorted(b), [b[x] for x in sorted(b)], "s-", label=f"со спекдеком ({spec})")
    ax1.set_ylabel("P90 E2E latency, s")
    ax1.set_title("P90 latency vs нагрузка")
    ax2.plot(common, ratio, "d-", color="tab:green")
    ax2.axhline(1, color="gray", ls="--", lw=1)
    ax2.set_ylabel("ускорение P90\n(без / со спекдеком)")
    ax2.set_xlabel("нагрузка, RPM")
    if cross:
        for ax in (ax1, ax2):
            ax.axvline(cross, color="red", ls=":", lw=1.5)
        ax2.annotate(
            f"спекдек хуже после ≈{cross:.0f} RPM",
            (cross, 1),
            xytext=(10, 15),
            textcoords="offset points",
            color="red",
        )
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
    ax1.legend()
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "task2_spec_vs_load.png", dpi=150)
    print(
        f"\nTask 2: crossover ≈ {cross:.0f} RPM"
        if cross
        else "\nTask 2: crossover not found in the measured range"
    )


# ---------------------------------------------------------------- task 3
def task3(sla: float, max_err_rate: float):
    data = sweep("task3")
    if not data:
        return
    plt = plt_mod()
    for cfg, pts in data.items():
        header = [
            "RPM",
            "RPS",
            "P90 latency, s",
            "mean latency, s",
            "P90 TTFT, s",
            "achieved req/s",
            "requests",
            "errors",
            "SLA",
        ]
        rows, ok_pts = [], []
        for rpm, r in pts:
            n = r.get("requests") or 0
            err = r.get("errors") or 0
            err_rate = err / (n + err) if (n + err) else 0
            ok = (
                r.get("latency_p90") is not None
                and r["latency_p90"] < sla
                and err_rate <= max_err_rate
            )
            ok_pts.append((rpm, ok))
            rows.append(
                [
                    rpm,
                    rpm / 60,
                    r.get("latency_p90"),
                    r.get("latency_avg"),
                    r.get("ttft_p90"),
                    r.get("req_tput_avg"),
                    n,
                    err,
                    "✓" if ok else "✗",
                ]
            )
        write_table(f"task3_load_{cfg}", header, rows)

        max_ok = max((x for x, ok in ok_pts if ok), default=None)
        first_bad = min(
            (x for x, ok in ok_pts if not ok and (max_ok is None or x > max_ok)),
            default=None,
        )
        print(
            f"\nTask 3 [{cfg}]: max RPM under SLA = {max_ok} ({max_ok / 60:.2f} RPS)"
            if max_ok
            else f"\nTask 3 [{cfg}]: no point satisfies SLA"
        )
        if first_bad:
            print(f"  first violating point: {first_bad} RPM")

        xs = [x for x, _ in pts]
        p90 = {x: r.get("latency_p90") for x, r in pts}
        mean = {x: r.get("latency_avg") for x, r in pts}
        # слева — весь диапазон, справа — увеличенная область вокруг порога SLA
        fig, axes = plt.subplots(
            1, 2, figsize=(14, 5.5), gridspec_kw={"width_ratios": [1.2, 1]}
        )
        zoom_hi = (first_bad or xs[-1]) * 1.25
        for i, ax in enumerate(axes):
            sel = xs if i == 0 else [x for x in xs if x <= zoom_hi]
            ax.plot(sel, [p90[x] for x in sel], "o-", label="P90 E2E latency")
            ax.plot(
                sel, [mean[x] for x in sel], "s--", alpha=0.6, label="mean E2E latency"
            )
            ax.axhline(sla, color="red", ls="--", lw=1, label=f"SLA: P90 < {sla:g} s")
            if max_ok:
                ax.plot(
                    [max_ok],
                    [p90[max_ok]],
                    "*",
                    ms=18,
                    color="green",
                    zorder=5,
                    label=f"макс. нагрузка: {max_ok} RPM ({max_ok / 60:.2f} RPS)",
                )
            if first_bad:
                ax.plot(
                    [first_bad],
                    [p90[first_bad]],
                    "X",
                    ms=14,
                    color="red",
                    zorder=5,
                    label=f"SLA нарушен: {first_bad} RPM ({first_bad / 60:.2f} RPS)",
                )
            if i == 1:
                for x in sel:
                    ax.annotate(
                        f"{p90[x]:.1f}",
                        (x, p90[x]),
                        xytext=(4, 6),
                        textcoords="offset points",
                        fontsize=8,
                    )
                ax.set_ylim(0, max(sla * 1.6, max(p90[x] for x in sel) * 1.1))
            ax.set_xlabel("нагрузка, RPM")
            ax.set_ylabel("E2E latency, s")
            ax.grid(alpha=0.3)
        axes[0].set_title("весь диапазон")
        axes[1].set_title("около порога SLA")
        axes[1].legend(loc="upper left", fontsize=8)
        fig.suptitle(f"Нагрузочное тестирование {cfg} (300 с на точку)")
        fig.tight_layout()
        fig.savefig(OUT / "figures" / f"task3_load_{cfg}.png", dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default="00_baseline")
    ap.add_argument("--nospec", default=None, help="конфиг без спекдека для задачи 2")
    ap.add_argument("--spec", default=None, help="конфиг со спекдеком для задачи 2")
    ap.add_argument("--sla-p90", type=float, default=15.0)
    ap.add_argument(
        "--max-error-rate",
        type=float,
        default=0.01,
        help="доля ошибок/таймаутов, при которой точка ещё считается в SLA",
    )
    args = ap.parse_args()
    (OUT / "figures").mkdir(parents=True, exist_ok=True)
    task1(args.baseline)
    task2(args.nospec, args.spec)
    task3(args.sla_p90, args.max_error_rate)


if __name__ == "__main__":
    main()
