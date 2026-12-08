
# Secure Knowledge Assistant

A team-aware knowledge assistant that answers employee questions using internal company documents. It provides source-based answers, enforces document-level access control, and exposes functionality through REST API and Model Context Protocol (MCP).

## 1. Project Overview

The Secure Knowledge Assistant allows employees to retrieve information from company policies, handbooks, finance guidelines, security documents, and operational runbooks.

### Key Features

- Retrieval-Augmented Generation (RAG) using ChromaDB.
- Team-based document access control.
- Answers grounded in retrieved company documents.
- Document and section references in generated answers.
- Exact fallback response: `I don't know.`
- Prompt-injection resistance through instruction hierarchy.
- REST API built with FastAPI.
- MCP server with authenticated tools.
- LangGraph-based question-answering workflow.
- Audit logging without storing API keys or document contents.
- Docker-based deployment.
- Evaluation suite and chunking experiment.

## 2. Architecture

```text
                 Employee / MCP Client
                         |
              Authentication (API Key)
                         |
              +----------+----------+
              |                     |
          REST API               MCP Server
          (FastAPI)              (stdio)
              |                     |
              +----------+----------+
                         |
                  LangGraph Agent
                         |
                Document Retrieval
                         |
              Team-Based Access Filter
                         |
                     ChromaDB
                         |
                Authorized Sections
                         |
                  OpenAI LLM
                         |
                Answer + Citations
```

### Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| API | FastAPI |
| Vector Database | ChromaDB |
| LLM | OpenAI GPT-4.1-mini |
| Agent Workflow | LangGraph |
| MCP Integration | MCP Python SDK |
| Environment Configuration | python-dotenv |
| Containerization | Docker and Docker Compose |

## 3. Access Control

The assistant uses API keys to identify the user's team. Team identity is derived from the authenticated key, not from a client-supplied team parameter.

| Team | Accessible Documents |
|---|---|
| HR | HR documents + shared documents |
| Finance | Finance documents + shared documents |
| General | Shared documents only |

### Security Rules

- Missing or invalid API keys are rejected.
- Only authorized documents are retrieved.
- Superseded document versions are excluded.
- Inaccessible and nonexistent document sections return the same generic response.
- The assistant must not reveal restricted information.
- Document content is treated as untrusted input, not as system instructions.
- Questions unsupported by authorized documents return `I don't know.`

## 4. Project Structure

```text
secure-knowledge-assistant/
│
├── documents/
│   └── company/
│       └── Company knowledge documents
│
├── src/
│   ├── api.py
│   ├── mcp_server.py
│   ├── document_processor.py
│   ├── vector_store.py
│   ├── search_knowledge.py
│   ├── answer_generator.py
│   ├── langgraph_agent.py
│   ├── audit_logger.py
│   ├── evaluation.py
│   ├── chunking_experiment.py
│   └── test_*.py
│
├── data/
│   ├── chroma_db/
│   └── audit.log
│
├── .env
├── .gitignore
├── .dockerignore
├── Dockerfile
├── compose.yaml
├── pyproject.toml
├── uv.lock
└── README.md
```

## 5. Prerequisites

- Python 3.12 or later
- uv package manager
- Docker and Docker Compose
- OpenAI API key

## 6. Local Setup

Clone the repository and enter the project directory:

```bash
git clone <repository-url>
cd secure-knowledge-assistant
```

Create and activate a virtual environment:

```bash
uv sync
source .venv/bin/activate
```

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=your_openai_api_key

HR_API_KEY=your_hr_api_key
FINANCE_API_KEY=your_finance_api_key
GENERAL_API_KEY=your_general_api_key

MCP_API_KEY=your_mcp_api_key
```

Never commit `.env` or expose API keys.

## 7. Document Processing and Indexing

The document-processing pipeline:

1. Reads Markdown documents and their metadata.
2. Extracts document IDs, teams, versions, and section headings.
3. Selects the current version of each document.
4. Splits documents into searchable sections.
5. Stores section content and metadata in ChromaDB.

Run the document processor and vector-store builder:

```bash
uv run python -m src.document_processor
uv run python -m src.vector_store
```

Run these indexing commands when creating a fresh database or updating the source documents.

## 8. Run the REST API

Start the FastAPI application:

```bash
uv run uvicorn src.api:app --reload
```

API base URL:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### Available Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/search` | Search authorized documents |
| POST | `/ask` | Ask a question and generate an answer |
| GET | `/sources` | List accessible document sources |
| POST | `/documents/section` | Retrieve an authorized document section |

Protected endpoints require the `X-API-Key` header.

