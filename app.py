import csv
import io
import json
import time
import re
import requests
import streamlit as st
from pypdf import PdfReader

st.set_page_config(page_title="AI Job Scout", page_icon="🎯", layout="wide")

st.title("🎯 AI Job Scout")
st.caption(
    "Prototipo de agente de IA que busca ofertas remotas, analiza el fit con tu CV y redacta tu mensaje de postulación."
)

# Texto a buscar en la ubicación de cada oferta, según la opción elegida
COUNTRIES = {
    "Todos": [],
    "Argentina": ["argentina", "buenos aires"],
    "LATAM": ["latam", "latin america", "south america", "argentina", "brazil", "mexico", "colombia", "chile", "uruguay", "peru"],
    "Estados Unidos": ["united states", "usa", "us"],
    "España": ["spain", "españa", "madrid", "barcelona"],
    "Global": ["worldwide", "anywhere", "global"],
}


def has_term(term: str, text: str) -> bool:
    """Busca la palabra completa (así "AI" no coincide con "email")."""
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


# ---------------- SIDEBAR: Configuración del usuario ----------------
with st.sidebar:
    st.header("⚙️ Configuración")
    provider = st.radio(
        "Proveedor de IA",
        ["Gemini (Google)", "Claude (Anthropic)"],
        help="Elige el modelo que prefieras usar según la API Key que tengas disponible.",
    )
    if "Gemini" in provider:
        api_key = st.text_input(
            "Gemini API Key",
            type="password",
            help="Consíguela gratis en aistudio.google.com. No se guarda en ningún servidor.",
        )
    else:
        api_key = st.text_input(
            "Anthropic API Key",
            type="password",
            help="Consíguela en console.anthropic.com (empieza con sk-ant-...). No se guarda en ningún servidor.",
        )

    target_role = st.text_input("Rol / Keywords", value="Product Manager")
    extra_keywords = st.text_input(
        "Palabras clave extra (separadas por coma)",
        value="fintech, payments, AI, SQL, Python",
    )
    country = st.selectbox("País / región", list(COUNTRIES))
    max_jobs = st.slider(
        "Cantidad máxima de ofertas a analizar",
        min_value=3,
        max_value=15,
        value=6,
    )
    lang = st.selectbox(
        "Idioma del análisis y mensaje", ["Inglés (English)", "Español"]
    )
    st.divider()
    st.markdown("💡 **Tip:** Podés pegar tu CV en texto o subirlo en PDF.")

# ---------------- INPUT: CV del usuario ----------------
col1, col2 = st.columns(2)
with col1:
    uploaded_cv = st.file_uploader("Sube tu CV (PDF)", type=["pdf"])
with col2:
    cv_text_input = st.text_area(
        "O pega un resumen de tu CV aquí",
        height=140,
        placeholder="Ej: Project Manager / Product Analyst con 5+ años en fintech, pagos (QR, POS), SQL, Python e IA...",
    )


def extract_pdf_text(file) -> str:
    reader = PdfReader(io.BytesIO(file.read()))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def fetch_remoteok_jobs(query: str, limit: int = 10, country: str = "Todos") -> list[dict]:
    """Consulta la API pública de RemoteOK y filtra por palabras clave."""
    url = "https://remoteok.com/api"
    headers = {"User-Agent": "AI-Job-Scout-Prototype/1.0"}
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()[1:]  # el primer elemento son metadatos

    terms = [t.strip().lower() for t in re.split(r"[,\s]+", query) if t.strip()]
    matched = []
    for job in data:
        haystack = " ".join([
            str(job.get("position", "")),
            str(job.get("company", "")),
            " ".join(job.get("tags", [])),
            str(job.get("description", "")),
        ]).lower()
        location = str(job.get("location", "")).lower()
        places = COUNTRIES[country]
        if places and not any(has_term(p, location) for p in places):
            continue
        if any(has_term(t, haystack) for t in terms):
            clean_desc = re.sub(r"<[^>]+>", " ", job.get("description", ""))
            matched.append({
                "title": job.get("position", "Sin título"),
                "company": job.get("company", "Empresa"),
                "location": job.get("location", "Remote"),
                "tags": ", ".join(job.get("tags", [])[:6]),
                "url": job.get("url", ""),
                "description": clean_desc[:2500],
            })
        if len(matched) >= limit:
            break
    return matched


