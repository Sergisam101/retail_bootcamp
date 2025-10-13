# app.py
import streamlit as st
from chat_engine import procesar_pregunta
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Asegurar que se usen las credenciales correctas
CRED_GENAI_PATH = (HERE.parent / "retail-genai-credentials.json").resolve()
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(CRED_GENAI_PATH)

st.set_page_config(page_title="Retail BI Assistant", page_icon="🛒")

st.title("🧠 Retail BI Assistant")

# Inicializar el historial del chat en la sesión
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "¡Hola! Soy **MIA**, tu asistente virtual de Mayora 🛒\n\n"
                "Estoy aquí para ayudarte con información sobre productos mayoristas, ventas por ciudad, demanda futura y análisis de negocio.\n"
                "Puedes preguntarme, por ejemplo:\n"
                "- ¿Cuáles fueron los productos más vendidos en Santa Cruz?\n"
                "- ¿Qué categoría tuvo mayor crecimiento en agosto?\n"
                "- ¿Cómo será la demanda de jugo de naranja la próxima semana?\n\n"
                "¿Qué quieres analizar hoy?"
            )
        }
    ]

# Mostrar mensajes anteriores
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Entrada de usuario
if prompt := st.chat_input("Haz una pregunta sobre ventas, demanda, productos..."):
    # Mostrar mensaje del usuario
    with st.chat_message("user"):
        st.markdown(prompt)
    # Guardar en historial
    st.session_state.messages.append({"role": "user", "content": prompt})

    # Procesar respuesta
    with st.chat_message("assistant"):
        with st.spinner("Pensando..."):
            respuesta = procesar_pregunta(prompt)
            st.markdown(respuesta)
    # Guardar respuesta en historial
    st.session_state.messages.append({"role": "assistant", "content": respuesta})
