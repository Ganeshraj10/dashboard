# src/dashboard/app.py
from flask import Flask, render_template, request, send_file
import pandas as pd
import plotly.express as px
import plotly.io as pio
import io
import os

app = Flask(__name__)

DATA_SIM = r"C:\Desktop\hackathon\data\simulation_results.csv"
DATA_CONF = r"C:\Desktop\hackathon\data\conflicts_report.csv"
DATA_EVAL = r"C:\Desktop\hackathon\data\evaluation_results.csv"


def load_simulation():
    if not os.path.exists(DATA_SIM):
        return pd.DataFrame()
    df = pd.read_csv(DATA_SIM)
    # parse datetimes safely
    for col in ["scheduled_departure", "scheduled_arrival", "optimized_departure", "optimized_arrival"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def load_conflicts():
    if not os.path.exists(DATA_CONF):
        return pd.DataFrame()
    return pd.read_csv(DATA_CONF)


def load_evaluation():
    if not os.path.exists(DATA_EVAL):
        return pd.DataFrame()
    return pd.read_csv(DATA_EVAL)


def filter_df(sim_df, section_filter, platform_filter):
    if sim_df is None or sim_df.empty:
        return sim_df
    filtered = sim_df.copy()
    if section_filter and section_filter != "all":
        filtered = filtered[filtered["section_id"] == section_filter]
    if platform_filter and platform_filter != "all":
        filtered = filtered[filtered["platform_id"].astype(str) == platform_filter]
    return filtered


@app.route("/", methods=["GET", "POST"])
def index():
    sim_df = load_simulation()
    conflicts_df = load_conflicts()
    eval_df = load_evaluation()

    # read filters from form (POST) or querystring (GET)
    section_filter = request.form.get("section_id") or request.args.get("section_id") or "all"
    platform_filter = request.form.get("platform_id") or request.args.get("platform_id") or "all"

    # KPIs calculation (from simulation results if available else evaluation)
    total_trains = sim_df["train_id"].nunique() if not sim_df.empty else 0
    conflicts_count = len(conflicts_df) if not conflicts_df.empty else 0
    avg_delay = sim_df["delay_min"].mean() if ("delay_min" in sim_df.columns and not sim_df.empty) else 0.0
    max_delay = sim_df["delay_min"].max() if ("delay_min" in sim_df.columns and not sim_df.empty) else 0.0
    on_time_pct = (sim_df["on_time"].mean() * 100) if ("on_time" in sim_df.columns and not sim_df.empty) else 0.0

    kpis = {
        "total_trains": int(total_trains),
        "conflicts_detected": int(conflicts_count),
        "avg_delay_min": round(float(avg_delay or 0.0), 2),
        "max_delay_min": round(float(max_delay or 0.0), 2),
        "on_time_pct": round(float(on_time_pct or 0.0), 1)
    }

    # Build charts only if sim_df present
    gantt_scheduled_html = gantt_optimized_html = None
    section_util_html = delay_hist_html = None

    filtered = filter_df(sim_df, section_filter, platform_filter)

    if filtered is not None and not filtered.empty:
        hover_cols = ["section_id", "platform_id", "junction_id", "travel_time_min", "delay_min"]

        fig_s = px.timeline(
            filtered,
            x_start="scheduled_departure",
            x_end="scheduled_arrival",
            y="train_id",
            color="section_id",
            hover_data=hover_cols,
            title="Scheduled Movements"
        )
        fig_s.update_yaxes(autorange="reversed")
        gantt_scheduled_html = pio.to_html(fig_s, full_html=False)

        fig_o = px.timeline(
            filtered,
            x_start="optimized_departure",
            x_end="optimized_arrival",
            y="train_id",
            color="section_id",
            hover_data=hover_cols,
            title="Optimized Movements"
        )
        fig_o.update_yaxes(autorange="reversed")
        gantt_optimized_html = pio.to_html(fig_o, full_html=False)

        # Section utilization (count trains per section)
        sec_counts = filtered.groupby("section_id")["train_id"].nunique().reset_index(name="trains")
        if not sec_counts.empty:
            fig_sec = px.bar(sec_counts.sort_values("trains", ascending=False),
                             x="section_id", y="trains", title="Trains per Section")
            section_util_html = pio.to_html(fig_sec, full_html=False)

        # Delay distribution histogram
        if "delay_min" in filtered.columns:
            fig_hist = px.histogram(filtered, x="delay_min", nbins=30, title="Delay Distribution (min)")
            delay_hist_html = pio.to_html(fig_hist, full_html=False)

    # Unique filter lists to populate dropdowns
    section_options = sorted(sim_df["section_id"].dropna().unique().tolist()) if not sim_df.empty else []
    platform_options = sorted(sim_df["platform_id"].dropna().unique().tolist()) if not sim_df.empty else []

    # Convert top-of-page small tables to HTML
    conflicts_html = conflicts_df.head(50).to_html(classes="table table-sm table-striped", index=False) if not conflicts_df.empty else None

    return render_template(
        "index.html",
        kpis=kpis,
        gantt_scheduled=gantt_scheduled_html,
        gantt_optimized=gantt_optimized_html,
        section_util_html=section_util_html,
        delay_hist_html=delay_hist_html,
        conflicts_html=conflicts_html,
        section_options=section_options,
        platform_options=platform_options,
        section_filter=section_filter,
        platform_filter=platform_filter
    )


@app.route("/download_filtered", methods=["POST"])
def download_filtered():
    sim_df = load_simulation()
    section_filter = request.form.get("section_id") or "all"
    platform_filter = request.form.get("platform_id") or "all"
    filtered = filter_df(sim_df, section_filter, platform_filter)
    if filtered is None or filtered.empty:
        return "No data for selected filters", 400

    buf = io.StringIO()
    filtered.to_csv(buf, index=False)
    buf.seek(0)
    return send_file(
        io.BytesIO(buf.getvalue().encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name="filtered_schedule.csv"
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
