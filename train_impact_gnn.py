"""Train and export a small graph convolution model for supply-chain impact."""

import argparse
import csv
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


ROOT = Path(__file__).resolve().parent
DEFAULT_NODES = (
    ROOT / "AtmoGraph_DataPreprocessing" / "data" / "graph" / "supply_chain_nodes.csv"
)
DEFAULT_EDGES = (
    ROOT / "AtmoGraph_DataPreprocessing" / "data" / "graph" / "supply_chain_edges.csv"
)
DEFAULT_EVENTS = (
    ROOT / "AtmoGraph_DataPreprocessing" / "data" / "processed" / "AtmoGraph_final_dataset.csv"
)
DEFAULT_OUTPUT = ROOT / "gnn_impact_model.js"
SEED = 23


class GraphConvolution(nn.Module):
    def __init__(self, input_size, output_size):
        super().__init__()
        self.self_transform = nn.Linear(input_size, output_size)
        self.neighbor_transform = nn.Linear(input_size, output_size, bias=False)

    def forward(self, features, adjacency):
        neighbors = torch.matmul(adjacency, features)
        return F.relu(
            self.self_transform(features) + self.neighbor_transform(neighbors)
        )


class ImpactGNN(nn.Module):
    def __init__(self, input_size):
        super().__init__()
        self.layer1 = GraphConvolution(input_size, 32)
        self.layer2 = GraphConvolution(32, 16)
        self.output = nn.Linear(16, 1)

    def forward(self, features, adjacency):
        hidden = self.layer1(features, adjacency)
        hidden = self.layer2(hidden, adjacency)
        return torch.sigmoid(self.output(hidden).squeeze(-1))


