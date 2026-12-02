# 🇮🇳 GR SARTHI – Maharashtra Government Resolution Intelligence Platform
> **शासन निर्णय आता समजणार सोप्या भाषेत**  
> *"Government Resolutions, Simplified for Everyone."*

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-14.2-black?logo=next.js&logoColor=white)](https://nextjs.org)
[![FAISS](https://img.shields.io/badge/FAISS-CPU-blue)](https://github.com/facebookresearch/faiss)
[![Gemini](https://img.shields.io/badge/Google%20Gemini-3.8%20Flash-4285F4?logo=google&logoColor=white)](https://aistudio.google.com)

---

## 🏛️ Project Overview

**GR Sarthi** is an AI-powered multilingual government document intelligence platform designed to help Maharashtra citizens understand and retrieve accurate information from official **Maharashtra Government Resolutions (GRs)** and **Government Orders (शासन आदेश)**.

Government resolutions are frequently published in complex administrative terminology, spanning multiple departments and lengthy PDF scans. GR Sarthi bridges this divide by providing:

1. **Natural Language Inquiry** in **Marathi (मराठी)**, **Hindi (हिन्दी)**, and **English**.
2. **Hybrid RAG Pipeline**: Dense semantic search (FAISS + `paraphrase-multilingual-MiniLM-L12-v2`) combined with sparse keyword search (BM25 with Devanagari tokenization) and Reciprocal Rank Fusion (RRF).
3. **Exact PDF Page Citations**: Every factual claim is backed by the exact source document name and original 1-based page number.
4. **Scanned PDF OCR Fallback**: Multi-tier extraction with PyMuPDF and Gemini Vision OCR for legacy scanned Marathi documents.
5. **Interactive Voice Interaction**: Microphone-based voice search and natural spoken answers (TTS) with play, pause, and stop controls.
6. **Executive Summarizer & Comparison**: Instant policy briefing and side-by-side GR differences.
7. **Apple-Inspired Design Language**: Clean glassmorphism, responsive cards, dark/light mode, and mobile navigation.

---

## 📐 System Architecture

```mermaid
graph TB
    subgraph "Frontend - Next.js App Router"
        Dashboard["Dashboard & Stats"]
        Chat["Chat (SSE Streaming)"]
        Voice["Voice I/O (Web Speech API)"]
        Explorer["Document Explorer"]
        Viewer["In-Browser PDF Viewer"]
        Summarizer["GR Summarizer"]
        Comparison["Compare GRs"]
    end

    subgraph "Backend - FastAPI Service"
        Router["Agent Router<br/>(QA, Search, Summary, Compare)"]
        QP["Query Processor<br/>(Language Detect + Entity Extraction)"]
        Hybrid["Hybrid Retriever<br/>(FAISS + BM25 + Neighbors)"]
        Rerank["Domain Reranker"]
        Gen["Answer Generator<br/>(Strict Grounding Prompt)"]
        Ingest["Ingestion Pipeline<br/>(PyMuPDF + Gemini Vision OCR)"]
    end

    subgraph "Storage & AI Models"
        Gemini["Google Gemini 3.8 Flash"]
        MiniLM["SentenceTransformers (384d)"]
        FAISSIndex["FAISS Vector Index (IndexFlatIP)"]
        SQLiteDB["SQLite / PostgreSQL (SQLAlchemy)"]
        PDFStorage["File Storage (data/raw_pdfs)"]
    end

    Chat --> Router
    Router --> QP --> Hybrid
    Hybrid --> FAISSIndex
    Hybrid --> MiniLM
    Hybrid --> Rerank --> Gen --> Gemini
    Explorer --> Ingest --> PDFStorage
    Ingest --> FAISSIndex
    Ingest --> SQLiteDB
```

---

## 🚀 Quick Start Guide (Windows / Local)

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**
- (Optional) **Google Gemini API Key** (offline fallback operates even without key)

---

### Step 1: Clone and Configure Environment

```powershell
cd c:\Users\OM\OneDrive\Desktop\chatbot

# Copy environment template
copy .env.example .env
```

Open `.env` and add your Google Gemini API key:
```env
GEMINI_API_KEY=your_actual_key_here
GEMINI_MODEL=gemini-3.8-flash
```

---

### Step 2: Start Backend (FastAPI)

```powershell
# Open Terminal 1
cd c:\Users\OM\OneDrive\Desktop\chatbot\backend

# Install dependencies (if not already installed)
pip install -r requirements.txt

# Start backend server
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The backend automatically:
- Creates the SQLite database at `data/gr_sarthi.db`
- Seeds the 10-page real-world test document: **`Mouje-Golwadi-25-11-2026.pdf`**
- Builds the FAISS vector index and BM25 index
- Starts at **`http://127.0.0.1:8000`** (Swagger docs at `/docs`)

---

### Step 3: Start Frontend (Next.js)

```powershell
# Open Terminal 2
cd c:\Users\OM\OneDrive\Desktop\chatbot\frontend

# Install dependencies (if not already installed)
npm install

# Start Next.js development server
npm run dev
```

Visit **`http://localhost:3000`** in your browser.

---

## 🧪 Real-World Sample Test Document

The platform comes pre-configured with the official sample Maharashtra Government Order:

- **Filename:** `Mouje-Golwadi-25-11-2026.pdf`
- **Order No:** `TPS-3026/69/CR-300/2026/UD-30`
- **Department:** Urban Development Department (नगर विकास विभाग)
- **Date:** 25 November 2026
- **Pages:** 10 Pages (Marathi: pp. 1–5, English: pp. 7–9)
- **Subject:** Partial lapse of reservation for Technical College, Gut No. 32 (Part), Mouje Golwadi under Section 127(2) of MR&TP Act, 1966.

---

## 🎯 Mandatory Evaluation Questions & Answers

You can ask any of these 21 questions in the Chat interface:

### Marathi Questions
1. **मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?**  
   *उत्तर:* साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (Technical College). [Page 3]
2. **या शासन आदेशाचा दिनांक काय आहे?**  
   *उत्तर:* २५ नोव्हेंबर २०२६. [Page 1]
3. **या आदेशामध्ये कोणत्या गट क्रमांकाचा उल्लेख आहे?**  
   *उत्तर:* गट क्र. ३२ (भाग), मौजे गोलवाडी. [Page 3]
4. **तांत्रिक महाविद्यालयासाठी असलेले आरक्षण रद्द झाले आहे का?**  
   *उत्तर:* होय, आरक्षण **अंशतः व्यपगत** (Partly Lapsed) झाले आहे. संपूर्ण आरक्षण रद्द झालेले नाही. [Page 4]
5. **आरक्षण कोणत्या कायद्याच्या कोणत्या कलमानुसार व्यपगत करण्यात आले आहे?**  
   *उत्तर:* महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, १९६६ चे कलम १२७(२). [Page 4]
6. **जमीन मालकांना कोणत्या दोन अटींचे पालन करावे लागेल?**  
   *उत्तर:*  
   - **अट १:** अद्ययावत व प्रमाणित मोजणी नकाशा (Mojani Sheet) सादर केलेला नसल्याने भविष्यातील वादाची जबाबदारी संबंधितांची राहील. [Page 4]  
   - **अट २:** भाग आराखडा प्रमाणीकृत करण्यापूर्वी भूमी अभिलेख विभागाकडून प्रमाणित मोजणी नकाशा नियोजन प्राधिकरणास सादर करावा लागेल. [Page 5]
7. **उच्च न्यायालयाच्या आदेशाची तारीख काय आहे?**  
   *उत्तर:* ७ ऑगस्ट २०२४ (रिट याचिका क्र. ८२५३/२०२४, औरंगाबाद खंडपीठ). [Page 4]
8. **भाग नकाशा नागरिकांच्या तपासणीसाठी कुठे उपलब्ध आहे?**  
   *उत्तर:* महानगर आयुक्त, छत्रपती संभाजीनगर महानगर प्रदेश विकास प्राधिकरण यांच्या कार्यालयात १ महिन्यासाठी. [Page 5]

---

### English Questions
1. **What is the subject of this Government Order?**  
   *Answer:* Partial lapse of land reservation for Technical College in the Sanctioned Development Plan of CIDCO, Waluj Mahanagar at Mouje Golwadi. [Page 7]
2. **Which land is covered by this order?**  
   *Answer:* Gut No. 32 (Part), Mouje Golwadi, Taluka and District Chhatrapati Sambhajinagar. [Page 7]
3. **What was the original reservation for the land?**  
   *Answer:* Site No. 04/117 – Technical College. [Page 7]
4. **Under which section was the reservation declared lapsed?**  
   *Answer:* Section 127(2) of the Maharashtra Regional and Town Planning Act, 1966. [Page 8]
5. **What are the two conditions imposed by the Government?**  
   *Answer:* Condition 1 (responsibility for future area disputes without certified map) and Condition 2 (mandatory submission of certified Mojani Sheet from Land Records before part plan authentication). [Page 8]
6. **What was the date of the notice served under Section 127(1)?**  
   *Answer:* 13 October 2017. [Page 8]
7. **What is the relevant High Court writ petition number?**  
   *Answer:* Writ Petition No. 8253/2024, High Court of Bombay (Aurangabad Bench), final order dated 7 August 2024. [Page 8]

---

### Cross-Language Scenarios
- **Ask in Hindi:** "महाराष्ट्र सरकार ने तकनीकी कॉलेज के आरक्षण पर क्या फैसला लिया?" -> Grounded answer generated from Marathi & English source pages with citations.
- **Mixed Marathi/English:** "Golwadi madhye Technical College reservation kiti lapse zale ahe?" -> Correctly understands partial lapse.

---

## 🧪 Running Automated Tests

Run the complete backend test suite:

```powershell
cd c:\Users\OM\OneDrive\Desktop\chatbot\backend

# Run all unit and integration tests
python -m pytest ..\tests -v
```

Expected output:
```
tests/test_ingestion.py::test_chunker_basic PASSED
tests/test_ingestion.py::test_metadata_extractor PASSED
tests/test_rag_evaluation.py::test_query_processor_marathi_questions PASSED
tests/test_rag_evaluation.py::test_query_processor_english_questions PASSED
tests/test_rag_evaluation.py::test_answer_generator_grounding PASSED
tests/test_api.py::test_health_endpoint PASSED
tests/test_api.py::test_document_stats_and_sample_seed PASSED
tests/test_api.py::test_chat_non_streaming PASSED

======================= 8 passed in 8.5s =======================
```

---

## 📦 Project Structure

```
c:\Users\OM\OneDrive\Desktop\chatbot\
├── backend/
│   ├── app/
│   │   ├── agents/          # Specialized agents (QA, Search, Summary, Compare, Citation)
│   │   ├── api/             # FastAPI REST & SSE endpoints
│   │   ├── core/            # Config, security, exceptions, dependency injection
│   │   ├── database/        # SQLAlchemy async models, engine, and CRUD
│   │   ├── ingestion/       # PDF processor, OCR, chunker, embedder, FAISS indexer
│   │   ├── rag/             # Query processor, hybrid retriever, reranker, generator
│   │   └── main.py          # FastAPI application entrypoint
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/             # Next.js 14 App Router pages
│   │   ├── components/      # Sidebar, Header, UI widgets
│   │   ├── hooks/           # useVoice (STT + TTS)
│   │   ├── lib/             # API client, constants, utils
│   │   └── styles/          # Tailwind & Apple-inspired CSS
│   ├── package.json
│   └── tailwind.config.js
├── data/
│   ├── indexes/             # FAISS binary vector index
│   ├── raw_pdfs/            # Uploaded PDF documents
│   └── gr_sarthi.db         # SQLite relational database
├── docker/
│   ├── Dockerfile.backend
│   └── Dockerfile.frontend
├── tests/                   # Pytest automated test suite
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## ⚖️ License & Attribution
Developed for the Final Year B.Tech Capstone Project.  
Built for the citizens of Maharashtra.