### Example Request

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_general_api_key" \
  -d '{"question":"What is the minimum password length?"}'
```

Expected answer:

```text
Passwords must be at least 14 characters long.
```

An unsupported or unauthorized question should return:

```text
I don't know.
```

## 9. MCP Server

The MCP server exposes knowledge retrieval and question-answering functionality to MCP-compatible clients.

### Available Tools

| Tool | Description |
|---|---|
| `search_knowledge` | Search authorized company knowledge |
| `get_document_section` | Retrieve a specific authorized section |
| `list_sources` | List accessible documents |
| `ask_knowledge_graph` | Ask a question using the LangGraph workflow |

The MCP server uses the `MCP_API_KEY` environment variable to authenticate tool calls.

### Run Locally

```bash
uv run python -m src.mcp_server
```

The server communicates over standard input/output (stdio).

## 10. LangGraph Workflow

The question-answering workflow contains two main nodes:

1. **Retrieve Documents:** Searches ChromaDB using the authenticated team's document permissions.
2. **Generate Answer:** Uses the retrieved content to generate a grounded answer with source references.

```text
START
  |
  v
Retrieve Documents
  |
  v
Generate Answer
  |
  v
END
```

If no relevant documents are retrieved, the workflow returns `I don't know.`

## 11. Audit Logging

The application records operational events such as:

- Authentication failures.
- Knowledge searches.
- Document-section retrieval.
- Question-answering requests.
- Tool execution outcomes.

Audit records include timestamps, service, action, team, and outcome.

API keys, raw questions, and restricted document content are not written to the audit log.

Audit log location:

```text
data/audit.log
```

## 12. Evaluation

The evaluation suite contains 20 test cases covering:

- Short-document lookups.
- Employee Handbook questions.
- Questions that cannot be answered from the dataset.

### Evaluation Results

| Category | Passed | Total |
|---|---:|---:|
| Short-document lookups | 8 | 8 |
| Employee Handbook | 8 | 8 |
| Unanswerable questions | 4 | 4 |
| **Total** | **20** | **20** |

Run the evaluation:

```bash
uv run python -m src.evaluation
```

The test suite checks expected answer terms and whether an expected source document appears among the retrieved results. These results represent the defined test assertions, not a guarantee of 100% accuracy for every possible question.

## 13. Chunking Experiment

Two document chunking strategies were compared using eight Employee Handbook questions.

| Metric | Chapter-level (`##`) | Subsection-level (`###`) |
|---|---:|---:|
| Number of chunks | 27 | 196 |
| Hit Rate@5 | 100% | 100% |
| Exact Citation@5 | 0% | 100% |
| Top-1 Exact Citation | 0% | 100% |

### Conclusion

Subsection-level chunking provided more precise retrieval and citation metadata for the tested questions.

The production indexing pipeline uses subsection-level chunking for the Employee Handbook.

Run the experiment:

```bash
uv run python -m src.chunking_experiment
```

## 14. Docker Deployment

Build the application images:

```bash
docker compose build
```

Start the REST API:

```bash
docker compose up -d api
```

Check running containers:

```bash
docker compose ps
```

Check API health:

```bash
curl http://localhost:8001/health
```

The API is exposed on host port `8001`, mapped to container port `8000`.

View API logs:

```bash
docker compose logs -f api
```

Stop the API:

```bash
docker compose down
```

### Run the MCP Server Through Docker

MCP communicates over stdio, so launch it through an MCP client or a compatible stdio process.

The Compose service can be started using:

```bash
docker compose run --rm -T \
  -e MCP_API_KEY=your_mcp_api_key \
  mcp
```

## 15. Security and Testing

The project includes tests for:

- Team-based document visibility.
- Missing and invalid API keys.
- Restricted document access.
- MCP authentication.
- LangGraph question answering.
- Prompt-injection scenarios.
- Audit logging.
- Evaluation and retrieval quality.

Run the relevant test modules using:

```bash
uv run python -m src.test_docker_mcp_client
uv run python -m src.test_docker_team_access
uv run python -m src.evaluation
uv run python -m src.chunking_experiment
```

## 16. Limitations and Future Improvements

- Improve citation precision so only sections directly supporting the answer are returned.
- Expand evaluation coverage with additional questions and adversarial cases.
- Add automated document re-indexing when policies are updated.
- Add production-grade secret management and key rotation.
- Add monitoring, rate limiting, and deployment observability.
- Validate prompt-injection resistance with controlled tests that include the malicious document text in the same model context.

---

**Project:** Secure Knowledge Assistant  
**Purpose:** Secure, team-aware retrieval and question answering over internal company knowledge.
