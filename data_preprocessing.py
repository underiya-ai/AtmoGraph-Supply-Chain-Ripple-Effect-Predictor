"""Streaming validation and cleaning for AtmoGraph disruption datasets."""

import argparse
import csv
import json
import math
import os
import re
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path


FIELDS = (
    "disruption_id",
    "disruption_type",
    "industry",
    "supplier_tier",
    "supplier_region",
    "supplier_size",
    "has_backup_supplier",
    "disruption_severity",
    "production_impact_pct",
    "revenue_loss_usd",
    "response_type",
    "response_time_days",
    "partial_recovery_days",
    "full_recovery_days",
    "permanent_supplier_change",
)

INTEGER_RANGES = {
    "supplier_tier": (1, 4),
    "disruption_severity": (1, 5),
    "response_time_days": (0, None),
    "partial_recovery_days": (0, None),
    "full_recovery_days": (0, None),
}

DECIMAL_RANGES = {
    "production_impact_pct": (0.0, 100.0),
    "revenue_loss_usd": (0.0, None),
}

DERIVED_FIELDS = ("revenue_loss_outlier",)

BOOLEAN_FIELDS = (
    "has_backup_supplier",
    "permanent_supplier_change",
)

CATEGORY_VALUES = {
    "disruption_type": (
        "Cyber Attack",
        "Factory Incident",
        "Geopolitical",
        "Labor Strike",
        "Natural Disaster",
        "Port Congestion",
    ),
    "industry": (
        "Aerospace",
        "Automotive",
        "Consumer Goods",
        "Electronics",
        "Pharmaceuticals",
    ),
    "supplier_region": (
        "Africa/Middle East",
        "Asia-Pacific",
        "Europe",
        "North America",
        "South America",
    ),
    "supplier_size": ("Large", "Medium", "Small"),
    "response_type": (
        "Alternative Supplier",
        "Combined Strategy",
        "Customer Delay",
        "Inventory Buffer",
        "Production Reroute",
    ),
}

