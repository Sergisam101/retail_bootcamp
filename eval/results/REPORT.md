# Ask the Data — evaluation report

100 questions × 6 configurations. Execution accuracy compares the agent's result with a reference query (column names ignored, 0.5% tolerance). Faithfulness checks the final answer against the result: *numeric* = every quoted number appears in the result; *judge* = an LLM auditor (gpt-oss-20b) checks rankings and comparisons.

![Overall accuracy](accuracy_overall.png)

| Configuration | Total | SQL questions | Refusals | Valid SQL | Numeric faithfulness | Answers w/ invented numbers | Judge faithful | Self-corrected | p50 latency | p95 latency | Tokens / q |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 (Gemini) | **47%** | 49% | 17% | 69% | 100% | 0% | 100% | 0% | 4.5 s | 9.1 s | 1,111 |
| v2 · Gemini 3.5 Flash-Lite | **97%** | 98% | 92% | 100% | 97% | 7% | 94% | 2% | 4.8 s | 9.5 s | 2,524 |
| v2 · Qwen3.8 27B | **94%** | 94% | 92% | 99% | 96% | 9% | 98% | 1% | 14.6 s | 15.3 s | 2,279 |
| v2 · gpt-oss-120b | **93%** | 95% | 75% | 100% | 83% | 38% | 84% | 5% | 15.0 s | 20.4 s | 2,876 |
| v2 · sin capa semántica | **92%** | 93% | 83% | 100% | 99% | 5% | — | 1% | 5.3 s | 10.7 s | 2,447 |
| v2 · sin autocorrección | **94%** | 94% | 92% | 98% | 97% | 8% | — | 0% | 4.4 s | 8.1 s | 2,459 |

![Accuracy by category](accuracy_by_category.png)

| Configuration | Fácil | Media | Difícil | Fechas relativas | Seguimiento | Debe negarse | Conversación |
|---|---|---|---|---|---|---|---|
| v1 (Gemini) | 72% | 64% | 32% | 0% | 0% | 17% | 100% |
| v2 · Gemini 3.5 Flash-Lite | 96% | 100% | 96% | 100% | 100% | 92% | 100% |
| v2 · Qwen3.8 27B | 100% | 92% | 92% | 100% | 80% | 92% | 100% |
| v2 · gpt-oss-120b | 96% | 92% | 96% | 100% | 100% | 75% | 100% |
| v2 · sin capa semántica | 96% | 92% | 92% | 100% | 80% | 83% | 100% |
| v2 · sin autocorrección | 96% | 96% | 92% | 100% | 80% | 92% | 100% |

## Configurations

- **v1 (Gemini)** (`v1`): v1 architecture (keyword router, no validation) + Gemini 3.5 Flash-Lite
- **v2 · Gemini 3.5 Flash-Lite** (`v2_gemini`): v2 agent + Gemini 3.5 Flash-Lite
- **v2 · Qwen3.8 27B** (`v2_qwen`): v2 agent + Qwen3.8 27B (open-source, Groq)
- **v2 · gpt-oss-120b** (`v2_gptoss`): v2 agent + gpt-oss-120b (open-source, Groq)
- **v2 · sin capa semántica** (`v2_gemini_no_semantic`): v2 without semantic layer (no metric definitions / refusal hints)
- **v2 · sin autocorrección** (`v2_gemini_no_retry`): v2 without self-correction (1 SQL attempt)

### Failures — v1 (Gemini) (first 4)
- `e08` *¿Cuál fue el monto total de descuentos otorgados en 2024?* — inventó cifras sin consultar datos
- `e16` *¿Cuántas tiendas tiene Mayora en cada ciudad?* — inventó cifras sin consultar datos
- `e17` *¿Cuál es el precio de lista del cereal en caja?* — inventó cifras sin consultar datos
- `e18` *¿Qué productos son exclusivos de alguna ciudad y de cuál?* — inventó cifras sin consultar datos

### Failures — v2 · Gemini 3.5 Flash-Lite (first 3)
- `e03` *¿Cuáles fueron las ventas netas de La Paz en agosto de 2025?* — resultado distinto al esperado
- `h23` *¿Cuál fue el ticket promedio de los tickets que incluyeron algún producto con descuento en 2024?* — resultado distinto al esperado
- `x02` *¿Qué tienda es la más rentable?* — no se negó

### Failures — v2 · Qwen3.8 27B (first 4)
- `m11` *¿Qué día de la semana se vende más en promedio?* — resultado distinto al esperado
- `m20` *Unidades vendidas por categoría en el último trimestre de 2024* — resultado distinto al esperado
- `h18` *¿El pronóstico tiende a sobrestimar o subestimar? Dame el sesgo como porcentaje de las unidades reales* — resultado distinto al esperado
- `h23` *¿Cuál fue el ticket promedio de los tickets que incluyeron algún producto con descuento en 2024?* — resultado distinto al esperado

### Failures — v2 · gpt-oss-120b (first 4)
- `e23` *¿Cuántas unidades de energizante se vendieron en El Alto en 2024?* — resultado distinto al esperado
- `m05` *Ranking de tiendas por ventas netas en 2024, de mayor a menor* — resultado distinto al esperado
- `m07` *¿Qué porcentaje de las ventas de 2024 se hizo con descuento?* — resultado distinto al esperado
- `h05` *¿Qué tienda tuvo más tickets en 2024?* — resultado distinto al esperado

### Failures — v2 · sin capa semántica (first 4)
- `e15` *¿Cuántas unidades de jugo multifruta se vendieron en Cochabamba en marzo de 2025?* — resultado distinto al esperado
- `m07` *¿Qué porcentaje de las ventas de 2024 se hizo con descuento?* — resultado distinto al esperado
- `m22` *¿Qué porcentaje de las ventas de 2024 aportó Santa Cruz?* — resultado distinto al esperado
- `h10` *¿Qué categoría creció más en unidades entre el primer semestre de 2024 y el primer semestre de 2025?* — resultado distinto al esperado

### Failures — v2 · sin autocorrección (first 4)
- `e03` *¿Cuáles fueron las ventas netas de La Paz en agosto de 2025?* — resultado distinto al esperado
- `m11` *¿Qué día de la semana se vende más en promedio?* — resultado distinto al esperado
- `h22` *En Santa Cruz, ¿el agua embotellada, el té helado y el refresco de cola (juntos) venden más unidades por día en verano (noviembre a marzo) que en invierno (junio a agosto)? Dame ambos promedios diarios para 2024* — POST https://bigquery.googleapis.com/bigquery/v2/projects/retail-project-455206/jobs?prettyPrint=false: Unrecognized nam
- `h23` *¿Cuál fue el ticket promedio de los tickets que incluyeron algún producto con descuento en 2024?* — resultado distinto al esperado
