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

```text
AtmoGraph-Supply-Chain-Ripple-Effect-Predictor/
├── main.py                     # Master application entrypoint CLI (options 0-47)
├── requirements.txt            # Unified project Python dependencies
├── README.md                   # Complete team project documentation & architecture guide
├── .gitignore                  # Git ignore rules
├── frontend/                   # Interactive browser dashboard UI
│   └── index.html              # AtmoGraph visual web dashboard
├── tests/                      # Automated unit test suite
│   ├── __init__.py
│   └── test_data_preprocessing.py
├── AtmoGraph_DataPreprocessing/# Preprocessing module (Sri Varshini)
│   ├── data_preprocessing.py   # Streaming dataset validation & cleaning pipeline
│   ├── AtmoGraph_Data_Preprocessing.ipynb
│   └── data/
├── graph_dev/                  # Graph Network Development module (Kishore)
│   ├── build_network.py        # Generates nodes.csv and edges.csv
│   ├── build_supplier_attributes.py # Computes disruption stats per supplier
│   ├── graph_loader.py         # NetworkX directed graph builder & validator
│   ├── downstream_analysis.py  # BFS downstream propagation analysis
│   ├── ripple_simulation.py    # Disruption propagation heuristic
│   ├── visualize_ripple.py     # SVG visualization generator
│   ├── export_json.py          # API JSON export
│   ├── test_graph_module.py    # Unit tests (graph loader & ripple)
│   └── network_data/           # Synthetic nodes, edges & mapping tables
├── eda_src/                    # Exploratory Data Analysis module (Aniket)
│   ├── notebooks/
│   │   └── eda.ipynb           # Univariate, bivariate, correlation analysis
│   └── README.md
└── datasets/                   # Raw and processed supply chain datasets
    ├── raw/
    └── processed/
```

## Modules & Features

### 1. Graph Network Development
- Develop supply chain graphs connecting suppliers, factories, warehouses, and retailers.
- Downstream ripple effect simulation and impact scoring.
- Graph analysis, critical node identification, and SVG/JSON export.
- Module lead: Kishore G.

### 2. Exploratory Data Analysis (EDA)
- Comprehensive univariate, bivariate, and categorical distributions.
- Correlation matrices and statistical summaries of disruption factors.
- Module lead: Aniket.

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
