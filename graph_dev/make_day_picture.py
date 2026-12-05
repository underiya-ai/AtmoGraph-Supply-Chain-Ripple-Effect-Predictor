import sys
import webbrowser
from pathlib import Path

from graph_loader import load_graph
from ripple_simulation import pick_default_source
from ripple_timeline import DAYS, ripple_timeline
from visualize_ripple import draw_svg

OUT_DIR = Path(__file__).parent / "output"


def picture_for_day(G, source, day, start_impact=None):
    """Returns the SVG for one day of the timeline. Recovered nodes are shown grey."""
    timeline = ripple_timeline(G, source, start_impact)
    step = next(s for s in timeline["timeline"] if s["day"] == day)
    # Only nodes still affected are drawn in colour; recovered ones stay grey
    still_hit = [r for r in step["affected"] if r["risk_level"] != "RECOVERED"]
    svg = draw_svg(G, source, still_hit, timeline["start_impact"])
    return svg.replace(
        "ripple effect from", f"day {day} of recovery: ripple from", 1
    ), len(still_hit)


def main():
    if len(sys.argv) < 2 or int(sys.argv[1]) not in DAYS:
        print("Usage: python make_day_picture.py <day> [node_id] [start_impact]")
        print("Day must be one of:", list(DAYS))
        return
    day = int(sys.argv[1])
    G = load_graph()
    source = sys.argv[2] if len(sys.argv) > 2 else pick_default_source(G)
    if source not in G:
        print(f"Unknown node: {source}")
        return
    start = float(sys.argv[3]) if len(sys.argv) > 3 else None

    svg, still = picture_for_day(G, source, day, start)
    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / f"ripple_day{day}_{source}.svg"
    path.write_text(svg, encoding="utf-8")
    print("Saved picture:", path)
    print("Nodes still affected on day", day, ":", still)
    webbrowser.open(path.as_uri())


if __name__ == "__main__":
    main()
