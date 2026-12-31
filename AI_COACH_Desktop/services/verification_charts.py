from collections import Counter, defaultdict
from io import BytesIO
from statistics import median
from textwrap import shorten

from ..core.sport_registry import exercise_name
from .verification_metrics import mean_available


BLUE, TEAL, GOLD, INK, GRID = "#2562d4", "#16827a", "#ae5a0c", "#182b47", "#dbe5f4"


def render_chart(kind, data):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    size = {"scores": (11.2, 6.1), "badminton": (10., 3.1), "quality": (11.8, 6.0),
            "performance": (10.6, 3.2), "sessions": (10.6, 3.1)}[kind]
    fig = Figure(figsize=size, dpi=130, facecolor="#f8fbff", layout="constrained")
    FigureCanvasAgg(fig)
    {"scores": _scores, "badminton": _badminton, "quality": _quality,
     "performance": _performance, "sessions": _sessions}[kind](fig, data)
    for axis in fig.axes:
        axis.tick_params(labelsize=8, colors=INK)
        axis.set_axisbelow(True)
        for spine in axis.spines.values():
            spine.set_color(GRID)
        if axis.axison:
            axis.set_facecolor("#ffffff")
    output = BytesIO()
    fig.savefig(output, format="png")
    return output.getvalue()


def _empty(ax, text="Chưa đủ dữ liệu"):
    ax.text(.5, .5, text, transform=ax.transAxes, ha="center", va="center", color=INK, fontsize=9)
    ax.axis("off")


def _scores(fig, data):
    scatter, bars, hist, ba = fig.subplots(2, 2).ravel()
    phase = data["phase"]
    pairs = [(r["coach"], r["ai"]) for r in phase["rows"] if r["delta"] is not None]
    for ax, title in ((scatter, "AI và trung bình hai HLV"), (bars, "MAE theo pha"),
                      (hist, "Phân bố sai lệch AI − HLV"), (ba, "Bland–Altman")):
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.grid(True, color=GRID, alpha=.6)
    phase_values = [(p["label"], p["values"][0]["value"]) for p in data["phases"] if p["values"][0]["value"] is not None]
    if phase_values:
        labels, values = zip(*phase_values)
        bars.bar(labels, values, color=TEAL)
        bars.set_ylabel("Điểm")
    else:
        _empty(bars)
    if not pairs:
        for ax in (scatter, hist, ba):
            _empty(ax)
        return
    coach, ai = zip(*pairs)
    low, high = min(*coach, *ai) - 3, max(*coach, *ai) + 3
    scatter.scatter(coach, ai, color=BLUE, edgecolors="white", linewidths=.5, s=34)
    scatter.plot((low, high), (low, high), linestyle="--", color=TEAL, label="y = x")
    scatter.set_xlim(low, high)
    scatter.set_ylim(low, high)
    scatter.set_aspect("equal", adjustable="box")
    scatter.set_xlabel("Trung bình HLV (điểm)")
    scatter.set_ylabel("AI (điểm)")
    scatter.legend(fontsize=8)
    deltas = [p - r for r, p in pairs]
    hist.hist(deltas, bins=min(10, max(3, len(pairs))), color=BLUE, edgecolor="white")
    hist.axvline(0, linestyle="--", color=TEAL)
    hist.set_xlabel("AI − HLV (điểm)")
    hist.set_ylabel("Số cặp")
    if phase["loa"]:
        ba.scatter([(r + p) / 2 for r, p in pairs], deltas, color=BLUE, s=30)
        ba.axhline(phase["values"][2]["value"], color=TEAL, label="Bias")
        for bound in phase["loa"]:
            ba.axhline(bound, linestyle="--", color=GOLD)
        ba.set_xlabel("Trung bình AI và HLV (điểm)")
        ba.set_ylabel("AI − HLV (điểm)")
    else:
        _empty(ba)


def _badminton(fig, data):
    ax = fig.subplots()
    ax.set_title("Phân bố điểm kỹ thuật theo vai trò", loc="left", fontsize=11, color=INK)
    values = [row for row in data if row["score"] is not None]
    if not values:
        _empty(ax)
        return
    for role, name, color, x in (("coach", "HLV", TEAL, 0), ("trainee", "Học viên", BLUE, 1)):
        scores = [r["score"] for r in values if r.get("role") == role]
        offsets = [x + ((i % 7) - 3) * .025 for i in range(len(scores))]
        ax.scatter(offsets, scores, color=color, edgecolor="white", s=46)
        if scores:
            ax.hlines(median(scores), x - .22, x + .22, color=color)
    ax.set(xlim=(-.45, 1.45), ylim=(0, 105), ylabel="Điểm từ engine")
    ax.set_xticks([0, 1], ["HLV", "Học viên"])
    ax.grid(axis="y", color=GRID)
    ax.text(.99, .04, "Đường ngang: trung vị", transform=ax.transAxes, ha="right", fontsize=8, color=INK)


