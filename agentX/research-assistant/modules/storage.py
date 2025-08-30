import sqlite3
import json
import os
from config import SQLITE_DB_PATH

def init_db():
    """Initializes the SQLite database and creates tables if they don't exist."""
    os.makedirs(os.path.dirname(SQLITE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(SQLITE_DB_PATH)
    cursor = conn.cursor()
    
    # Existing knowledge table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS knowledge (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            metric TEXT NOT NULL,
            answer TEXT NOT NULL,
            source TEXT,
            confidence REAL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # New facts table for regex-based extraction
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS facts(
            company TEXT, metric TEXT, value REAL, unit TEXT,
            year TEXT, file TEXT, page INTEGER, source TEXT,
            file_hash TEXT, query TEXT, answer_json TEXT,
            PRIMARY KEY(company, metric, year, file_hash, query)
        )
    """)
    
    conn.commit()
    conn.close()

def cache_put(row):
    """Saves a fact extraction result to the cache."""
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.execute("""INSERT OR REPLACE INTO facts
        (company, metric, value, unit, year, file, page, source, file_hash, query, answer_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (row.get("company"), row.get("metric"), row.get("value"), row.get("unit"), row.get("year"),
         row.get("file"), row.get("page"), row.get("source", "Annual Report"),
         row.get("file_hash"), row.get("query"), json.dumps(row)))
    conn.commit()
    conn.close()

def cache_get(company, query, file_hash):
    """Retrieves a cached fact by company, query, and file hash."""
    conn = sqlite3.connect(SQLITE_DB_PATH)
    cur = conn.execute("""SELECT answer_json FROM facts
                       WHERE company=? AND query=? AND file_hash=?""",
                    (company, query, file_hash))
    row = cur.fetchone()
    conn.close()
    return json.loads(row[0]) if row else None

def save_answer(company, query, answer, sources, confidence=None):
    """
    Saves a structured answer to the SQLite knowledge base.
    'query' is used as 'metric' for simplicity in this initial version.
    """
    conn = sqlite3.connect(SQLITE_DB_PATH)
    cursor = conn.cursor()
    
    source_str = ", ".join(sources) if sources else None

    cursor.execute(
        "INSERT INTO knowledge (company, metric, answer, source, confidence) VALUES (?, ?, ?, ?, ?)",
        (company, query, answer, source_str, confidence)
    )
    conn.commit()
    conn.close()

def fetch_answers(company=None):
    """
    Fetches saved answers from the SQLite knowledge base.
    Optionally filters by company.
    """
    conn = sqlite3.connect(SQLITE_DB_PATH)
    cursor = conn.cursor()
    
    if company:
        cursor.execute("SELECT company, metric, answer, source, confidence, timestamp FROM knowledge WHERE company = ?", (company,))
    else:
        cursor.execute("SELECT company, metric, answer, source, confidence, timestamp FROM knowledge")
    
    results = []
    for row in cursor.fetchall():
        results.append({
            "company": row[0],
            "query": row[1], # Using 'query' for consistency with app.py
            "answer": row[2],
            "source": row[3],
            "confidence": row[4],
            "timestamp": row[5]
        })
    
    conn.close()
    return results

def fetch_answer_by_query(query, company=None):
    """
    Fetches a saved answer from the SQLite knowledge base by query.
    Optionally filters by company.
    """
    conn = sqlite3.connect(SQLITE_DB_PATH)
    cursor = conn.cursor()
    
    if company:
        cursor.execute("SELECT company, metric, answer, source, confidence, timestamp FROM knowledge WHERE metric = ? AND company = ?", (query, company))
    else:
        cursor.execute("SELECT company, metric, answer, source, confidence, timestamp FROM knowledge WHERE metric = ?", (query,))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            "company": row[0],
            "query": row[1],
            "answer": row[2],
            "source": row[3],
            "confidence": row[4],
            "timestamp": row[5]
        }
    return None

# Initialize the database when the module is imported
init_db()
