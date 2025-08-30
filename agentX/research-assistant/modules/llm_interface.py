import google.generativeai as genai
import os
from config import GEMINI_API_KEY, LLM_MODEL

# --- config ---
GEMINI = bool(int(os.getenv("USE_GEMINI", "0")))  # set USE_GEMINI=1 to enable
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

# Configure the generative AI model
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
else:
    print("Warning: GEMINI_API_KEY is not set. LLM features will likely fail.")

def gemini_consolidate(pages_text, question):
    if not GEMINI:
        return None
    model = genai.GenerativeModel(GEMINI_MODEL)
    prompt = {
        "role": "user",
        "parts": [(
            "Extract installed capacity as a single figure with unit. "
            "If multiple years, return a list newest first. "
            "Respond ONLY as JSON with keys: company, metric, items[{year, value, unit, page_hint}], notes."
            "\n\nContext:\n" + pages_text + "\n\nQuestion:\n" + question
        )]
    }
    resp = model.generate_content([prompt])
    return resp.text.strip()

def ask_gemini(query, context_chunks):
    """
    Sends a query and relevant context to the Gemini API for summarization and answer extraction.
    Returns the generated answer.
    """
    if not GEMINI_API_KEY:
        return "Gemini API key is not configured. Please set GEMINI_API_KEY."

    # The context_chunks check is removed here because for re-ranking,
    # the context is embedded directly in the prompt, and context_chunks might be empty.
    # If context_chunks is truly needed for the main ask function, it should be handled there.

    model = genai.GenerativeModel(LLM_MODEL)
    
    context_str = "\n---\n".join(context_chunks) if context_chunks else "" # Handle empty context_chunks
    prompt = f"""
    You are an expert research assistant for CDMO/Pharma analysis.
    Based *only* on the following context, answer the query concisely and accurately.
    If the answer cannot be found in the context, state that clearly. Do not use outside knowledge.

    Context:
    {context_str}

    Query: {query}

    Answer:
    """

    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        print(f"Error calling Gemini API: {e}. Ensure GEMINI_API_KEY is valid and model '{LLM_MODEL}' is accessible.")
        return "An error occurred while communicating with the Gemini API."
