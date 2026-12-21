from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain
from langchain_google_vertexai import ChatVertexAI
from bigquery_tool import ejecutar_consulta
from prompt import prompt_base

llm = ChatVertexAI(
    model="gemini-pro",
    temperature=0.1,
    max_output_tokens=1024,
)

# Prompt para que Gemini genere SQL
sql_gen_prompt = PromptTemplate(
    input_variables=["pregunta"],
    template=prompt_base + """
Basado en esta pregunta de negocio: {pregunta}
Genera una consulta SQL para BigQuery.
Usa solo las tablas que conoces.
Devuelve solo la consulta dentro de un bloque de ```sql.
"""
)

# Prompt para explicar los resultados
respuesta_prompt = PromptTemplate(
    input_variables=["pregunta", "resultado"],
    template="""
Eres un asistente de BI para retail. El usuario preguntó: {pregunta}

El resultado de BigQuery fue:
{resultado}

Responde al usuario de forma clara y concisa con base en ese resultado.
"""
)

# Cadena para generar SQL
sql_chain = LLMChain(llm=llm, prompt=sql_gen_prompt)

# Cadena para generar respuesta explicativa
respuesta_chain = LLMChain(llm=llm, prompt=respuesta_prompt)

def preguntar_con_datos(pregunta: str) -> str:
    # Paso 1: Obtener la consulta SQL
    consulta_raw = sql_chain.run(pregunta).strip()

    # Extraer SQL del bloque ```sql ... ```
    if "```sql" in consulta_raw:
        consulta_sql = consulta_raw.split("```sql")[1].split("```")[0].strip()
    else:
        consulta_sql = consulta_raw

    print("📄 Consulta generada:\n", consulta_sql)

    # Paso 2: Ejecutar consulta
    resultado = ejecutar_consulta(consulta_sql)
    print("📊 Resultado real:\n", resultado)

    # Paso 3: Generar respuesta clara
    respuesta = respuesta_chain.run(pregunta=pregunta, resultado=resultado)
    return respuesta
