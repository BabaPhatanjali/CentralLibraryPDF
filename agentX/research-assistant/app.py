import argparse
import os
import json
from modules import cheap_retriever, retriever, llm_interface, storage

def ingest(file_path, company, year):
    """
    Placeholder for ingestion. In the new workflow, extraction is done directly.
    This function can be used for future embedding-based ingestion.
    """
    print("NOTE: The 'ingest' command is a placeholder in the cheap retriever workflow.")
    print("Use the 'extract' command to process a document for specific facts.")
    pass

def extract(file_path, company, year):
    """Extract a specific metric using the cheap retriever."""
    if not os.path.exists(file_path):
        print(f"Error: File not found at {file_path}")
        return
    
    print(f"🚀 Extracting 'installed capacity' from {file_path} for {company} ({year})...")
    result = cheap_retriever.extract_installed_capacity(file_path, company, year_hint=year)
    print("\n✅ Extraction complete.\n")
    print(json.dumps(result, indent=2))

def ask(query, company=None, save=False):
    """Ask a question, first checking the knowledge base and then the ingested documents."""
    print(f"\n🔎 Query: {query}")

    # Step 1: Check the knowledge base first
    saved_answer = storage.fetch_answer_by_query(query, company=company)
    if saved_answer:
        print("\n📌 Answer found in knowledge base:\n")
        print(saved_answer['answer'])
        print(f"\n📂 Source (from knowledge base): {saved_answer.get('source', 'N/A')}")
        return

    # Step 2: If not in knowledge base, proceed with document retrieval and LLM
    print("Answer not found in knowledge base. Searching documents...")
    context_chunks, sources = retriever.get_relevant_chunks(query, company=company)
    
    if not context_chunks:
        print("Could not find relevant documents to answer the query.")
        return

    answer = llm_interface.ask_gemini(query, context_chunks)
    
    print("\n📌 Answer (from documents):\n")
    print(answer)
    
    if sources:
        print("\n📂 Sources:")
        for source in set(sources): # Use set to avoid duplicate source listings
            print(f"- {source}")

    if save and company:
        storage.save_answer(company, query, answer, sources)
        print("\n💾 Answer saved to knowledge base.")

def show_saved(company=None):
    """Show saved answers from the knowledge base."""
    results = storage.fetch_answers(company)
    
    if not results:
        print("No saved knowledge found.")
        return

    print("\n📊 Saved Knowledge:\n")
    for r in results:
        print(f"- Company: {r['company']}")
        print(f"  Query: {r['query']}")
        print(f"  Answer: {r['answer']}")
        print(f"  Source: {r.get('source', 'N/A')}")
        print("-" * 20)

def main():
    """Main function to handle command-line arguments."""
    parser_cli = argparse.ArgumentParser(description="Agentic Research Assistant CLI")
    subparsers = parser_cli.add_subparsers(dest="command", help="Available commands")

    # Ingest command (placeholder)
    ingest_parser = subparsers.add_parser("ingest", help="Placeholder for future embedding ingestion")
    ingest_parser.add_argument("--file", required=True, help="Path to the PDF file")
    ingest_parser.add_argument("--company", required=True, help="Company name")
    ingest_parser.add_argument("--year", required=True, type=int, help="Year of the document")

    # Extract command
    extract_parser = subparsers.add_parser("extract", help="Extract a specific metric from a PDF")
    extract_parser.add_argument("--file", required=True, help="Path to the PDF file")
    extract_parser.add_argument("--company", required=True, help="Company name")
    extract_parser.add_argument("--year", required=True, type=int, help="Year of the document")

    # Ask command (for general Q&A)
    ask_parser = subparsers.add_parser("ask", help="Ask a general question (uses embeddings)")
    ask_parser.add_argument("--query", required=True, help="The question to ask")
    ask_parser.add_argument("--company", help="Filter by company (optional)")
    ask_parser.add_argument("--save", action="store_true", help="Save the answer to the knowledge base")

    # Saved command
    saved_parser = subparsers.add_parser("saved", help="Show saved answers")
    saved_parser.add_argument("--company", help="Filter by company (optional)")

    args = parser_cli.parse_args()

    if args.command == "ingest":
        ingest(args.file, args.company, args.year)
    elif args.command == "extract":
        extract(args.file, args.company, args.year)
    elif args.command == "ask":
        ask(args.query, company=args.company, save=args.save)
    elif args.command == "saved":
        show_saved(company=args.company)
    else:
        parser_cli.print_help()

if __name__ == "__main__":
    main()
