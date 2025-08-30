import pdfplumber

def parse_pdf_pages(path):
    """Extracts text from each page of a PDF and returns a list of (page_number, text)."""
    pages = []
    try:
        with pdfplumber.open(path) as pdf:
            for i, p in enumerate(pdf.pages):
                t = p.extract_text() or ""
                pages.append((i + 1, t))
    except Exception as e:
        print(f"Error parsing PDF {path} with pdfplumber: {e}")
    return pages

def parse_pdf(file_path):
    """
    Parses a PDF file and extracts text content, returning a list of text chunks per page.
    """
    pages_content = parse_pdf_pages(file_path)
    # Return just the text content from each page tuple
    return [content for _, content in pages_content]
