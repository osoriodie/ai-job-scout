# 🎯 AI Job Scout

▶️ **Probala online:** https://ai-job-scout-diego.streamlit.app

Prototipo de agente de IA que busca ofertas remotas, analiza qué tan bien encajan con tu CV y redacta un mensaje de postulación.

## El problema
Buscar trabajo implica leer muchas ofertas, estimar a ojo cuáles encajan y escribir un mensaje distinto para cada una.

## Probalo sin API key
El botón **Ver ejemplo** muestra resultados ficticios, para ver cómo funciona sin configurar nada.

## Qué hace
- Trae ofertas remotas desde [Remote OK](https://remoteok.com).
- Filtra por rol, palabras clave y país o región.
- Puntúa cada oferta de 0 a 100, explica el encaje y señala qué reforzar.
- Sugiere un mensaje para el recruiter, en español o inglés.
- Exporta los resultados a CSV.

## Decisiones de producto
- **El usuario elige la IA** (Gemini o Claude) según la clave que tenga.
- **Cada usuario usa su propia API key**: la app no la guarda.
- **Modelos de respaldo en Gemini**, por si uno está saturado.

## Cómo ejecutarlo
```bash
pip install -r requirements.txt
streamlit run app.py
```
Necesitás una API key de [Google AI Studio](https://aistudio.google.com) o de [Anthropic](https://console.anthropic.com).

## Privacidad y límites
- El texto del CV se envía al proveedor de IA elegido.
- El puntaje es orientativo, lo genera un modelo de IA.
- Muchas ofertas no indican país, así que el filtro puede dejarlas fuera.

## Próximos pasos
- Sumar más fuentes de ofertas.
- Medir si el puntaje coincide con las respuestas reales de los recruiters.
