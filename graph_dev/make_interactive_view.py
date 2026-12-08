import json
import sys
import webbrowser
from pathlib import Path

from graph_loader import load_graph
from ripple_simulation import pick_default_source
from ripple_timeline import ripple_timeline

OUT_DIR = Path(__file__).parent / "output"


def layer_of(data, top_tier):
    """Column number: tier 4 -> 0, tier 3 -> 1, ..., then factory, warehouse, retailer."""
    if data["node_type"] == "supplier":
        return top_tier - data["tier"]
    return {"factory": top_tier, "warehouse": top_tier + 1, "retailer": top_tier + 2}[
        data["node_type"]
    ]


def short_label(node_id):
    """SUP-I1-R2-T3 -> R2-T3, FAC-I1-2 -> FAC-2"""
    parts = node_id.split("-")
    return "-".join(parts[2:]) if parts[0] == "SUP" else f"{parts[0]}-{parts[2]}"


def build_view_data(G, source, start_impact=None):
    """Everything the web page needs, in one dictionary (nodes, edges, every day)."""
    result = ripple_timeline(G, source, start_impact)
    industry = G.nodes[source]["industry"]
    top_tier = max(d["tier"] for _, d in G.nodes(data=True) if d["tier"] is not None)

    ids = sorted(n for n, d in G.nodes(data=True) if d["industry"] == industry)
    id_set = set(ids)
    nodes = []
    for n in ids:
        d = G.nodes[n]
        nodes.append(
            {
                "id": n,
                "name": d["name"],
                "type": d["node_type"],
                "region": d["region"],
                "col": layer_of(d, top_tier),
                "label": short_label(n),
            }
        )
    edges = [[u, v] for u, v in G.edges() if u in id_set and v in id_set]

    days = []
    for step in result["timeline"]:
        state = {}
        for a in step["affected"]:
            state[a["node_id"]] = {
                "level": a["risk_level"],
                "impact": a["impact"],
                "distance": a["distance"],
            }
        days.append(
            {
                "day": step["day"],
                "factor": step["recovery_factor"],
                "counts": step["by_risk_level"],
                "state": state,
            }
        )

    return {
        "title": f"{industry}: ripple from {result['disrupted_name']}",
        "source": source,
        "start_impact": result["start_impact"],
        "recovery_days": result["recovery_days"],
        "column_titles": [f"Tier {top_tier - i}" for i in range(top_tier)]
        + ["Factory", "Warehouse", "Retailer"],
        "nodes": nodes,
        "edges": edges,
        "days": days,
    }


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AtmoGraph ripple viewer</title>
<style>
  body { font-family: Arial, sans-serif; margin: 20px; color: #212529; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  #info { color: #495057; font-size: 14px; margin-bottom: 10px; }
  #bar { display: flex; align-items: center; gap: 12px; margin: 10px 0; }
  #day { width: 320px; }
  button { padding: 6px 14px; cursor: pointer; }
  .legend span { display: inline-block; margin-right: 14px; font-size: 13px; }
  .dot { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 4px;
         vertical-align: middle; border: 1px solid #495057; }
  svg { border: 1px solid #dee2e6; background: white; max-width: 100%; }
  #tip { position: fixed; background: #212529; color: white; padding: 8px 10px; border-radius: 4px;
         font-size: 12px; pointer-events: none; display: none; max-width: 300px; }
  #note { color: #868e96; font-size: 12px; margin-top: 8px; }
</style>
</head>
<body>
<h1 id="title"></h1>
<div id="info"></div>
<div id="bar">
  <label for="day">Day:</label>
  <input id="day" type="range" min="0" max="3" step="1" value="0">
  <b id="dayLabel"></b>
  <button id="play">Play</button>
</div>
<div class="legend">
  <span><i class="dot" style="background:#c0392b"></i>Disrupted</span>
  <span><i class="dot" style="background:#e8590c"></i>HIGH</span>
  <span><i class="dot" style="background:#f59f00"></i>MEDIUM</span>
  <span><i class="dot" style="background:#ffe066"></i>LOW</span>
  <span><i class="dot" style="background:#b2f2bb"></i>Recovered</span>
  <span><i class="dot" style="background:#ced4da"></i>Not affected</span>
</div>
<svg id="chart"></svg>
<div id="tip"></div>
<div id="note">Synthetic network; disruption values come from the real dataset. The ripple and recovery are rule-based estimates, not a trained model.</div>

<script>
const DATA = __DATA__;

const COLORS = { source: "#c0392b", HIGH: "#e8590c", MEDIUM: "#f59f00", LOW: "#ffe066",
                 RECOVERED: "#b2f2bb", none: "#ced4da" };
const COL_GAP = 130, ROW_GAP = 70, LEFT = 80, TOP = 110, R = 22;
const NS = "http://www.w3.org/2000/svg";
const svg = document.getElementById("chart");
const tip = document.getElementById("tip");
const slider = document.getElementById("day");

function mk(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  (parent || svg).appendChild(e);
  return e;
}

// Position of every node: one column per layer, rows centred
const cols = {};
DATA.nodes.forEach(n => { (cols[n.col] = cols[n.col] || []).push(n); });
const maxRows = Math.max.apply(null, Object.values(cols).map(c => c.length));
const pos = {};
Object.keys(cols).forEach(c => {
  const list = cols[c];
  const offset = (maxRows - list.length) / 2 * ROW_GAP;
  list.forEach((n, i) => { pos[n.id] = { x: LEFT + Number(c) * COL_GAP, y: TOP + offset + i * ROW_GAP }; });
});
const nCols = DATA.column_titles.length;
const W = LEFT * 2 + (nCols - 1) * COL_GAP;
const H = TOP + (maxRows - 1) * ROW_GAP + 60;
svg.setAttribute("viewBox", "0 0 " + W + " " + H);
svg.setAttribute("width", W);
svg.setAttribute("height", H);

function stateOf(day, id) {
  if (id === DATA.source) return { level: day.factor > 0 ? "source" : "RECOVERED" };
  return day.state[id] || null;
}

function tooltipText(n, s) {
  let text = "<b>" + n.name + "</b><br>" + n.id + "<br>" + n.type + " | " + n.region + "<br>";
  if (!s) return text + "Not affected";
  if (s.level === "source") return text + "DISRUPTED";
  if (s.level === "RECOVERED" && s.impact === undefined) return text + "Recovered";
  return text + s.level + (s.impact !== undefined ? " | impact " + s.impact + " | " + s.distance + " step(s) away" : "");
}

function draw(i) {
  const day = DATA.days[i];
  while (svg.firstChild) svg.removeChild(svg.firstChild);

  const defs = mk("defs", {});
  [["arrow", "#868e96"], ["arrowhot", "#c0392b"]].forEach(([id, color]) => {
    const m = mk("marker", { id: id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" }, defs);
    mk("path", { d: "M0,0 L10,5 L0,10 z", fill: color }, m);
  });

  DATA.column_titles.forEach((title, c) => {
    const t = mk("text", { x: LEFT + c * COL_GAP, y: TOP - 50, "text-anchor": "middle", "font-size": 13, fill: "#495057" });
    t.textContent = title;
  });

  DATA.edges.forEach(([u, v]) => {
    const su = stateOf(day, u), sv = stateOf(day, v);
    const hot = su && sv && su.level !== "RECOVERED" && sv.level !== "RECOVERED";
    const a = pos[u], b = pos[v];
    mk("line", { x1: a.x + R, y1: a.y, x2: b.x - R - 3, y2: b.y,
                 stroke: hot ? "#c0392b" : "#adb5bd", "stroke-width": hot ? 2.5 : 1,
                 "marker-end": "url(#" + (hot ? "arrowhot" : "arrow") + ")" });
  });

  DATA.nodes.forEach(n => {
    const s = stateOf(day, n.id);
    const level = s ? s.level : "none";
    const p = pos[n.id];
    const g = mk("g", {});
    g.addEventListener("mousemove", e => {
      tip.style.display = "block";
      tip.style.left = (e.clientX + 12) + "px";
      tip.style.top = (e.clientY + 12) + "px";
      tip.innerHTML = tooltipText(n, s);
    });
    g.addEventListener("mouseleave", () => { tip.style.display = "none"; });
    mk("circle", { cx: p.x, cy: p.y, r: R, fill: COLORS[level], stroke: "#495057" }, g);
    const t = mk("text", { x: p.x, y: p.y + 4, "text-anchor": "middle", "font-size": 11,
                           fill: level === "source" ? "white" : "#212529" }, g);
    t.textContent = n.label;
  });

  const c = day.counts;
  document.getElementById("dayLabel").textContent = "Day " + day.day;
  document.getElementById("info").textContent =
    "Starting impact " + DATA.start_impact + " | full recovery after about " + DATA.recovery_days +
    " days | recovery factor " + day.factor + " | HIGH " + c.HIGH + ", MEDIUM " + c.MEDIUM +
    ", LOW " + c.LOW + ", recovered " + c.RECOVERED;
}

document.getElementById("title").textContent = DATA.title;
slider.max = DATA.days.length - 1;
slider.addEventListener("input", () => draw(Number(slider.value)));

let timer = null;
document.getElementById("play").addEventListener("click", () => {
  if (timer) { clearInterval(timer); timer = null; return; }
  slider.value = 0; draw(0);
  timer = setInterval(() => {
    if (Number(slider.value) >= DATA.days.length - 1) { clearInterval(timer); timer = null; return; }
    slider.value = Number(slider.value) + 1;
    draw(Number(slider.value));
  }, 1200);
});

draw(0);
</script>
</body>
</html>
"""


def main():
    G = load_graph()
    source = sys.argv[1] if len(sys.argv) > 1 else pick_default_source(G)
    if source not in G:
        print(f"Unknown node: {source}")
        return
    start = float(sys.argv[2]) if len(sys.argv) > 2 else None

    data = build_view_data(G, source, start)
    page = PAGE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))

    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / f"interactive_{source}.html"
    path.write_text(page, encoding="utf-8")
    print("Saved page:", path)
    print("Nodes drawn:", len(data["nodes"]), "| edges:", len(data["edges"]))
    webbrowser.open(path.as_uri())


if __name__ == "__main__":
    main()