def _quality(fig, sessions):
    import numpy as np

    coverage, joint, alerts, proxy = fig.subplots(2, 2).ravel()
    sessions = sessions[:24]
    coverage.set_title("Tỷ lệ dữ liệu hợp lệ theo phiên", loc="left", fontsize=10)
    coverage.set_ylabel("%")
    recent = list(reversed(sessions))
    names = [row["uid"][:7] for row in recent]
    for key, name, color in (("tracked_pct", "Frame bắt được người", BLUE), ("feature_mean", "Đặc trưng hợp lệ", TEAL),
                             ("joint_mean", "Khớp hợp lệ", GOLD)):
        values = [r[key] for r in recent]
        if any(v is not None for v in values):
            coverage.plot(range(len(values)), [np.nan if v is None else v for v in values], marker="o",
                          markersize=3, color=color, label=name)
    if coverage.lines:
        ixs = range(0, len(names), max(1, len(names) // 6))
        coverage.set_xticks(list(ixs), [names[i] for i in ixs], rotation=25)
        coverage.set_ylim(0, 105)
        coverage.legend(fontsize=7, loc="lower right")
        coverage.grid(color=GRID)
    else:
        _empty(coverage)
    joint.set_title("Heatmap tỷ lệ hợp lệ theo khớp", loc="left", fontsize=10)
    measured = [row for row in sessions if any(v is not None for v in row["joints"].values())][:10]
    keys = list(dict.fromkeys(key for row in measured for key in row["joints"]))
    if keys:
        matrix = [[row["joints"].get(key, np.nan) for key in keys] for row in measured]
        heatmap = joint.imshow(np.ma.masked_invalid(np.array(matrix, dtype=float)), cmap="YlGnBu", vmin=0, vmax=100, aspect="auto")
        stride = max(1, (len(keys) + 10) // 11)
        joint.set_xticks(range(0, len(keys), stride), [keys[i].replace("_", " ") for i in range(0, len(keys), stride)], rotation=45, ha="right")
        joint.set_yticks(range(len(measured)), [r["uid"][:7] for r in measured])
        fig.colorbar(heatmap, ax=joint, shrink=.8, label="%")
    else:
        _empty(joint)
    alerts.set_title("Cảnh báo lặp lại nhiều nhất", loc="left", fontsize=10)
    counts = Counter(w for row in sessions for w in row["alerts"])
    if counts:
        names, values = zip(*counts.most_common(5))
        alerts.barh([shorten(name, width=39, placeholder="…") for name in names], values, color=GOLD)
        alerts.invert_yaxis()
        alerts.set_xlabel("Số phiên có cảnh báo")
    else:
        _empty(alerts, "Chưa có cảnh báo được ghi nhận")
    proxy.set_title("Pose Reliability Proxy (0–1)", loc="left", fontsize=10)
    values = [(r["uid"][:7], r["proxy"]) for r in sessions if r["proxy"] is not None][:10]
    if values:
        names, vals = zip(*values)
        proxy.bar(names, vals, color=TEAL)
        proxy.tick_params(axis="x", rotation=28)
        proxy.set_ylim(0, 1.05)
    else:
        _empty(proxy, "Chưa có proxy do engine cung cấp")


def _performance(fig, sessions):
    left, right = fig.subplots(1, 2)
    by_exercise = defaultdict(list)
    for r in sessions:
        if r["processing_s"] is not None:
            by_exercise[r["exercise"]].append(r["processing_s"])
    left.set_title("Thời gian xử lý theo bài tập", loc="left", fontsize=10)
    if by_exercise:
        labels = [exercise_name(key) for key in by_exercise]
        left.barh(labels, [mean_available(xs) for xs in by_exercise.values()], color=BLUE, alpha=.75, label="Trung bình")
        left.scatter([median(xs) for xs in by_exercise.values()], labels, color=TEAL, label="Trung vị", zorder=5)
        left.legend(fontsize=8)
        left.set_xlabel("Giây")
    else:
        _empty(left)
    right.set_title("Thời lượng video và thời gian xử lý", loc="left", fontsize=10)
    points = [(r["video_s"], r["processing_s"]) for r in sessions if r["processing_ratio"] is not None]
    if points:
        x, y = zip(*points)
        right.scatter(x, y, color=BLUE)
        right.set_xlabel("Thời lượng video (giây)")
        right.set_ylabel("Thời gian xử lý (giây)")
        right.grid(color=GRID)
    else:
        _empty(right)


def _sessions(fig, sessions):
    ax = fig.subplots()
    ax.set_title("Điểm kỹ thuật trong các phiên Desktop", loc="left", fontsize=10)
    data = [x for x in sessions if x["score"] is not None][:14]
    if data:
        ax.bar([r["uid"][:7] for r in data], [r["score"] for r in data], color=BLUE)
        ax.set_ylabel("Điểm (0–100)")
        ax.set_ylim(0, 105)
        ax.tick_params(axis="x", rotation=25)
    else:
        _empty(ax)

