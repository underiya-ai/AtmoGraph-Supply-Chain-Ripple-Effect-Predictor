# Graph Network Development (AtmoGraph)

This folder holds the supply chain graph module. Author: Kishore (branch kishore).

## What is real and what is synthetic
- The network structure (nodes and connections) is SYNTHETIC. The disruption dataset has no supplier, factory or warehouse names and no links between them, so the team agreed to build the network by script.
- The disruption values (severity, recovery days and so on) are REAL. They come from the team's cleaned dataset.
- The ripple and the recovery over time are simple rule-based estimates, not a trained model.

## Files: building the data
- build_network.py: creates network_data/nodes.csv and edges.csv (150 nodes). One supplier per industry, region and tier, plus factories, warehouses and retailers. Links run inside one industry: tier 4 -> 3 -> 2 -> 1 -> factory -> warehouse -> retailer. A fixed random seed makes the result repeatable.
- build_supplier_attributes.py: maps each disruption record to a supplier node (industry, region, tier) and creates supplier_attributes.csv and disruption_mapping.csv.
- validate_mapping.py: checks the mapping and saves network_data/mapping_report.txt.
- check_dataset.py: checks whether another dataset file works with these scripts.

## Files: using the graph
- graph_loader.py: load_graph() builds one NetworkX directed graph. validate_graph() lists problems.
- ripple_simulation.py: simulate_ripple() gives each downstream node an impact score and a HIGH, MEDIUM or LOW level.
- ripple_timeline.py: how the ripple fades over 0, 30, 60 and 90 days, using the supplier's real average recovery time.
- risk_state.py: update_node_risk() sets a node's risk state (for the NLP part), apply_ripple() copies a simulation onto the nodes.
- critical_nodes.py: ranks the nodes whose failure matters most.
- ripple_api.py: ripple_for_api(node_id, severity, day), the function a backend can call. It checks inputs and gives clear errors.

## Files: showing and sharing results
- visualize_ripple.py: SVG picture of one industry in output/.
- make_day_picture.py: the same picture for day 0, 30, 60 or 90.
- make_interactive_view.py: an interactive web page with a day slider and a Play button.
- export_json.py: output/ripple_<node>.json and output/network.json for the backend.
- export_ml_features.py: network_data/ml_node_features.csv and ml_edges.csv for the machine learning model.

## Tests (42, run each file with python)
test_graph_module.py, test_risk_and_critical.py, test_ripple_timeline.py, test_ripple_api.py

## How to run (from the AtmoGraph folder, in this order)
    python graph_dev\build_network.py
    python graph_dev\build_supplier_attributes.py
    python graph_dev\validate_mapping.py
    python graph_dev\graph_loader.py
    python graph_dev\ripple_timeline.py
    python graph_dev\make_interactive_view.py

## Use in other code
    from ripple_api import ripple_for_api
    result = ripple_for_api("SUP-I1-R1-T2", severity=50, day=30)

## The ripple rule
A disrupted supplier starts with its real average production impact (%) from the dataset. Each downstream node is hurt in proportion to how many of its suppliers are hit, and the effect weakens by 10% at each step. HIGH is 25 or more, MEDIUM is 10 or more, otherwise LOW. For the timeline, the supplier recovers in a straight line over its real average recovery time.

## Dataset
The cleaned file AtmoGraph_DataPreprocessing/data/processed/supply_chain_cleaned.csv from Sri Varshini's pipeline (branch dev_s), checked with check_dataset.py (100,000 rows, same columns and values our scripts need).

## Status
- Done and tested: network, real attributes, ripple, timeline, risk state, critical nodes, pictures, interactive page, JSON, ML feature export, API-ready function.
- Waiting: testing ripple_for_api through the backend endpoint, and the columns the ML model needs.

## Assumptions (to be confirmed by the team lead)
- A higher tier number is further upstream (tier 4 supplies tier 3, and so on).
- Severity (1 to 100) is used as the starting impact.
- The JSON format in export_json.py and ripple_api.py is a proposal for the API.

## Notes
- The dataset files are not stored in this folder.
- Scripts use Python's csv module instead of pandas, because Windows Application Control blocked pandas on the author's laptop.
