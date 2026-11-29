import json
import sys
from pathlib import Path

from graph_loader import load_graph
from ripple_simulation import pick_default_source, risk_level, simulate_ripple, start_impact_for

OUT_DIR = Path(__file__).parent / "output"

DAYS = (0, 30, 60, 90)       # the same steps as the 30/60/90 day slider in the project plan
DEFAULT_RECOVERY_DAYS = 60.0  # used when the disrupted node has no dataset average


def recovery_factor(day, recovery_days):
    """1.0 on day 0, falling in a straight line to 0.0 when the disruption is fully recovered."""
    if recovery_days <= 0:
        return 0.0
    return max(0.0, 1 - day / recovery_days)


def ripple_timeline(G, source, start_impact=None, days=DAYS):
    """Impact of a disruption on each downstream node, day by day.

    Rule: the day-0 impact comes from simulate_ripple(). The disrupted supplier recovers in
    a straight line over its real average full recovery time (from the dataset), and every
    downstream impact shrinks by the same factor. This is a simple heuristic.
    """
    if start_impact is None:
        start_impact = start_impact_for(G, source)
    recovery_days = G.nodes[source].get("avg_full_recovery_days", DEFAULT_RECOVERY_DAYS)
    base = simulate_ripple(G, source, start_impact)

    timeline = []
    for day in days:
        factor = recovery_factor(day, recovery_days)
        levels = {"HIGH": 0, "MEDIUM": 0, "LOW": 0, "RECOVERED": 0}
        affected = []
        for r in base:
            impact = round(r["impact"] * factor, 2)
            level = "RECOVERED" if impact <= 0 else risk_level(impact)
            levels[level] += 1
            affected.append(
                {
                    "node_id": r["node_id"],
                    "name": r["name"],
                    "node_type": r["node_type"],
                    "distance": r["distance"],
                    "impact": impact,
                    "risk_level": level,
                }
            )
        timeline.append(
            {
                "day": day,
                "recovery_factor": round(factor, 2),
                "by_risk_level": levels,
                "affected": affected,
            }
        )

    return {
        "disrupted_node": source,
        "disrupted_name": G.nodes[source]["name"],
        "start_impact": round(float(start_impact), 2),
        "recovery_days": round(float(recovery_days), 1),
        "timeline": timeline,
    }


def main():
    G = load_graph()
    source = sys.argv[1] if len(sys.argv) > 1 else pick_default_source(G)
    if source not in G:
        print(f"Unknown node: {source}")
        return
    start = float(sys.argv[2]) if len(sys.argv) > 2 else None

    result = ripple_timeline(G, source, start)
    print("Disrupted node:", source, "-", result["disrupted_name"])
    print("Starting impact:", result["start_impact"])
    print("Full recovery after about", result["recovery_days"], "days")
    print("\nDay  Factor  HIGH  MEDIUM  LOW  RECOVERED")
    for step in result["timeline"]:
        c = step["by_risk_level"]
        print(f"{step['day']:3}  {step['recovery_factor']:6.2f}  {c['HIGH']:4}  {c['MEDIUM']:6}  {c['LOW']:3}  {c['RECOVERED']:9}")

    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / f"timeline_{source}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    json.loads(path.read_text(encoding="utf-8"))  # proves the file is valid JSON
    print("\nSaved:", path)


if __name__ == "__main__":
    main()
