# 🛏️ Mayora Retail Store — Data Engineering with GenAI Project

This project simulates a **retail store analytics system** built with **PySpark, BigQuery, XGBoost, and Vertex AI**, integrating a **Generative AI assistant** for interactive data queries.
It demonstrates a full **data engineering + machine learning + GenAI pipeline**, from synthetic data creation to model deployment with a Streamlit chatbot.

---

## 📦 Overview

**Main objectives:**

1. Simulate transactional retail data (2020–2025) with Python.
2. Build ETL pipelines in **PySpark** and load clean data into **BigQuery**.
3. Train 180 **XGBoost models** for daily demand forecasting.
4. Deploy a **GenAI Assistant** using **LangChain + Vertex AI (Gemini)** to query insights in natural language.

---

## ⚙️ Environment Setup

### 1. Clone the repository

```bash
git clone https://github.com/your-username/mayora-retail-genai.git
cd mayora-retail-genai
```

### 2. Create and activate environment

```bash
conda env create -f environment.yml
conda activate retail-genai
```

> The environment uses **Python 3.10** and includes PySpark, BigQuery, Vertex AI, and Streamlit dependencies.

---

## 🔐 Credentials Setup

You’ll need **two Google Cloud service accounts** with the following roles:

| Service Account                                                  | Required Roles                                                                                                                                                                                     |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `spark-etl-access@retail-project-455206.iam.gserviceaccount.com` | Editor de datos de BigQuery, Usuario de sesión de lectura de BigQuery, Usuario de trabajo de BigQuery, Usuario de Vertex AI, Visualizador de datos de BigQuery, Visualizador de objetos de Storage |
| `retail-genai@retail-project-455206.iam.gserviceaccount.com`     | Usuario de trabajo de BigQuery, Usuario de Vertex AI, Visualizador de datos de BigQuery                                                                                                            |

Save their credential JSON files in a secure path, e.g.:

```
credentials/
   ├── spark-etl-access.json
   └── retail-genai.json
```

Set the environment variable before running:

```bash
export GOOGLE_APPLICATION_CREDENTIALS="credentials/spark-etl-access.json"
```

---

## 🔧 PySpark Configuration

In `etl/etl_clean_sales_v2.py`, make sure the following environment variables are defined:

```python
import os
os.environ["HADOOP_HOME"] = "D:/hadoop"
os.environ["PYSPARK_PYTHON"] = sys.executable
```

The ETL script uses the BigQuery connector:

```
spark-bigquery-with-dependencies_2.12-0.36.0.jar
```

Place it in:

```
jars/spark-bigquery-with-dependencies_2.12-0.36.0.jar
```

---

## 🚀 How to Run the Project

### 🧩 0. Data Creation and Initial Setup

Create synthetic sales data and configuration:

```bash
jupyter notebook simulated_data_v2.ipynb
```

### 📤 1. Upload Historical Data to BigQuery

Run the data generator and upload up to **October 10, 2025** (the rest loads daily to simulate real-time):

```bash
python data_synthetic/simulated_data_V3.py
```

Table created: `historical_sales`

### ⚙️ 2. ETL Process in PySpark

Cleans and aggregates data into two tables:
`clean_data` and `diary_sales`.
Modes available: `one_day`, `range_days`, `full`, or default `last_day`.

```bash
python etl/etl_clean_sales_v2.py
```

### 🤖 3. Model Predictions (XGBoost)

Executes 180 trained models for daily demand forecasting.

```bash
python ml/etl/etl_prediction.py
```

### 💬 4. GenAI Assistant (Streamlit App)

Runs an interactive chatbot connected to BigQuery and Vertex AI (Gemini):

```bash
streamlit run genai_assistant/app.py
```

---

## 🧠 GenAI Chat Flow

```
[Usuario (Streamlit/app.py)]
       ↓ pregunta
[chat_engine.py]
       ↓ decide tipo de pregunta
├──> pregunta general → LangChain → Gemini (VertexAI) → respuesta
└──> pregunta con datos → ask_with_data.py
         ↓
   [LangChain LLMChain] → Genera SQL con prompt_base
         ↓
   Ejecuta consulta en BigQuery
         ↓
   Interpreta resultado con otro LLMChain
         ↓
   Devuelve respuesta a chat_engine.py
         ↓
   Muestra respuesta en Streamlit
```

---

## 🧮 Tech Stack

| Layer           | Tools                                    |
| --------------- | ---------------------------------------- |
| Data Simulation | Python, Faker                            |
| ETL             | PySpark, BigQuery                        |
| ML Models       | XGBoost                                  |
| Orchestration   | Dataproc / Local Spark                   |
| GenAI Layer     | LangChain, Vertex AI (Gemini), Streamlit |
| Cloud           | Google Cloud Platform                    |

---

## 🖊️ Notes

* The project does **not upload full historical data**, only up to **October 10, 2025** to simulate real operations.
* From that point, data is uploaded **daily** to mimic live ingestion.
* The GenAI assistant can answer **general questions** or **data-based SQL queries** dynamically through BigQuery.

---

## 👨‍💻 Author

**Sergio Samuel Flores Llanque**
Business & Data Specialist | Banco de Crédito de Bolivia
🌍 Bolivia | 💡 Data Engineering • Machine Learning • Generative AI

---