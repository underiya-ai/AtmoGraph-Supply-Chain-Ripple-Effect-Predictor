# AtmoGraph: Supply Chain Ripple Effect Predictor

## Project Overview
AtmoGraph is a project designed to predict and analyze the ripple effects of disruptions in supply chain networks using graph-based analysis and predictive modeling. It aims to understand how disruptions in one part of a supply chain propagate through interconnected entities across industries.

## Problem Statement
Traditional supply chain predictive models rely on linear, isolated time-series data. They fail to understand complex global networks and cannot predict how a localized crisis in one industry will affect entirely unrelated industries across the globe.

## Objectives
- Represent supply chains as interconnected graphs.
- Identify important suppliers and network dependencies.
- Analyze the impact of supply chain disruptions.
- Predict potential ripple effects across the network.
- Support better supply chain risk management.

## Technologies Used
- Python
- NetworkX, Pandas, Matplotlib
- Graph Analysis & Machine Learning
- Data Visualization

## Project Structure
- `main.py` – Main project execution file.
- `graph_dev/` – Graph network development and ripple simulation modules.
- `AtmoGraph_DataPreprocessing/` – Dataset preprocessing pipelines and notebooks.
- `index.html` – Browser-based interactive dashboard.
- `README.md` – Project documentation.

## Modules & Features

### 1. Graph Network Development
- Develop supply chain graphs connecting suppliers, factories, warehouses, and retailers.
- Downstream ripple effect simulation and impact scoring.
- Graph analysis, critical node identification, and SVG/JSON export.
- Module lead: Kishore G.

### 2. Ripple-Effect Prediction
Choose option 45 from the menu, enter a disrupted company, and provide a severity from 1 to 100. AtmoGraph estimates downstream risk using network distance and the affected company's configured failure probability. This is a transparent heuristic for exploration.

### 3. Dashboard Data Export
Choose option 46 to export the current dashboard summary, company details, network connections, and simulation history to `atmograph_dashboard.json`. The export includes company counts, network health, and ripple-risk estimates.

### 4. Disruption Dataset Preprocessing
Choose option 47 in the Python menu to validate and clean the raw disruption dataset. Press Enter at either prompt to use default source and output paths.

The workflow can also be executed directly from CLI:
```text
python data_preprocessing.py
python data_preprocessing.py --input path/to/source.csv --output path/to/clean.csv
```

### 5. Browser Dashboard
Open `index.html` in a browser to explore the interactive dashboard. Search or filter companies by status, select a company as the disruption source, and adjust severity to view downstream risk estimates.
