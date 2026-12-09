import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import seaborn as sns

from analysis.statistics import ALGORITHMS
from simulator.churn import SCENARIOS


SCENARIO_LABELS = {"stable": "Стабильная", "churn": "Динамические\nотказы", "mass": "Массовый\nотказ"}
ALGORITHM_LABELS = {"can": "CAN", "ping_pong": "ping-pong"}
COLORS = {"can": "#1a6e79", "ping_pong": "#ad4b31", "shared": "#394766"}
METRICS = {
    "hops": "Хопы успешного поиска",
    "latency_ms": "Задержка успешного поиска, мс",
    "messages": "Сообщения успешного поиска",
    "stored_entries": "Записи таблицы на узел",
    "stored_bytes": "Логический размер таблицы, байт",
    "success_pct": "Успешные запросы, %",
    "maintenance": "Служебные сообщения / (узел × с)",
    "recovery_s": "Время восстановления, с",
}


def compared_samples(data):
    successful = data.lookups.loc[data.lookups.success == 1]
    return {
        "hops": successful, "latency_ms": successful, "messages": successful,
        "stored_entries": data.state, "stored_bytes": data.state,
        "success_pct": data.windows, "maintenance": data.windows,
        "recovery_s": data.recovery,
    }


def comparison(path, data, kind, sample_seconds):
    fig, axes = plt.subplots(3, 3, figsize=(12.2, 8.6), layout="constrained")
    frames = compared_samples(data)
    for (metric, label), ax in zip(METRICS.items(), axes.flat):
        frame = frames[metric]
        groups = [scenario for scenario in SCENARIOS
                  if scenario in set(frame.scenario) and (scenario != "stable" or metric != "recovery_s")]
        positions = np.arange(len(groups))
        for index, algorithm in enumerate(ALGORITHMS):
            filtered = frame.loc[frame.algorithm == algorithm]
            offset = (-0.17, 0.17)[index]
            samples = [filtered.loc[filtered.scenario == case, metric].dropna() for case in groups]
            color = COLORS[algorithm]
            if kind == "bars":
                ax.bar(positions + offset, [sample.mean() for sample in samples],
                       width=0.28, color=color)
            else:
                for pos, values in zip(positions + offset, samples):
                    if values.empty:
                        continue
                    q1, q3 = np.percentile(values, [25, 75])
                    median_color = color if q1 == q3 else "#ffffff"
                    ax.boxplot(values, positions=[pos], widths=0.24, patch_artist=True,
                               showfliers=False, boxprops={"facecolor": color, "edgecolor": color},
                               medianprops={"color": median_color, "linewidth": 1.5})
        if metric == "recovery_s":
            for pos, scenario in zip(positions, groups):
                for index, algorithm in enumerate(ALGORITHMS):
                    part = frame.loc[(frame.scenario == scenario) & (frame.algorithm == algorithm)]
                    at = pos + (-0.17, 0.17)[index]
                    ax.text(at, 0.96, f"{int(part.recovered.sum())}/{len(part)}",
                            transform=ax.get_xaxis_transform(), va="top", ha="center",
                            color=COLORS[algorithm], fontsize=9)
            if frame.recovery_s.notna().any():
                ax.set_ylim(0, frame.recovery_s.max() * 1.25)
        if metric == "success_pct":
            ax.set_ylim(0, 105)
        ax.set_title(label, fontsize=11, loc="left")
        ax.set_xticks(positions, [SCENARIO_LABELS[scenario] for scenario in groups], fontsize=9)
        ax.grid(axis="x", visible=False)

    legend = axes.flat[-1]
    legend.axis("off")
    legend.legend(handles=[Line2D([0], [0], color=COLORS[alg], lw=6, label=ALGORITHM_LABELS[alg])
                           for alg in ALGORITHMS], loc="upper left", frameon=False)
    detail = ("Высота показывает среднее." if kind == "bars" else
              "Линия — медиана, прямоугольник —\n25–75-й процентили. Усы — до 1,5 IQR.")
    legend.text(0.03, 0.49, detail + "\n\nУ восстановления указано число\nподтверждённых эпизодов из всех."
                f"\n\nДоля успеха и служебный трафик\nсведены по окнам в {sample_seconds} с.",
                fontsize=10, transform=legend.transAxes, va="top")
    fig.savefig(path, dpi=170, facecolor="white")
    plt.close(fig)


def time_chart(path, data, scenario, config):
    case = data.windows.loc[data.windows.scenario == scenario]
    fig, axes = plt.subplots(3, 2, figsize=(11.8, 8.4), sharex=True, layout="constrained")
    metrics = (
        ("active_at_start", "Активные узлы"),
        ("success_pct", "Успешные запросы, %"),
        ("latency_ms", "Задержка успешного поиска, мс"),
        ("hops", "Хопы успешного поиска"),
        ("usable_entries", "Доступные записи таблицы на узел"),
        ("maintenance", "Служебные сообщения / (узел × с)"),
    )
    shared = {"active_at_start", "usable_entries", "maintenance"}
    for ax, (metric, label) in zip(axes.flat, metrics):
        for algorithm in (ALGORITHMS[:1] if metric in shared else ALGORITHMS):
            windows = case.loc[case.algorithm == algorithm]
            by_time = windows.groupby("start_ms")[metric]
            x = by_time.mean().index / 1000
            color = COLORS["shared" if metric in shared else algorithm]
            if windows.seed.nunique() > 1:
                ax.fill_between(x, by_time.min(), by_time.max(), color=color, alpha=0.12)
            if metric == "active_at_start":
                ax.step(x, by_time.mean(), where="post", color=color, linewidth=1.6)
            else:
                ax.plot(x, by_time.mean(), color=color, linewidth=1.6)
        if scenario == "mass":
            ax.axvline(config["mass_at_s"], color="#705b90", linestyle="--", linewidth=1.1)
        if scenario == "churn":
            for event in config["churn_groups_s"]:
                ax.axvline(event, color="#705b90", linestyle="--", linewidth=0.9)
        ax.set_title(label, loc="left", fontsize=11)
        ax.set_xlim(0, config["duration_s"])
        ax.grid(axis="x", visible=False)
    axes[0, 1].legend(handles=[
        Line2D([0], [0], color=COLORS[alg], label=ALGORITHM_LABELS[alg]) for alg in ALGORITHMS
    ], loc="center right", frameon=False, fontsize=9)
    for ax in axes[-1, :]:
        ax.set_xlabel("Моделируемое время, с")
    fig.savefig(path, dpi=170, facecolor="white")
    plt.close(fig)


def plot_all(root, data, config):
    sns.set_theme(style="whitegrid", font="DejaVu Sans", context="notebook",
                  rc={"axes.spines.top": False, "axes.spines.right": False,
                      "grid.color": "#e6e9ef"})
    out = root / "plots"
    out.mkdir(parents=True, exist_ok=True)
    comparison(out / "comparison_bars.png", data, "bars", config["sample_s"])
    comparison(out / "comparison_boxplot.png", data, "box", config["sample_s"])
    for scenario in SCENARIOS:
        if scenario in set(data.windows.scenario):
            time_chart(out / f"time_{scenario}.png", data, scenario, config)
