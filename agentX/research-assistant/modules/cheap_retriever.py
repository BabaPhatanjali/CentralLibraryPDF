import os, re, json, hashlib
from . import storage
from . import llm_interface
from . import parser

# --- utils ---
CAPACITY_PAT = re.compile(
    r"""(?ix)
    (installed\s+capacity|reactor\s+capacity|total\s+installed\s+capacity|
       fermentation\s+capacity|bioreactor\s+capacity|SPPS\s+capacity)
    .*?
    (?P<num>\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?)
    \s*
    (?P<unit>kL|KL|kl|kiloliters?|kilo\s*litre?s?|m3|m\^3|L|liters?)
    """, re.DOTALL
)

# Also pick up rows like "Reactors: 156, Total capacity: 875 kL"
NUM_UNIT_PAT = re.compile(r"(?ix)(?P<num>\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?)\s*(?P<unit>kL|KL|kl|m3|m\^3|L)\b")

def file_md5(path):
    m = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1<<20), b""):
            m.update(chunk)
    return m.hexdigest()

def find_candidates(pages):
    # return list of dicts with page, text, hits
    cands = []
    for pno, txt in pages:
        lowered = txt.lower()
        if any(k in lowered for k in ["installed capacity","reactor","capacity","kL","kl","kilolitre","m3","bioreactor","fermentation","spps"]):
            hits = []
            for m in CAPACITY_PAT.finditer(txt):
                hits.append({"num": m.group("num"), "unit": m.group("unit"), "span": m.span()})
            # fallback: looser num+unit when the header line already implies capacity
            if not hits and ("capacity" in lowered or "reactor" in lowered):
                for m in NUM_UNIT_PAT.finditer(txt):
                    hits.append({"num": m.group("num"), "unit": m.group("unit"), "span": m.span()})
            if hits:
                cands.append({"page": pno, "text": txt, "hits": hits})
    return cands

def normalize_unit(u):
    u = u.replace("^","")
    if u.lower() in ["kl","kiloliter","kiloliters","kilo litre","kilo litres","kilolitre","kilolitres"]:
        return "kL"
    if u.lower() in ["m3","m3".lower(),"m^3"]:
        return "m3"
    if u.lower() in ["l","liter","liters","litre","litres"]:
        return "L"
    return u

def choose_best(cands):
    # heuristic: highest-number kL first, else m3, else L
    best = None
    for c in cands:
        for h in c["hits"]:
            try:
                num = float(h["num"].replace(",","").replace(" ",""))
            except:
                continue
            unit = normalize_unit(h["unit"])
            score = 0
            if unit == "kL": score += 1000
            if unit == "m3": score += 500
            score += min(num, 1e6)/100.0
            item = {"page": c["page"], "value": num, "unit": unit, "text": c["text"]}
            if (best is None) or (score > best["score"]):
                best = {"score": score, "item": item}
    return best["item"] if best else None

def extract_installed_capacity(pdf_path, company, year_hint=None, query="installed capacity"):
    h = file_md5(pdf_path)
    cached = storage.cache_get(company, query, h)
    if cached:
        return cached

    pages = parser.parse_pdf_pages(pdf_path)
    cands = find_candidates(pages)
    if not cands:
        return {"company": company, "metric": "installed_capacity", "status": "not_found", "file": os.path.basename(pdf_path)}

    best = choose_best(cands)
    if best:
        answer = {
            "company": company,
            "metric": "installed_capacity",
            "value": best["value"],
            "unit": best["unit"],
            "year": year_hint,
            "file": os.path.basename(pdf_path),
            "page": best["page"],
            "query": query,
            "source": "Annual Report",
            "status": "direct_regex"
        }
        storage.cache_put(answer)
        return answer

    # fallback - send only matched pages to Gemini
    snippet = "\n\n---\n\n".join([f"[Page {c['page']}]\n{c['text'][:4000]}" for c in cands[:3]])
    g = llm_interface.gemini_consolidate(snippet, f"{company} {query}")
    answer = {
        "company": company, "metric":"installed_capacity","file": os.path.basename(pdf_path),
        "page": cands[0]["page"], "query": query, "source":"Annual Report",
        "status": "gemini_consolidation", "gemini": g
    }
    storage.cache_put(answer)
    return answer

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--company", required=True)
    ap.add_argument("--year", required=False)
    args = ap.parse_args()
    out = extract_installed_capacity(args.file, args.company, args.year)
    print(json.dumps(out, indent=2))
