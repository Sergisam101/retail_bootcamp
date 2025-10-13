from langchain.agents import Tool
from google.cloud import bigquery
from google.oauth2 import service_account
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Configuración explícita
CREDENTIALS_PATH = (HERE.parent / "retail-genai-credentials.json").resolve()
PROJECT_ID = "retail-project-455206"
LOCATION = "us-central1"

# Autenticación
credentials = service_account.Credentials.from_service_account_file(CREDENTIALS_PATH)
client = bigquery.Client(project=PROJECT_ID, credentials=credentials, location=LOCATION)

def ejecutar_consulta(sql_query: str) -> str:
    query_job = client.query(sql_query)
    results = query_job.result()

    output = []
    for row in results:
        formatted = ", ".join(f"{k}: {v}" for k, v in dict(row).items())
        output.append(f"- {formatted}")

    if not output:
        return "No se encontraron resultados."

    return "\n".join(output)

# Herramienta LangChain
bigquery_tool = Tool(
    name="BigQuery",
    func=ejecutar_consulta,
    description="Usa esta herramienta para responder preguntas sobre ventas o demanda en BigQuery usando SQL."
)
