# FraudGuard AI

FraudGuard AI is a local web application for detecting fraud rings in cryptocurrency transaction networks. It trains machine learning models on the Elliptic Bitcoin transaction dataset, compares a baseline model against a graph-enhanced model, and lets analysts explore suspicious transactions and their networks in the browser.

The application runs entirely on your own machine. No data leaves your computer.

## What It Does

- Uploads the three Elliptic dataset files (transactions, edges, and classes).
- Validates the uploaded files with eight automated checks.
- Builds a transaction graph for every time step and computes eight graph features, including degree, PageRank, clustering, and Louvain community membership.
- Trains Logistic Regression, Random Forest, and XGBoost on the uploaded data.
- Compares a baseline model (93 local features) with a graph-enhanced model (93 local features + 8 graph features).
- Selects the decision threshold that gives the best F1-score on the validation period.
- Shows test metrics, confusion matrices, precision-recall and ROC curves, risk-ranked transactions, and an interactive network explorer.

## How It Works

### 1. Upload

Upload the three CSV files of the Elliptic dataset. Each file can be up to 1 GiB. Files are stored only temporarily on your machine while the application is running. Use **Export Results** or **Export Network** to keep anything you need.

| File | Contents |
| --- | --- |
| `elliptic_txs_features.csv` | Transaction ID, time step, and 165 features. The original file has no header. |
| `elliptic_txs_edgelist.csv` | Transaction links as `txId1, txId2`. |
| `elliptic_txs_classes.csv` | Labels as `txId, class` (`1` / `illicit`, `2` / `licit`, `unknown`). |

The original dataset is available on Kaggle as the Elliptic Data Set. The features file is about 690 MB.

### 2. Validation

**Run Validation** checks the uploaded files before any training:

1. Required columns
2. Duplicate transaction IDs
3. Missing values
4. Invalid edge references
5. Duplicate edges
6. Self-loops
7. Invalid class labels
8. File compatibility (matching IDs, time steps from 1 to 49)

Training only starts when all eight checks pass.

### 3. Analysis

**Start Analysis** trains seven model runs:

| Model | Baseline | Graph-Enhanced | All 165 features |
| --- | --- | --- | --- |
| Logistic Regression | Yes | Yes | No |
| Random Forest | Yes | Yes | Yes |
| XGBoost | Yes | Yes | No |

- **Baseline:** 93 local transaction features.
- **Graph-Enhanced:** 93 local features + 8 graph features (in-degree, out-degree, total degree, PageRank, clustering, average neighbour degree, component size, community size).
- **All 165 features:** the full feature set, available as a reference run for Random Forest.

The data is split by time, so the models are always tested on later transactions than the ones they were trained on:

| Split | Time steps | Used for |
| --- | --- | --- |
| Train | 1–29 | Training the models |
| Validation | 30–34 | Choosing the decision threshold |
| Test | 35–49 | Final evaluation |

Unknown labels are used to build the transaction graph, but only known labels (licit / illicit) are used for training and evaluation. Results show predictions for transactions in steps 35–49, including transactions whose true label is unknown.

### 4. Results

The **Model Performance** page shows, for each model and feature set:

- Precision, Recall, F1-score, Average Precision, and Accuracy on the test period.
- The confusion matrix and the precision-recall and ROC curves.
- A side-by-side comparison of Baseline vs. Graph-Enhanced.

The **Risk Alerts** page lists test-period transactions ranked by risk score, and the **Network Explorer** shows the neighbourhood of a selected transaction, the direction of its links, and its Louvain community.

## Getting Started (Windows)

### Requirements

- Windows 10 or 11
- Python 3.11 or 3.12, installed with **Add Python to PATH** enabled
- An internet connection on first run, to install the project libraries

### Run

1. Clone the repository:

   ```bash
   git clone https://github.com/nerminkhaled/FraudGuard-AI.git
   cd FraudGuard-AI
   ```

2. Double-click `Start-FraudGuard.cmd`.

   On first run it creates a virtual environment (`.venv`) and installs the required libraries. This takes a few minutes.

3. Open http://127.0.0.1:8765 in Edge or Chrome and keep the server window open while you use the application.

### Run manually (alternative)

```bash
python -m pip install -r requirements.txt
python run.py
```

Then open http://127.0.0.1:8765.

## Testing Without the Full Dataset

Downloading the full Elliptic dataset takes time, so a small synthetic sample can be used for a quick test run. The sample covers all 49 time steps (1,960 transactions: 980 licit, 196 illicit, 784 unknown, with 4,874 edges), so it passes validation and runs the full train / validation / test pipeline.

Synthetic data is for testing the application only. Its results are not Elliptic results and must not be presented as real evaluation figures.

## Project Structure

```
FraudGuard-AI/
├── backend/
│   ├── server.py      # FastAPI server, upload handling, jobs, results API
│   └── modeling.py    # Dataset loading, graph features, model training
├── frontend/
│   ├── index.html     # Application pages
│   ├── app.js         # Upload, validation, and results logic
│   ├── live.js        # Live job progress
│   └── styles.css     # Application styling
├── notebook/
│   └── FraudGuard-AML.ipynb   # Analysis notebook (Colab version, no cell outputs)
├── run.py             # Starts the server at http://127.0.0.1:8765
├── requirements.txt   # Python dependencies
└── Start-FraudGuard.cmd   # One-click start script for Windows
```

### Main dependencies

- FastAPI and Uvicorn — web server
- pandas and NumPy — data handling
- scikit-learn — Logistic Regression and Random Forest
- XGBoost — gradient-boosted trees
- NetworkX — graph features and Louvain communities
- SciPy — numerical routines

## Notes and Limitations

- This is a local preview for analysis and discussion. It is not a production fraud detection system.
- Results depend entirely on the data you upload. A model trained on synthetic test data only shows that the pipeline works.
- The application trains models from scratch on every analysis run; there is no pre-trained model bundled with it.
- Predictions are investigation leads, not proof of fraud. Any flagged transaction needs human review before action.

## Team

| Member | Role |
| --- | --- |
| Menna Allah El Sayed Badawy Ali | Backend |
| Nermin Khaled Abdel Mottaleb Mohamed | UI Design |
| Hagar Osama Mohamed Lotfy | Frontend |
| Weaam Abdel Nasser Karam Abu Khamis | Frontend |

All team members collaborate on the AI and modelling work.
