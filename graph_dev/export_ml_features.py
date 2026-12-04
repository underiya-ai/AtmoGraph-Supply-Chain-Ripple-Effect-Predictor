import csv
from pathlib import Path

import networkx as nx

from graph_loader import load_graph

OUT_DIR = Path(__file__).parent / "network_data"


def node_features(G):
    """One row per node: simple numbers that describe its place in the network."""
    betweenness = nx.betweenness_centrality(G)
    rows = []
    for node, data in G.nodes(data=True):
        rows.append(
            {
                "node_id": node,
                "node_type": data["node_type"],
                "industry": data["industry"],
                "region": data["region"],
                "tier": data["tier"] if data["tier"] is not None else "",
                "in_degree": G.in_degree(node),
                "out_degree": G.out_degree(node),
                "downstream_count": len(nx.descendants(G, node)),
                "upstream_count": len(nx.ancestors(G, node)),
                "betweenness": round(betweenness[node], 4),
                "avg_full_recovery_days": data.get("avg_full_recovery_days", ""),
                "avg_production_impact_pct": data.get("avg_production_impact_pct", ""),
                "avg_disruption_severity": data.get("avg_disruption_severity", ""),
            }
        )
    return rows


def edge_list(G):
    """Connections as pairs of node ids, for a graph model."""
    return [{"source": u, "target": v} for u, v in G.edges()]


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main():
    G = load_graph()
    features = node_features(G)
    edges = edge_list(G)
    OUT_DIR.mkdir(exist_ok=True)
    write_csv(OUT_DIR / "ml_node_features.csv", features)
    write_csv(OUT_DIR / "ml_edges.csv", edges)
    print("Nodes exported:", len(features))
    print("Edges exported:", len(edges))
    print("Saved to:", OUT_DIR)


if __name__ == "__main__":
    main()
