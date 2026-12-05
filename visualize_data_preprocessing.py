"""Create a visualization dashboard for the preprocessed disruption dataset."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


DEFAULT_CLEANED = "datasets/processed/supply_chain_disruption_recovery_clean.csv"
DEFAULT_REPORT = "datasets/processed/supply_chain_disruption_recovery_clean_report.json"


def load_cleaned_rows(cleaned_path):
    with Path(cleaned_path).open("r", encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def load_report(report_path):
    report_file = Path(report_path)
    if not report_file.exists():
        return None
    with report_file.open("r", encoding="utf-8") as source:
        return json.load(source)


def numeric_values(rows, field):
    values = []
    for row in rows:
        try:
            value = float(row[field])
            if value == value:
                values.append(value)
        except (KeyError, TypeError, ValueError):
            continue
    return values


def generate_preprocessing_graphs(
    cleaned_path=DEFAULT_CLEANED,
    report_path=DEFAULT_REPORT,
    output_path=None,
):
    cleaned_file = Path(cleaned_path)
    rows = load_cleaned_rows(cleaned_file)
    report = load_report(report_path)
    output_file = Path(output_path) if output_path else cleaned_file.with_name(
        cleaned_file.stem + "_graphs.png"
    )
    output_file.parent.mkdir(parents=True, exist_ok=True)

    figure, axes = plt.subplots(2, 3, figsize=(18, 11))
    figure.suptitle("AtmoGraph Data Preprocessing Dashboard", fontsize=16)

    if report:
        disposition = [
            report.get("accepted_rows", 0),
            report.get("rejected_rows", 0),
            report.get("blank_rows", 0),
        ]
    else:
        disposition = [len(rows), 0, 0]
    axes[0, 0].bar(
        ["Accepted", "Rejected", "Blank"],
        disposition,
        color=["#2A9D8F", "#E76F51", "#E9C46A"],
    )
    axes[0, 0].set_title("Row Quality")
    axes[0, 0].set_ylabel("Rows")
    axes[0, 0].grid(axis="y", alpha=0.25)

    industry_counts = {}
    for row in rows:
        industry = row.get("industry", "Unknown")
        industry_counts[industry] = industry_counts.get(industry, 0) + 1
    industries = list(industry_counts)
    counts = [industry_counts[industry] for industry in industries]
    axes[0, 1].barh(industries, counts, color="#457B9D")
    axes[0, 1].set_title("Accepted Rows by Industry")
    axes[0, 1].set_xlabel("Count")
    axes[0, 1].invert_yaxis()

    numeric_fields = (
        ("production_impact_pct", "Production Impact (%)"),
        ("revenue_loss_usd", "Revenue Loss (USD)"),
        ("full_recovery_days", "Full Recovery (Days)"),
        ("composite_risk_score", "Composite Risk"),
    )
    for field, label in numeric_fields:
        values = numeric_values(rows, field)
        if values:
            axes[1, 0].hist(values, bins=20, alpha=0.55, label=label)
    axes[1, 0].set_title("Numeric Feature Distributions")
    axes[1, 0].set_xlabel("Value")
    axes[1, 0].set_ylabel("Frequency")
    axes[1, 0].legend(fontsize=8)
    axes[1, 0].grid(axis="y", alpha=0.25)

    category_fields = (
        "disruption_type",
        "supplier_region",
        "supplier_size",
        "response_type",
    )
    category_labels = []
    category_counts = []
    for field in category_fields:
        values = {}
        for row in rows:
            category = row.get(field, "Unknown")
            values[category] = values.get(category, 0) + 1
        if values:
            top_category = max(values, key=values.get)
            category_labels.append(field.replace("_", " ").title())
            category_counts.append(values[top_category])
    axes[1, 1].bar(
        category_labels,
        category_counts,
        color=["#6A4C93", "#1D3557", "#F4A261", "#E63946"],
    )
    axes[1, 1].set_title("Most Frequent Category per Field")
    axes[1, 1].set_ylabel("Rows")
    axes[1, 1].tick_params(axis="x", rotation=20)

    risk_counts = {"Low": 0, "Medium": 0, "High": 0}
    for row in rows:
        risk_band = row.get("composite_risk_band", "Unknown")
        if risk_band in risk_counts:
            risk_counts[risk_band] += 1
    if sum(risk_counts.values()) > 0:
        axes[1, 2].pie(
            risk_counts.values(),
            labels=risk_counts.keys(),
            colors=["#2A9D8F", "#E9C46A", "#E76F51"],
            autopct="%1.1f%%",
            startangle=90,
            wedgeprops={"edgecolor": "white"},
        )
    else:
        axes[1, 2].text(
            0.5,
            0.5,
            "Risk bands unavailable",
            ha="center",
            va="center",
            fontsize=11,
        )
    axes[1, 2].set_title("Composite Risk Distribution")
    axes[1, 2].axis("equal")

    axes[0, 2].axis("off")
    axes[0, 2].text(
        0.05,
        0.90,
        "Dataset Summary",
        fontsize=13,
        fontweight="bold",
    )
    summary_lines = [
        "Cleaned rows: {}".format(len(rows)),
        "Numeric features: {}".format(
            sum(
                1
                for field in rows[0]
                if field in {
                    "supplier_tier",
                    "disruption_severity",
                    "production_impact_pct",
                    "revenue_loss_usd",
                    "response_time_days",
                    "partial_recovery_days",
                    "full_recovery_days",
                }
            )
            if rows
            else 0
        ),
        "Rejection rate: {:.1f}%".format(
            report["rejected_rows"] / report["input_rows"] * 100.0
            if report and report.get("input_rows")
            else 0.0
        ),
    ]
    axes[0, 2].text(
        0.05,
        0.72,
        "\n".join(summary_lines),
        fontsize=11,
        va="top",
        linespacing=1.8,
    )

    figure.tight_layout(rect=[0, 0, 1, 0.96])
    figure.savefig(output_file, dpi=150)
    plt.close(figure)
    return str(output_file.resolve())


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate graphs for the cleaned AtmoGraph disruption dataset."
    )
    parser.add_argument("--cleaned", default=DEFAULT_CLEANED)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    parser.add_argument("--output", help="Destination PNG path")
    args = parser.parse_args(argv)
    output = generate_preprocessing_graphs(
        args.cleaned,
        args.report,
        args.output,
    )
    print("Preprocessing graphs saved to:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
