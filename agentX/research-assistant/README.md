# Agentic Research Assistant for CDMO/Pharma Analysis

This tool automates the retrieval, filtering, and extraction of key company datapoints from filings and reports, leveraging the Google Gemini API for reasoning and summarization.

## Goals

*   Automate retrieval of company disclosures (annual reports, BSE filings, press releases).
*   Autonomously decide which documents are relevant for a query (e.g., "installed capacity" → annual reports).
*   Parse long PDFs and extract structured data using the Google Gemini API.
*   Present answers in a clean text or table format.
*   Allow the analyst to save/like answers into a local knowledge memory (SQLite or vector DB).
*   Over time, build a private, structured knowledge base of company metrics.

## Core Features

1.  **Document Ingestion**: Input PDFs, parse them, store embeddings in Chroma/FAISS, and save metadata.
2.  **Retrieval + LLM Query**: Query system where an analyst asks questions, retrieves relevant chunks, passes context to Gemini API, and returns structured answers.
3.  **Answer Management**: CLI or Streamlit interface with options to save/like answers into SQLite and export saved data.
4.  **Autonomous Document Filtering**: Rules/heuristics for deciding document type relevance.
5.  **Lean Fact Extraction**: A regex-first approach for extracting specific, structured facts (like "installed capacity") directly from PDFs, minimizing LLM calls and token usage.

## Tech Stack

*   Python
*   Google Gemini API (`google-generativeai`)
*   Chroma/FAISS (vector DB)
*   SQLite (structured memory)
*   Streamlit or CLI (interface)

## Setup

1.  **Clone the repository**:
    ```bash
    git clone [repository-url]
    cd research-assistant
    ```
2.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```
3.  **Configure API Key**: Set your Google Gemini API key as an environment variable:
    ```bash
    export GEMINI_API_KEY="YOUR_GEMINI_API_KEY"
    ```
    (On Windows, use `set GEMINI_API_KEY="YOUR_GEMINI_API_KEY"`)

## Usage

### Ingest a PDF

```bash
python app.py ingest --file data/raw/sai_2024.pdf --company "Sai Life" --year 2024
```

### Ask a question

```bash
python app.py ask --query "What is total installed capacity?" --company "Sai Life" --save
```

### Show saved knowledge

```bash
python app.py saved --company "Sai Life"
```

### Extract a specific fact (e.g., installed capacity)

```bash
python app.py extract --file data/raw/sai_2024.pdf --company "Sai Life" --year 2024
```

## Lean Fact Extraction Workflow

For structured data points like "installed capacity", the tool uses a lean, cost-effective approach:

1.  **Regex Page Scanning**: Each page of the PDF is scanned with targeted regex patterns to find candidate pages containing the metric.
2.  **Direct Extraction**: If a clean match with number and unit is found, the value is extracted directly without any LLM call.
3.  **Selective LLM Use**: If multiple or ambiguous values are found, only the relevant pages are sent to the LLM for consolidation.
4.  **Aggressive Caching**: Results are cached by `(company, file_hash, query)` to avoid re-processing the same document.

This approach significantly reduces token usage (by 90%+ in many cases) and provides faster, more predictable results for structured facts.