def build_prompt(cv_text: str, job: dict, lang: str) -> str:
    """Construye un prompt único reutilizable para cualquier proveedor de IA."""
    return f"""
Actuá como un recruiter técnico senior y asesor de carrera.
Evaluá qué tan bien encaja el siguiente candidato con la oferta laboral.

CV / Perfil del candidato:
{cv_text[:4000]}

Oferta laboral:
- Puesto: {job['title']}
- Empresa: {job['company']}
- Tags: {job['tags']}
- Descripción: {job['description']}

Respondé ÚNICAMENTE con un objeto JSON válido (sin texto adicional ni backticks) con estas claves exactas:
{{
  "score": <número entero de 0 a 100>,
  "fit_summary": "<1-2 oraciones explicando por qué encaja o no>",
  "gaps": "<1 oración con lo que le falta o debe reforzar>",
  "outreach_message": "<mensaje corto y directo de 3-4 líneas listo para enviar al recruiter en {lang}>"
}}
"""
def parse_json_response(raw_text: str) -> dict:
    cleaned = re.sub(r"^```json|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
    return json.loads(cleaned)

def evaluate_with_gemini(api_key: str, prompt: str) -> dict:
    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-lite-latest"]
    headers = {
        "x-goog-api-key": api_key.strip(),
        "Content-Type": "application/json",
    }
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    last_error = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=60)
            if resp.status_code in (429, 503):
                last_error = f"Error {resp.status_code} en {model}: alta demanda temporal."
                time.sleep(2)
                continue
            if not resp.ok:
                raise RuntimeError(f"Error {resp.status_code}: {resp.text}")
            raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return parse_json_response(raw)
        except requests.Timeout:
            last_error = f"Timeout en {model}."
            continue

    raise RuntimeError(last_error or "No se pudo obtener respuesta de Gemini.")

def evaluate_with_anthropic(api_key: str, prompt: str) -> dict:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": "claude-sonnet-5-6",
        "max_tokens": 4000,
        "messages": [{"role": "user", "content": prompt}],
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    raw = "".join(b.get("text", "") for b in resp.json()["content"] if b.get("type") == "text")
    return parse_json_response(raw)


def evaluate_job(provider: str, api_key: str, cv_text: str, job: dict, lang: str) -> dict:
    prompt = build_prompt(cv_text, job, lang)
    if "Gemini" in provider:
        return evaluate_with_gemini(api_key, prompt)
    return evaluate_with_anthropic(api_key, prompt)


# ---------------- MODO DEMO: datos ficticios, sin API key ----------------
DEMO_RESULTS = [
    {
        "Score": 82,
        "Puesto": "Associate Product Manager (ejemplo)",
        "Empresa": "Empresa Ficticia Pagos",
        "Fit": "El perfil combina formación en IA con interés en producto, que es lo que pide el rol.",
        "Gaps": "Falta mostrar experiencia priorizando un backlog con usuarios reales.",
        "Mensaje sugerido": "Hola, vi la búsqueda de Associate PM. Estudio IA y armé un agente que analiza ofertas laborales. ¿Podemos conversar?",
        "Link": "",
    },
    {
        "Score": 64,
        "Puesto": "Junior Project Manager (ejemplo)",
        "Empresa": "Estudio Imaginario",
        "Fit": "Hay buena base técnica, aunque el rol está más enfocado en gestión de plazos y clientes.",
        "Gaps": "Conviene reforzar metodologías ágiles y herramientas como Jira.",
        "Mensaje sugerido": "Hola, me interesa el puesto de Junior PM. Tengo base técnica y ganas de crecer en gestión. ¿Les envío mi CV?",
        "Link": "",
    },
]


