from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain
from langchain_core.runnables import RunnableSequence
from langchain_google_vertexai import ChatVertexAI
from bigquery_tool import ejecutar_consulta
from prompt import prompt_base
from google.cloud import aiplatform
from google.oauth2 import service_account
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Cargar credenciales desde archivo
CRED_GENAI_PATH = (HERE.parent / "retail-genai-credentials.json").resolve()
credentials = service_account.Credentials.from_service_account_file(str(CRED_GENAI_PATH))

# Inicializar Vertex AI
aiplatform.init(
    project="retail-project-455206",
    location="us-central1",
    credentials=credentials
)

llm = ChatVertexAI(
    model="gemini-2.0-flash-lite-001",
    temperature=0.0,
    max_output_tokens=1024,
    project="retail-project-455206",
    location="us-central1",
    credentials=credentials
)

sql_gen_prompt = PromptTemplate(
    input_variables=["pregunta"],
    template=prompt_base + """
Basado en esta pregunta de negocio: {pregunta}
Genera una consulta SQL para BigQuery.
Usa solo las tablas que conoces.
Devuelve solo la consulta dentro de un bloque de ```sql.
"""
)

respuesta_prompt = PromptTemplate(
    input_variables=["pregunta", "resultado"],
    template="""
Eres un asistente de BI para retail. El usuario preguntó: {pregunta}

El resultado de BigQuery fue:
{resultado}

Tu tarea es responder estrictamente con base en ese resultado.
- Si el resultado está vacío o no tiene suficientes datos, responde que no se encontraron datos relevantes.
- Nunca inventes ni adivines valores.
- Sé breve, profesional y enfocado en negocio.
"""
)

#sql_chain = LLMChain(llm=llm, prompt=sql_gen_prompt)
sql_chain = sql_gen_prompt | llm
respuesta_chain = LLMChain(llm=llm, prompt=respuesta_prompt)

def preguntar_con_datos(pregunta: str) -> str:
    #consulta_raw = sql_chain.run(pregunta).strip()
    #consulta_raw = sql_chain.invoke({"pregunta": pregunta}).strip()
    consulta_raw = sql_chain.invoke({"pregunta": pregunta}).content.strip()


    if "```sql" in consulta_raw:
        consulta_sql = consulta_raw.split("```sql")[1].split("```")[0].strip()
    else:
        consulta_sql = consulta_raw

    # 🔧 Fix automático: corregimos `:` por `.` si aparece mal
    consulta_sql = consulta_sql.replace("retail-project-455206:retail_sales", "retail-project-455206.retail_sales")

    print("📄 Consulta generada:\n", consulta_sql)

    resultado = ejecutar_consulta(consulta_sql)
    print("📊 Resultado real:\n", resultado)
    
    # Limitar resultado a las primeras 20 líneas para evitar overflow
    if isinstance(resultado, str) and len(resultado) > 5000:
        resultado = resultado[:5000] + "\n...[truncado]..."

    if not resultado or resultado.strip() == "":
        return "No se encontraron datos relevantes para responder tu pregunta."

    respuesta = respuesta_chain.run(pregunta=pregunta, resultado=resultado)

    return respuesta