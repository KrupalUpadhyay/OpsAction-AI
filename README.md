<div align="center">

# OpsAction AI

### Turn business report PDFs into practical insights and follow-up answers.

**A locally run business intelligence assistant powered by FastAPI, Python, and Ollama.**

[Overview](#overview) · [Features](#features) · [Getting-started](#getting-started) · [How-it-works](#how-it-works) · [API](#api) · [Project-structure](#project-structure)

</div>

---

## Overview

OpsAction AI accepts a business report in PDF format, extracts its text, and asks a locally running Ollama model to produce an executive summary, financial highlights, risks, opportunities, and recommended actions. You can then ask questions in a follow-up chat. For each question, the app retrieves relevant report passages and includes recent chat turns as context.

The app is designed to run on your own computer. PDF extraction and passage retrieval happen in the Python app, and prompts are sent to the local Ollama command line process. No external AI API is configured by this project.

## Features

- **PDF report ingestion** with text extraction through `pypdf`.
- **Automatic report insights** covering summaries, financial highlights, risks, opportunities, and actions.
- **Retrieval-augmented question answering:** the report is split into overlapping word-based chunks; a lightweight TF-IDF-style keyword score selects relevant passages for each question.
- **Conversational follow-ups:** up to six recent question-and-answer exchanges are added to the next prompt.
- **Local model inference** through Ollama and the `llama3` model.
- **Simple browser interface** for uploading reports, viewing insights, and chatting.

## Getting started

### Prerequisites

- Python 3.10 or later
- [Ollama](https://ollama.com/download) installed and available on your `PATH`
- The `llama3` model downloaded in Ollama

Download the model once:

```bash
ollama pull llama3
```

### Install and run

From the repository directory, create and activate a virtual environment (recommended), install dependencies, and start the app.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

The launcher starts the web server at `http://127.0.0.1:8000` and opens that address in your browser. Keep the terminal open while using the app. If Ollama is not available or does not respond, the app displays an error in the analysis or chat response.

## How it works

1. Select a text-based PDF in the browser and upload it to the local FastAPI server.
2. `pypdf` extracts text from each page. Empty, unreadable, non-PDF, and password-protected files are rejected with an explanation.
3. The app sends the first 4,000 characters to Ollama for the initial structured analysis.
4. The full extracted text is split into passages of up to 1,000 words with 150 words of overlap.
5. For a follow-up question, the app ranks passages by keyword relevance and sends the top four, the question, and recent conversation turns to Ollama.
6. The response appears in the chat. A new report replaces the previous report and clears chat history.

Retrieval uses built-in Python modules and does not require a vector database or embedding model. It matches keywords, so questions that use very different wording from the report may retrieve less relevant passages.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/` | Serve the web interface. |
| `POST` | `/analyze` | Accept a PDF as multipart form field `file` and return structured report insights. |
| `POST` | `/ask?question=...` | Answer a follow-up question about the current report. |

The server binds to `127.0.0.1` by default. The report and conversation are held in process memory and are cleared when the process stops or a new report is uploaded.

## Project structure

```text
OpsAction-AI/
├── app/
│   ├── llm.py          # Ollama calls and analysis / answer prompts
│   ├── main.py         # FastAPI routes and PDF ingestion
│   ├── retrieval.py    # Text chunking and keyword-based passage ranking
│   └── state.py        # Current report, chunks, and recent conversation
├── static/
│   ├── app.js          # Upload, insight rendering, and chat behavior
│   ├── index.html      # Browser interface
│   └── style.css       # Interface styling
├── requirements.txt
└── run.py              # Local server launcher
```

## Privacy and scope

This project is configured for local use: it binds to the loopback address and invokes Ollama locally. It does not include authentication, persistent storage, multi-user session isolation, or a hosted deployment configuration. The current report and chat history are shared in memory by the running app, so use one report/session at a time. Only text-based PDF content can be analyzed; scanned image-only PDFs need OCR, which is not included.

## Demo

[Watch the demo video](https://mega.nz/file/6oYAQbQb#i5hT3eJQQT2dLuU8xOcJDoEJ1C7rU4sG3Dl3kTNNQDU)