# Preprocessing feature catalog:
# 24 category indicators, 2 boolean indicators, 10 numeric transforms,
# 8 ratio/interaction features, 8 ordinal/bucket features, and 10 risk features.
CATEGORY_DERIVED_FIELDS = tuple(
    "{}_{}".format(field, re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_"))
    for field, values in CATEGORY_VALUES.items()
    for value in values
)
NUMERIC_DERIVED_FIELDS = (
    "supplier_tier_normalized",
    "disruption_severity_normalized",
    "production_impact_normalized",
    "revenue_loss_log10",
    "recovery_gap_days",
    "response_to_partial_ratio",
    "partial_to_full_ratio",
    "revenue_per_recovery_day",
    "revenue_per_impact_pct",
    "days_to_recover_per_severity",
)
INTERACTION_DERIVED_FIELDS = (
    "severity_impact_interaction",
    "severity_recovery_interaction",
    "tier_impact_interaction",
    "tier_revenue_interaction",
    "backup_severity_interaction",
    "change_recovery_interaction",
    "backup_change_interaction",
    "high_impact_low_severity",
)
ORDINAL_DERIVED_FIELDS = (
    "supplier_size_ordinal",
    "response_speed_band",
    "impact_band",
    "severity_band",
    "recovery_band",
    "revenue_band",
    "recovery_gap_band",
    "supplier_tier_band",
)
RISK_DERIVED_FIELDS = (
    "has_backup_supplier_flag",
    "permanent_supplier_change_flag",
    "composite_risk_score",
    "composite_risk_band",
    "high_revenue_risk",
    "no_backup_high_severity",
    "permanent_change_slow_recovery",
    "fast_response_slow_recovery",
    "critical_production_impact",
    "slow_full_recovery",
)
OPERATIONAL_DERIVED_FIELDS = (
    "response_efficiency_ratio",
    "partial_recovery_progress",
    "full_recovery_load",
    "impact_per_recovery_day",
    "recovery_pressure_score",
    "response_buffer_days",
    "revenue_exposure_per_day",
    "recovery_resilience_score",
    "impact_weighted_revenue",
    "loss_per_recovery_day",
    "operational_continuity_score",
    "severity_adjusted_revenue_loss",
)
DERIVED_FIELDS = (
    ("revenue_loss_outlier",)
    + CATEGORY_DERIVED_FIELDS
    + NUMERIC_DERIVED_FIELDS
    + INTERACTION_DERIVED_FIELDS
    + ORDINAL_DERIVED_FIELDS
    + RISK_DERIVED_FIELDS
    + OPERATIONAL_DERIVED_FIELDS
)

BOOLEAN_VALUES = {
    "true": "True",
    "t": "True",
    "yes": "True",
    "y": "True",
    "1": "True",
    "false": "False",
    "f": "False",
    "no": "False",
    "n": "False",
    "0": "False",
}


def _normalize_header(value):
    normalized = unicodedata.normalize("NFKC", value or "")
    normalized = normalized.lstrip("\ufeff").strip().casefold()
    return re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")


def _normalize_text(value):
    normalized = unicodedata.normalize("NFKC", value or "")
    return " ".join(normalized.split())


def _normalize_category(field, value):
    text = _normalize_text(value)
    if not text:
        raise ValueError("value is required")
    candidates = CATEGORY_VALUES.get(field)
    if candidates is None:
        return text
    known = {candidate.casefold(): candidate for candidate in candidates}
    if text.casefold() not in known:
        raise ValueError(
            "must be one of: {}".format(", ".join(candidates))
        )
    return known[text.casefold()]


def _quantile(sorted_values, quantile):
    if not sorted_values:
        return None
    position = (len(sorted_values) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return (
        sorted_values[lower] * (1.0 - fraction)
        + sorted_values[upper] * fraction
    )


def _parse_integer(field, value):
    text = _normalize_text(value)
    if not re.fullmatch(r"[+-]?\d+", text):
        raise ValueError("must be a whole number")
    number = int(text)
    minimum, maximum = INTEGER_RANGES[field]
    if number < minimum:
        raise ValueError("must be at least {}".format(minimum))
    if maximum is not None and number > maximum:
        raise ValueError("must be at most {}".format(maximum))
    return str(number), number


def _parse_decimal(field, value):
    text = _normalize_text(value)
    try:
        number = float(text)
    except ValueError:
        raise ValueError("must be a number")
    if not math.isfinite(number):
        raise ValueError("must be finite")
    minimum, maximum = DECIMAL_RANGES[field]
    if number < minimum:
        raise ValueError("must be at least {}".format(minimum))
    if maximum is not None and number > maximum:
        raise ValueError("must be at most {}".format(maximum))
    return format(number, ".15g"), number


def _normalize_record(record):
    cleaned = {}
    errors = []
    numeric_values = {}
    for field in FIELDS:
        value = _normalize_text(record.get(field))
        if not value:
            errors.append("{}: value is required".format(field))
            continue

        try:
            if field == "disruption_id":
                cleaned[field] = value.upper()
            elif field in INTEGER_RANGES:
                cleaned[field], numeric_values[field] = _parse_integer(
                    field, value
                )
            elif field in DECIMAL_RANGES:
                cleaned[field], numeric_values[field] = _parse_decimal(
                    field, value
                )
            elif field in BOOLEAN_FIELDS:
                normalized = value.casefold()
                if normalized not in BOOLEAN_VALUES:
                    raise ValueError(
                        "must be true/false, yes/no, y/n, t/f, or 1/0"
                    )
                cleaned[field] = BOOLEAN_VALUES[normalized]
            elif field in CATEGORY_VALUES:
                cleaned[field] = _normalize_category(field, value)
            else:
                cleaned[field] = value
        except ValueError as error:
            errors.append("{}: {}".format(field, error))

    response = numeric_values.get("response_time_days")
    partial = numeric_values.get("partial_recovery_days")
    full = numeric_values.get("full_recovery_days")
    if response is not None and partial is not None and response > partial:
        errors.append(
            "partial_recovery_days: must be greater than or equal to "
            "response_time_days"
        )
    if response is not None and full is not None and response > full:
        errors.append(
            "full_recovery_days: must be greater than or equal to "
            "response_time_days"
        )
    if partial is not None and full is not None and full < partial:
        errors.append(
            "full_recovery_days: must be greater than or equal to "
            "partial_recovery_days"
        )
    return cleaned, errors, numeric_values


def _validate_headers(raw_headers):
    if not raw_headers or any(header is None for header in raw_headers):
        raise ValueError("CSV must have one non-empty header row.")
    normalized = [_normalize_header(header) for header in raw_headers]
    if any(not header for header in normalized):
        raise ValueError("CSV headers cannot be blank.")
    duplicates = sorted(
        header for header, count in Counter(normalized).items() if count > 1
    )
    if duplicates:
        raise ValueError(
            "CSV has duplicate headers after normalization: {}".format(
                ", ".join(duplicates)
            )
        )
    missing = [field for field in FIELDS if field not in normalized]
    if missing:
        raise ValueError(
            "CSV is missing required columns: {}".format(", ".join(missing))
        )
    return normalized


def _prepare_output_paths(input_path, output_path, reject_path, report_path):
    input_resolved = Path(input_path).resolve()
    output_resolved = Path(output_path).resolve()
    reject_resolved = Path(reject_path).resolve()
    report_resolved = Path(report_path).resolve()
    destinations = (output_resolved, reject_resolved, report_resolved)
    if len(set(destinations)) != len(destinations):
        raise ValueError("Output, rejects, and report paths must be different.")
    if input_resolved in destinations:
        raise ValueError("Output files must not overwrite the input dataset.")
    return input_resolved, output_resolved, reject_resolved, report_resolved


def _temporary_file(destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        prefix="." + destination.name + ".",
        suffix=".tmp",
        dir=str(destination.parent),
        delete=False,
    )
    return handle


def _value_band(value, low, high):
    if value < low:
        return "Low"
    if value > high:
        return "High"
    return "Medium"


def _derive_features(cleaned, outlier_lower_bound, outlier_upper_bound):
    """Create stable numeric, categorical, interaction, and risk features."""
    derived = dict(cleaned)

    for field, values in CATEGORY_VALUES.items():
        source = cleaned[field]
        for value in values:
            suffix = re.sub(
                r"[^a-z0-9]+", "_", value.casefold()
            ).strip("_")
            derived["{}_{}".format(field, suffix)] = str(source == value)

    tier = int(cleaned["supplier_tier"])
    severity = int(cleaned["disruption_severity"])
    impact = float(cleaned["production_impact_pct"])
    revenue = float(cleaned["revenue_loss_usd"])
    response_days = int(cleaned["response_time_days"])
    partial_days = int(cleaned["partial_recovery_days"])
    full_days = int(cleaned["full_recovery_days"])
    backup = cleaned["has_backup_supplier"] == "True"
    permanent_change = cleaned["permanent_supplier_change"] == "True"
    gap = full_days - partial_days

    derived["revenue_loss_outlier"] = str(
        outlier_lower_bound is not None
        and (revenue < outlier_lower_bound or revenue > outlier_upper_bound)
    )
    derived["supplier_tier_normalized"] = format((tier - 1) / 3.0, ".15g")
    derived["disruption_severity_normalized"] = format((severity - 1) / 4.0, ".15g")
    derived["production_impact_normalized"] = format(impact / 100.0, ".15g")
    derived["revenue_loss_log10"] = format(
        math.log10(revenue) if revenue > 0 else 0.0, ".15g"
    )
    derived["recovery_gap_days"] = str(gap)
    derived["response_to_partial_ratio"] = format(
        response_days / partial_days if partial_days else 0.0, ".15g"
    )
    derived["partial_to_full_ratio"] = format(
        partial_days / full_days if full_days else 0.0, ".15g"
    )
    derived["revenue_per_recovery_day"] = format(
        revenue / full_days if full_days else revenue, ".15g"
    )
    derived["revenue_per_impact_pct"] = format(
        revenue / impact if impact else revenue, ".15g"
    )
    derived["days_to_recover_per_severity"] = format(
        full_days / severity, ".15g"
    )

    derived["severity_impact_interaction"] = format(severity * impact, ".15g")
    derived["severity_recovery_interaction"] = format(severity * full_days, ".15g")
    derived["tier_impact_interaction"] = format(tier * impact, ".15g")
    derived["tier_revenue_interaction"] = format(tier * revenue, ".15g")
    derived["backup_severity_interaction"] = str(int(backup) * severity)
    derived["change_recovery_interaction"] = str(int(permanent_change) * full_days)
    derived["backup_change_interaction"] = str(int(backup and permanent_change))
    derived["high_impact_low_severity"] = str(impact >= 50.0 and severity <= 2)

    size_ordinals = {"Small": 1, "Medium": 2, "Large": 3}
    derived["supplier_size_ordinal"] = str(size_ordinals[cleaned["supplier_size"]])
    derived["response_speed_band"] = _value_band(response_days, 3, 14)
    derived["impact_band"] = _value_band(impact, 25.0, 60.0)
    derived["severity_band"] = _value_band(severity, 2, 4)
    derived["recovery_band"] = _value_band(full_days, 30, 90)
    derived["revenue_band"] = _value_band(
        revenue,
        outlier_lower_bound if outlier_lower_bound is not None else 250000.0,
        outlier_upper_bound if outlier_upper_bound is not None else 3000000.0,
    )
    derived["recovery_gap_band"] = _value_band(gap, 15, 60)
    derived["supplier_tier_band"] = _value_band(tier, 2, 3)

    derived["has_backup_supplier_flag"] = str(int(backup))
    derived["permanent_supplier_change_flag"] = str(int(permanent_change))
    risk_score = (
        severity * 12
        + impact * 0.5
        + tier * 4
        + (0 if backup else 18)
        + (12 if permanent_change else 0)
        + min(full_days / 10.0, 30.0)
    )
    risk_score = min(100.0, risk_score)
    derived["composite_risk_score"] = format(risk_score, ".15g")
    derived["composite_risk_band"] = (
        "High" if risk_score >= 70 else "Medium" if risk_score >= 40 else "Low"
    )
    derived["high_revenue_risk"] = str(
        outlier_lower_bound is not None
        and revenue > outlier_upper_bound
    )
    derived["no_backup_high_severity"] = str(not backup and severity >= 4)
    derived["permanent_change_slow_recovery"] = str(
        permanent_change and full_days >= 90
    )
    derived["fast_response_slow_recovery"] = str(
        response_days <= 3 and full_days >= 90
    )
    derived["critical_production_impact"] = str(impact >= 75.0)
    derived["slow_full_recovery"] = str(full_days >= 180)
    derived["response_efficiency_ratio"] = format(
        partial_days / response_days if response_days else 1.0,
        ".15g",
    )
    derived["partial_recovery_progress"] = format(
        partial_days / full_days if full_days else 0.0,
        ".15g",
    )
    derived["full_recovery_load"] = format(
        full_days * (1.0 + impact / 100.0),
        ".15g",
    )
    derived["impact_per_recovery_day"] = format(
        impact / full_days if full_days else impact,
        ".15g",
    )
    derived["recovery_pressure_score"] = format(
        min(
            100.0,
            severity * 8
            + impact * 0.35
            + min(full_days / 2.0, 40.0)
            + (15.0 if not backup else 0.0),
        ),
        ".15g",
    )
    derived["response_buffer_days"] = str(partial_days - response_days)
    derived["revenue_exposure_per_day"] = format(
        revenue / full_days if full_days else revenue,
        ".15g",
    )
    resilience_score = (
        (25.0 if backup else 0.0)
        + (10.0 if not permanent_change else 0.0)
        + ((tier - 1) * 5.0)
        + min(response_days * 2.0, 20.0)
        - min(full_days / 10.0, 30.0)
    )
    derived["recovery_resilience_score"] = format(
        max(0.0, min(100.0, 100.0 - resilience_score)),
        ".15g",
    )
    derived["impact_weighted_revenue"] = format(
        revenue * (impact / 100.0),
        ".15g",
    )
    derived["loss_per_recovery_day"] = format(
        (revenue * impact / 100.0) / full_days
        if full_days else revenue * impact / 100.0,
        ".15g",
    )
    continuity_score = (
        (100.0 - impact)
        - (severity * 5.0)
        - (full_days * 0.25)
        + (20.0 if backup else 0.0)
    )
    derived["operational_continuity_score"] = format(
        max(0.0, min(100.0, continuity_score)),
        ".15g",
    )
    derived["severity_adjusted_revenue_loss"] = format(
        revenue * (severity / 5.0) * (impact / 100.0),
        ".15g",
    )

    return derived


def preprocess_csv(input_path, output_path, reject_path=None, report_path=None):
    """Clean a CSV in one pass, separating invalid rows and writing a report."""
    input_path = Path(input_path)
    output_path = Path(output_path)
    reject_path = Path(reject_path or output_path.with_name(
        output_path.stem + "_rejected.csv"
    ))
    report_path = Path(report_path or output_path.with_name(
        output_path.stem + "_report.json"
    ))
    input_path, output_path, reject_path, report_path = _prepare_output_paths(
        input_path, output_path, reject_path, report_path
    )

    temporary_paths = []
    handles = []
    try:
        with input_path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            _validate_headers(reader.fieldnames)
            clean_handle = _temporary_file(output_path)
            handles.append(clean_handle)
            temporary_paths.append(Path(clean_handle.name))
            reject_handle = _temporary_file(reject_path)
            handles.append(reject_handle)
            temporary_paths.append(Path(reject_handle.name))
            report_handle = _temporary_file(report_path)
            handles.append(report_handle)
            temporary_paths.append(Path(report_handle.name))

            clean_writer = csv.DictWriter(
                clean_handle, fieldnames=FIELDS, extrasaction="ignore"
            )
            reject_writer = csv.DictWriter(
                reject_handle,
                fieldnames=("source_row", "errors") + FIELDS,
                extrasaction="ignore",
            )
            clean_writer.writeheader()
            reject_writer.writeheader()

            report = {
                "input_file": str(input_path),
                "output_file": str(output_path),
                "reject_file": str(reject_path),
                "report_file": str(report_path),
                "input_rows": 0,
                "accepted_rows": 0,
                "rejected_rows": 0,
                "blank_rows": 0,
                "duplicate_ids": 0,
                "error_counts": Counter(),
                "category_counts": {
                    field: Counter() for field in CATEGORY_VALUES
                },
                "numeric_summary": {
                    field: {"count": 0, "min": None, "max": None, "sum": 0.0}
                    for field in tuple(INTEGER_RANGES) + tuple(DECIMAL_RANGES)
                },
            }
            seen_ids = set()
            accepted_revenue_values = []

            for record in reader:
                report["input_rows"] += 1
                source_row = reader.line_num
                if record.get(None):
                    errors = ["row: contains more cells than the header"]
                    cleaned = {}
                    numeric_values = {}
                else:
                    normalized_record = {}
                    for raw_key, value in record.items():
                        if raw_key is not None:
                            normalized_record[_normalize_header(raw_key)] = value
                    if all(
                        not _normalize_text(normalized_record.get(field))
                        for field in FIELDS
                    ):
                        report["blank_rows"] += 1
                        continue

                    cleaned, errors, numeric_values = _normalize_record(
                        normalized_record
                    )
                    identifier = cleaned.get("disruption_id")
                    if identifier and not errors:
                        if identifier in seen_ids:
                            errors.append(
                                "disruption_id: duplicate identifier {}".format(
                                    identifier
                                )
                            )
                            report["duplicate_ids"] += 1
                        else:
                            seen_ids.add(identifier)

                if errors:
                    report["rejected_rows"] += 1
                    for error in errors:
                        report["error_counts"][error.split(":", 1)[0]] += 1
                    reject_writer.writerow({
                        "source_row": source_row,
                        "errors": " | ".join(errors),
                        **{
                            field: _normalize_text(
                                record.get(
                                    next(
                                        (
                                            key for key in record
                                            if _normalize_header(key) == field
                                        ),
                                        "",
                                    )
                                )
                            )
                            for field in FIELDS
                        },
                    })
                    continue

                clean_writer.writerow(cleaned)
                report["accepted_rows"] += 1
                accepted_revenue_values.append(
                    numeric_values["revenue_loss_usd"]
                )
                for field in CATEGORY_VALUES:
                    report["category_counts"][field][cleaned[field]] += 1
                for field, number in numeric_values.items():
                    summary = report["numeric_summary"][field]
                    summary["count"] += 1
                    summary["sum"] += number
                    summary["min"] = (
                        number if summary["min"] is None
                        else min(summary["min"], number)
                    )
                    summary["max"] = (
                        number if summary["max"] is None
                        else max(summary["max"], number)
                    )

            accepted_revenue_values.sort()
            first_quartile = _quantile(accepted_revenue_values, 0.25)
            third_quartile = _quantile(accepted_revenue_values, 0.75)
            if accepted_revenue_values:
                interquartile_range = third_quartile - first_quartile
                outlier_lower_bound = first_quartile - 1.5 * interquartile_range
                outlier_upper_bound = third_quartile + 1.5 * interquartile_range
            else:
                outlier_lower_bound = None
                outlier_upper_bound = None

            outlier_count = 0
            old_clean_path = temporary_paths[0]
            clean_handle.close()
            derived_handle = _temporary_file(output_path)
            handles.append(derived_handle)
            derived_writer = csv.DictWriter(
                derived_handle,
                fieldnames=FIELDS + DERIVED_FIELDS,
                extrasaction="ignore",
            )
            derived_writer.writeheader()
            with old_clean_path.open(
                "r", encoding="utf-8", newline=""
            ) as clean_source:
                for cleaned in csv.DictReader(clean_source):
                    revenue = float(cleaned["revenue_loss_usd"])
                    derived = _derive_features(
                        cleaned,
                        outlier_lower_bound,
                        outlier_upper_bound,
                    )
                    outlier_count += int(derived["revenue_loss_outlier"] == "True")
                    derived_writer.writerow(derived)
            derived_handle.close()
            temporary_paths[0] = Path(derived_handle.name)
            try:
                old_clean_path.unlink()
            except FileNotFoundError:
                pass

            for field, summary in report["numeric_summary"].items():
                if summary["count"]:
                    summary["mean"] = summary["sum"] / summary["count"]
                else:
                    summary["mean"] = None
                del summary["sum"]
            report["derived_features"] = {
                "revenue_loss_outlier": {
                    "count": outlier_count,
                    "percentage": (
                        outlier_count / report["accepted_rows"] * 100.0
                        if report["accepted_rows"]
                        else 0.0
                    ),
                    "lower_bound": outlier_lower_bound,
                    "upper_bound": outlier_upper_bound,
                },
                "feature_columns": list(DERIVED_FIELDS),
                "feature_column_count": len(DERIVED_FIELDS),
            }
            report["error_counts"] = dict(sorted(report["error_counts"].items()))
            report["category_counts"] = {
                field: dict(sorted(counts.items()))
                for field, counts in report["category_counts"].items()
            }
            json.dump(report, report_handle, indent=2, ensure_ascii=False)
            report_handle.write("\n")

        for handle in handles:
            handle.close()
        handles.clear()
        for temporary, destination in zip(
            temporary_paths, (output_path, reject_path, report_path)
        ):
            os.replace(str(temporary), str(destination))
        temporary_paths.clear()
        return report
    except (OSError, csv.Error, UnicodeError, ValueError):
        for handle in handles:
            if not handle.closed:
                handle.close()
        for temporary in temporary_paths:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate, normalize, and split an AtmoGraph disruption CSV."
    )
    parser.add_argument(
        "--input",
        default="datasets/raw/supply_chain_disruption_recovery.csv",
        help="Source CSV path",
    )
    parser.add_argument(
        "--output",
        default="datasets/processed/supply_chain_disruption_recovery_clean.csv",
        help="Cleaned CSV path",
    )
    parser.add_argument("--rejects", help="Invalid-row CSV path")
    parser.add_argument("--report", help="Quality-report JSON path")
    args = parser.parse_args(argv)
    report = preprocess_csv(args.input, args.output, args.rejects, args.report)
    print(
        "Preprocessing complete: {accepted_rows} accepted, "
        "{rejected_rows} rejected, {blank_rows} blank.".format(**report)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