def _read_csv(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def load_training_data(nodes_path, edges_path, events_path):
    nodes = _read_csv(nodes_path)
    edges = _read_csv(edges_path)
    events = _read_csv(events_path)
    if not nodes or not edges or not events:
        raise ValueError("The node, edge, and linked disruption CSVs must not be empty.")

    node_ids = [row["node_id"] for row in nodes]
    if len(set(node_ids)) != len(node_ids):
        raise ValueError("The graph node file contains duplicate node IDs.")
    node_index = {node_id: index for index, node_id in enumerate(node_ids)}
    for edge in edges:
        if (
            edge["source_node_id"] not in node_index
            or edge["target_node_id"] not in node_index
        ):
            raise ValueError("Every graph edge must reference known source and target nodes.")

    event_types = sorted({row["disruption_type"] for row in events})
    event_type_index = {value: index for index, value in enumerate(event_types)}
    source_indices = []
    event_features = []
    targets = []
    source_counts = Counter()
    for row in events:
        source_id = row["impacted_node_id"]
        if source_id not in node_index:
            raise ValueError("A linked disruption references an unknown impacted node.")
        severity = float(row["disruption_severity"])
        target = float(row["production_impact_pct"])
        if not (1 <= severity <= 5 and 0 <= target <= 100):
            raise ValueError("Disruption severity or production impact is outside its valid range.")
        encoded_type = [0.0] * len(event_types)
        encoded_type[event_type_index[row["disruption_type"]]] = 1.0
        event_features.append(encoded_type + [severity / 5.0, 1.0])
        source_indices.append(node_index[source_id])
        targets.append(target / 100.0)
        source_counts[source_id] += 1

    return (
        nodes,
        edges,
        event_types,
        node_index,
        np.asarray(event_features, dtype=np.float32),
        np.asarray(source_indices, dtype=np.int64),
        np.asarray(targets, dtype=np.float32),
        source_counts,
    )


def build_graph_features(nodes, edges):
    node_types = sorted({node["node_type"] for node in nodes})
    industries = sorted({node["industry"] for node in nodes})
    type_index = {value: index for index, value in enumerate(node_types)}
    industry_index = {value: index for index, value in enumerate(industries)}
    node_index = {node["node_id"]: index for index, node in enumerate(nodes)}
    max_capacity = max(float(node["capacity_units"]) for node in nodes) or 1.0
    max_inventory = max(float(node["inventory_units"]) for node in nodes) or 1.0
    degrees = [0] * len(nodes)
    adjacency = np.eye(len(nodes), dtype=np.float32)
    for edge in edges:
        source = node_index[edge["source_node_id"]]
        target = node_index[edge["target_node_id"]]
        adjacency[source, target] = 1.0
        adjacency[target, source] = 1.0
        degrees[source] += 1
        degrees[target] += 1

    adjacency /= adjacency.sum(axis=1, keepdims=True)
    feature_names = (
        ["node_type_" + value.casefold() for value in node_types]
        + ["industry_" + value.casefold() for value in industries]
        + [
            "capacity_normalized",
            "inventory_normalized",
            "risk_level_normalized",
            "degree_normalized",
        ]
    )
    features = []
    for index, node in enumerate(nodes):
        row = [0.0] * len(node_types)
        row[type_index[node["node_type"]]] = 1.0
        row.extend([0.0] * len(industries))
        row[len(node_types) + industry_index[node["industry"]]] = 1.0
        row.extend([
            float(node["capacity_units"]) / max_capacity,
            float(node["inventory_units"]) / max_inventory,
            float(node["risk_level"]) / 5.0,
            degrees[index] / max(1, len(nodes) - 1),
        ])
        features.append(row)
    return np.asarray(features, dtype=np.float32), adjacency, feature_names


def _make_batch(indices, static_features, event_features, source_indices):
    batch_size = len(indices)
    source_batch = source_indices[indices]
    features = static_features.unsqueeze(0).expand(
        batch_size, -1, -1
    ).clone()
    dynamic = torch.zeros(
        batch_size,
        static_features.shape[0],
        event_features.shape[1],
        dtype=static_features.dtype,
    )
    rows = torch.arange(batch_size)
    dynamic[rows, source_batch] = event_features[indices]
    return torch.cat((features, dynamic), dim=2), source_batch


def _measure(
    model,
    adjacency,
    indices,
    static_features,
    event_features,
    source_indices,
    targets,
    batch_size,
):
    model.eval()
    total_error = 0.0
    total_count = 0
    with torch.no_grad():
        for start in range(0, len(indices), batch_size):
            batch_indices = indices[start:start + batch_size]
            features, sources = _make_batch(
                batch_indices, static_features, event_features, source_indices
            )
            predictions = model(features, adjacency)[torch.arange(len(batch_indices)), sources]
            expected = targets[batch_indices]
            total_error += torch.abs(predictions - expected).sum().item()
            total_count += len(batch_indices)
    return total_error / max(total_count, 1) * 100.0


def _linear_data(layer):
    return {
        "weight": layer.weight.detach().cpu().tolist(),
        "bias": (
            layer.bias.detach().cpu().tolist()
            if layer.bias is not None
            else [0.0] * layer.weight.shape[0]
        ),
    }


def _graph_layer_data(layer):
    return {
        "self": _linear_data(layer.self_transform),
        "neighbor": _linear_data(layer.neighbor_transform),
    }


def train_model(
    nodes_path,
    edges_path,
    events_path,
    output_path,
    epochs=30,
    batch_size=2048,
):
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    torch.set_num_threads(min(4, torch.get_num_threads()))

    (
        nodes,
        edges,
        event_types,
        _node_index,
        event_rows,
        source_rows,
        target_rows,
        source_counts,
    ) = load_training_data(nodes_path, edges_path, events_path)
    node_features, adjacency, node_feature_names = build_graph_features(nodes, edges)
    event_feature_names = (
        ["disruption_type_" + value.casefold().replace(" ", "_") for value in event_types]
        + ["severity_normalized", "is_disruption_source"]
    )

    event_features = torch.from_numpy(event_rows)
    source_indices = torch.from_numpy(source_rows)
    targets = torch.from_numpy(target_rows)
    static_features = torch.from_numpy(node_features)
    adjacency_tensor = torch.from_numpy(adjacency)

    permutation = np.random.default_rng(SEED).permutation(len(target_rows))
    split = max(1, int(len(permutation) * 0.8))
    training_indices = permutation[:split]
    validation_indices = permutation[split:]
    if not len(validation_indices):
        raise ValueError("At least two linked disruptions are required for a train/test split.")

    model = ImpactGNN(static_features.shape[1] + event_features.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.0001)
    best_mae = float("inf")
    best_state = None
    stale_epochs = 0

    for epoch in range(1, epochs + 1):
        model.train()
        shuffled = np.random.default_rng(SEED + epoch).permutation(training_indices)
        for start in range(0, len(shuffled), batch_size):
            batch_indices = shuffled[start:start + batch_size]
            features, sources = _make_batch(
                batch_indices, static_features, event_features, source_indices
            )
            expected = targets[batch_indices]
            predictions = model(features, adjacency_tensor)[
                torch.arange(len(batch_indices)), sources
            ]
            loss = F.mse_loss(predictions, expected)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

        validation_mae = _measure(
            model,
            adjacency_tensor,
            validation_indices,
            static_features,
            event_features,
            source_indices,
            targets,
            batch_size,
        )
        if validation_mae < best_mae - 0.0001:
            best_mae = validation_mae
            best_state = {
                name: value.detach().clone()
                for name, value in model.state_dict().items()
            }
            stale_epochs = 0
        else:
            stale_epochs += 1
        if stale_epochs >= 8:
            break
        if epoch % 5 == 0:
            print(
                "Epoch {}/{} · validation MAE {:.3f}%".format(
                    epoch, epochs, validation_mae
                ),
                flush=True,
            )

    model.load_state_dict(best_state)
    test_mae = _measure(
        model,
        adjacency_tensor,
        validation_indices,
        static_features,
        event_features,
        source_indices,
        targets,
        batch_size,
    )
    training_mean = float(targets[training_indices].mean().item() * 100.0)
    baseline_mae = float(
        np.abs(target_rows[validation_indices] * 100.0 - training_mean).mean()
    )
    model_data = {
        "version": 1,
        "model_type": "two_layer_graph_convolution_regressor",
        "target": "production_impact_pct",
        "training_records": int(len(training_indices)),
        "test_records": int(len(validation_indices)),
        "linked_source_nodes": {
            source_id: int(source_counts[source_id])
            for source_id in sorted(source_counts)
        },
        "test_mae_pct": round(test_mae, 4),
        "baseline_test_mae_pct": round(baseline_mae, 4),
        "mean_impact_pct": round(float(target_rows.mean() * 100.0), 4),
        "nodes": [
            {
                "id": node["node_id"],
                "name": node["node_name"],
                "type": node["node_type"],
                "industry": node["industry"],
                "country": node["country"],
                "city": node["city"],
                "risk_level": int(node["risk_level"]),
                "capacity_units": int(node["capacity_units"]),
                "inventory_units": int(node["inventory_units"]),
                "features": node_features[index].tolist(),
            }
            for index, node in enumerate(nodes)
        ],
        "edges": [
            {
                "source": edge["source_node_id"],
                "target": edge["target_node_id"],
                "relationship": edge["relationship_type"],
                "quantity_per_day": int(edge["quantity_per_day"]),
                "lead_time_days": int(edge["lead_time_days"]),
                "transport_mode": edge["transport_mode"],
            }
            for edge in edges
        ],
        "node_feature_names": node_feature_names,
        "event_types": event_types,
        "event_feature_names": event_feature_names,
        "adjacency": adjacency.tolist(),
        "layer1": _graph_layer_data(model.layer1),
        "layer2": _graph_layer_data(model.layer2),
        "output": _linear_data(model.output),
    }
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=str(output_path.parent), delete=False
    )
    temporary_path = Path(handle.name)
    try:
        with handle:
            handle.write(
                "// Generated by train_impact_gnn.py. Re-run the trainer to refresh.\n"
            )
            handle.write("window.ATMO_GNN_MODEL = ")
            json.dump(model_data, handle, separators=(",", ":"), ensure_ascii=True)
            handle.write(";\n")
        os.replace(str(temporary_path), str(output_path))
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return {
        "output_path": str(output_path.resolve()),
        "training_records": model_data["training_records"],
        "test_records": model_data["test_records"],
        "test_mae_pct": model_data["test_mae_pct"],
        "baseline_test_mae_pct": model_data["baseline_test_mae_pct"],
        "epochs": epoch,
        "source_nodes": len(source_counts),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Train a graph convolution regressor on linked disruption records."
    )
    parser.add_argument("--nodes", default=str(DEFAULT_NODES))
    parser.add_argument("--edges", default=str(DEFAULT_EDGES))
    parser.add_argument("--events", default=str(DEFAULT_EVENTS))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=2048)
    args = parser.parse_args(argv)
    result = train_model(
        args.nodes,
        args.edges,
        args.events,
        args.output,
        args.epochs,
        args.batch_size,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