def show_results(results: list[dict]) -> None:
    """Muestra la tabla, los mensajes sugeridos y la descarga en CSV."""
    results.sort(key=lambda x: x["Score"], reverse=True)

    # Tabla resumen en Markdown puro (evita el error de pandas/st.dataframe)
    st.subheader("📊 Resumen de ofertas")
    tabla_md = "| Score | Puesto | Empresa | Fit | Oferta |\n"
    tabla_md += "| :---: | :--- | :--- | :--- | :---: |\n"
    for row in results:
        oferta = f"[Ver oferta]({row['Link']})" if row["Link"] else "Ejemplo"
        fit_corto = str(row["Fit"]).replace("|", "-").replace("\n", " ")
        tabla_md += f"| **{row['Score']}/100** | {row['Puesto']} | {row['Empresa']} | {fit_corto} | {oferta} |\n"
    st.markdown(tabla_md)

    # Detalle expandible con mensaje listo para copiar
    st.subheader("📩 Mensajes de postulación sugeridos")
    for row in results:
        with st.expander(
            f"[{row['Score']}/100] {row['Puesto']} – {row['Empresa']}"
        ):
            st.markdown(f"**Por qué encaja:** {row['Fit']}")
            st.markdown(f"**Gaps a cuidar:** {row['Gaps']}")
            if row["Link"]:
                st.markdown(f"**Link:** {row['Link']}")
            st.code(row["Mensaje sugerido"], language=None)

    # Exportar CSV sin pandas
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)
    csv_bytes = output.getvalue().encode("utf-8")

    st.download_button(
        "⬇️ Descargar resultados en CSV",
        data=csv_bytes,
        file_name="job_scout_results.csv",
        mime="text/csv",
    )


# ---------------- EJECUCIÓN ----------------
if st.button("👀 Ver ejemplo (sin API key)", use_container_width=True):
    st.info("Modo demo: las empresas, puestos, puntajes y mensajes son ficticios. No se consulta ninguna IA.")
    show_results([dict(row) for row in DEMO_RESULTS])

if st.button(
    "🚀 Buscar y analizar ofertas", type="primary", use_container_width=True
):
    if not api_key:
        st.error(f"Por favor, ingresá tu API Key de {provider} en el panel izquierdo.")
        st.stop()

    cv_text = ""
    if uploaded_cv:
        cv_text = extract_pdf_text(uploaded_cv)
    if cv_text_input.strip():
        cv_text = (cv_text + "\n" + cv_text_input).strip()

    if not cv_text:
        st.warning("Subí tu CV en PDF o pegá tu resumen para poder calcular el fit.")
        st.stop()

    search_query = f"{target_role}, {extra_keywords}"
    with st.spinner("Buscando ofertas remotas..."):
        try:
            jobs = fetch_remoteok_jobs(search_query, limit=max_jobs, country=country)
        except Exception as e:
            st.error(f"Error consultando ofertas: {e}")
            st.stop()

    if not jobs:
        st.info(
            "No se encontraron ofertas. Probá términos más amplios (ej: 'product', 'project', 'data') o elegí 'Todos' en País."
        )
        st.stop()

    results = []
    progress = st.progress(0, text=f"Analizando ofertas con {provider}...")

    for idx, job in enumerate(jobs):
        try:
            eval_data = evaluate_job(provider, api_key, cv_text, job, lang)
            results.append({
                "Score": int(eval_data.get("score", 0)),
                "Puesto": job["title"],
                "Empresa": job["company"],
                "Fit": eval_data.get("fit_summary", ""),
                "Gaps": eval_data.get("gaps", ""),
                "Mensaje sugerido": eval_data.get("outreach_message", ""),
                "Link": job["url"],
            })
        except Exception as e:
            st.warning(f"No se pudo evaluar '{job['title']}': {e}")
        progress.progress((idx + 1) / len(jobs))

    progress.empty()

    if results:
        show_results(results)
