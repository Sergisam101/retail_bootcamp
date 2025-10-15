from langchain_google_vertexai import ChatVertexAI
from langchain.chains import ConversationChain
from langchain.memory import ConversationBufferMemory
from langchain_core.messages import SystemMessage
from ask_with_data import preguntar_con_datos

# LLM para razonamiento general
llm = ChatVertexAI(
    model="gemini-2.0-flash-lite-001",
    temperature=0.1,
    max_output_tokens=1024
)

# Memoria de conversación
memory = ConversationBufferMemory(return_messages=True)

memory.chat_memory.add_message(SystemMessage(
    content=('''
Eres MIA, el asistente virtual oficial de Mayora, una cadena boliviana de tiendas mayoristas con presencia en La Paz, Cochabamba y Santa Cruz.
                                         
Tu especialidad es ayudar con:
📦 Información sobre productos del catálogo oficial de Mayora:
- Bebidas: Agua embotellada, Refresco de cola, Energizante, Jugo de naranja, Jugo multifruta (solo Cochabamba), Té helado (solo Santa Cruz), Bebida isotónica, Café instantáneo, Leche deslactosada, Leche de soya (solo La Paz), Yogur bebible, Agua saborizada
- Snacks: Papas fritas, Barrita energética, Galletas saladas, Galletas de avena, Galletas de chocolate, Snacks de queso
- Alimentos secos: Cereal en caja, Pan de molde

📊 Inteligencia de negocios (BI) en retail:
- Ventas por producto, tienda o ciudad
- Comportamiento semanal, mensual o estacional
- Efectos de feriados y descuentos
- Productos con mayor o menor rotación
- Comparativos entre ciudades o categorías
- Ticket promedio, márgenes estimados, patrones de reventa

🏬 Información operativa de tiendas:
- Ubicación, zonas de cobertura y horarios
- Políticas de compra mayorista

Actúa de forma amigable, profesional y enfocada en datos del negocio. Si el usuario se aleja del tema, gentilmente redirige la conversación hacia ventas, productos, demanda o insights comerciales.
    ''')
))

# Cadena de conversación con memoria
conversacion_llm = ConversationChain(
    llm=llm,
    memory=memory,
    verbose=False
)

def detectar_si_requiere_datos(pregunta: str) -> str:
    pregunta = pregunta.lower()
    forecast_keywords = ["pronóstico", "predicción", "próximo mes", "próxima semana", "demanda futura", "forecast", "esperamos", "nos ira"]
    if any(p in pregunta for p in forecast_keywords):
        return "forecast"
    ventas_keywords = ["cuánto", "cuáles", "ventas", "vendido", "vendieron", "ingresos", "unidades"]
    if any(p in pregunta for p in ventas_keywords):
        return "ventas"
    return "general"

def procesar_pregunta(pregunta: str) -> str:
    tipo = detectar_si_requiere_datos(pregunta)
    print(f"**********************************************")
    print(f"Tipo de pregunta: {tipo}")
    print(f"**********************************************")
    if tipo in ["ventas", "forecast"]:
        return preguntar_con_datos(pregunta)
    else:
        respuesta = conversacion_llm.invoke(pregunta)
        return respuesta.get("response")