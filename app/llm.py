import json
import re
import subprocess


def _run_ollama(prompt: str) -> str:
    try:
        result = subprocess.run(
            ["ollama", "run", "llama3"],
            input=prompt,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=120,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Ollama was not found. Install Ollama and ensure it is on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Ollama did not respond within 120 seconds.") from exc

    if result.returncode != 0:
        details = result.stderr.strip()
        raise RuntimeError(details or "Ollama could not complete the request.")
    return result.stdout.strip()


def normalize_list(items):
    """
    Ensures every list item is a clean string.
    Converts dicts / weird outputs into readable text.
    """
    if items is None:
        return []
    if not isinstance(items, list):
        items = [items]

    clean = []
    for i in items:
        if isinstance(i, dict):
            clean.append(" ".join(str(v) for v in i.values()))
        else:
            clean.append(str(i))
    return clean


def analyze_business_report(text: str):
    prompt = f"""
You are a senior business analyst.

Return ONLY valid JSON.

Format:
{{
  "executive_summary": [],
  "financial_highlights": [],
  "risks_red_flags": [],
  "opportunities": [],
  "recommended_actions": []
}}

Rules:
- Business & finance focused
- No fluff
- JSON only

DOCUMENT:
{text[:4000]}
"""

    try:
        raw = _run_ollama(prompt)
    except RuntimeError as exc:
        return {
            "executive_summary": [str(exc)],
            "financial_highlights": [],
            "risks_red_flags": [],
            "opportunities": [],
            "recommended_actions": [],
        }

    try:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            raise ValueError("No JSON found")

        parsed = json.loads(match.group())

        return {
            "executive_summary": normalize_list(parsed.get("executive_summary", [])),
            "financial_highlights": normalize_list(parsed.get("financial_highlights", [])),
            "risks_red_flags": normalize_list(parsed.get("risks_red_flags", [])),
            "opportunities": normalize_list(parsed.get("opportunities", [])),
            "recommended_actions": normalize_list(parsed.get("recommended_actions", []))
        }

    except Exception:
        return {
            "executive_summary": ["Could not reliably analyze this report"],
            "financial_highlights": [],
            "risks_red_flags": [],
            "opportunities": [],
            "recommended_actions": []
        }


def answer_question(context: str, question: str, history=None):
    conversation = "\n".join(
        f"{turn['role'].title()}: {turn['content']}" for turn in (history or [])
    ) or "No earlier questions."
    prompt = f"""
You are a business advisor.

Answer clearly and practically, using the report passages and conversation when relevant.

RELEVANT REPORT PASSAGES:
{context}

RECENT CONVERSATION:
{conversation}

QUESTION:
{question}

ANSWER:
"""

    try:
        return _run_ollama(prompt) or "Ollama returned an empty response."
    except RuntimeError as exc:
        return str(exc)
