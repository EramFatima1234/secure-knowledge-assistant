
import os
import secrets
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from src.audit_logger import log_audit_event
from src.langgraph_agent import ask_knowledge_graph


# --------------------------------------------------
# Environment configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="Secure Knowledge Assistant",
    description="Team-aware company knowledge API",
    version="1.0.0"
)


# --------------------------------------------------
# ChromaDB connection
# --------------------------------------------------

client = chromadb.PersistentClient(
    path=str(PROJECT_ROOT / "data" / "chroma_db")
)

collection = client.get_collection(
    name="company_knowledge"
)


# --------------------------------------------------
# Audit logging helper
# --------------------------------------------------

def audit(action: str, team: str, outcome: str) -> None:
    """Record an API event without sensitive request data."""

    log_audit_event(
        service="api",
        action=action,
        team=team,
        outcome=outcome,
    )


# --------------------------------------------------
# API key authentication
# --------------------------------------------------

API_KEYS = [
    (os.getenv("HR_API_KEY"), "hr"),
    (os.getenv("FINANCE_API_KEY"), "finance"),
    (os.getenv("GENERAL_API_KEY"), "general"),
    # Administrator is listed last so that, if a key value is ever
    # duplicated by mistake, the less-privileged team wins.
    (os.getenv("ADMIN_API_KEY"), "admin"),
]

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False
)


def get_authenticated_team(
    api_key: str | None = Depends(api_key_header)
) -> str:
    """Authenticate the API key and identify the user's team."""

    if not api_key:
        audit("authentication", "unknown", "denied")

        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API key"
        )

    for configured_key, team in API_KEYS:
        if configured_key and secrets.compare_digest(
            api_key, configured_key
        ):
            return team

    audit("authentication", "unknown", "denied")

    raise HTTPException(
        status_code=401,
        detail="Missing or invalid API key"
    )


# --------------------------------------------------
# Team-based document access
# --------------------------------------------------

ALLOWED_TEAMS = {
    "hr": ["hr", "all"],
    "finance": ["finance", "all"],
    "general": ["all"],
    "admin": ["hr", "finance", "all"],
}

DOCUMENT_NOT_FOUND = "Document section not found"


# --------------------------------------------------
# Document retrieval helper
# --------------------------------------------------

def retrieve_documents(
    question: str,
    user_team: str,
    number_of_results: int = 5
) -> list:
    """Retrieve only documents accessible to the authenticated team."""

    allowed_teams = ALLOWED_TEAMS.get(user_team)

    if not allowed_teams:
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )

    results = collection.query(
        query_texts=[question],
        n_results=number_of_results,
        where={
            "team": {
                "$in": allowed_teams
            }
        }
    )

    documents = []

    if not results["documents"] or not results["documents"][0]:
        return documents

    for index, content in enumerate(results["documents"][0]):

        metadata = results["metadatas"][0][index]

        documents.append({
            "title": metadata["title"],
            "doc_id": metadata["doc_id"],
            "team": metadata["team"],
            "version": metadata["version"],
            "source": metadata["source"],
            "parent_section": metadata["parent_section"],
            "section": metadata["section"],
            "content": content
        })

    return documents


# --------------------------------------------------
# Health check
# --------------------------------------------------

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "Secure Knowledge Assistant"
    }


# --------------------------------------------------
# Request models
# --------------------------------------------------

class SearchRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=1000
    )


class DocumentSectionRequest(BaseModel):
    doc_id: str = Field(
        min_length=1,
        max_length=200
    )

    section: str = Field(
        min_length=1,
        max_length=500
    )


# --------------------------------------------------
# Search endpoint
# --------------------------------------------------

@app.post("/search")
def search_knowledge(
    request: SearchRequest,
    user_team: str = Depends(get_authenticated_team)
):
    """Return relevant document sections accessible to the team."""

    try:
        question = request.question.strip()

        if not question:
            raise HTTPException(
                status_code=422,
                detail="Question cannot be empty"
            )

        documents = retrieve_documents(
            question=question,
            user_team=user_team
        )

        audit("search", user_team, "success")

        return {
            "question": question,
            "user_team": user_team,
            "results": documents
        }

    except HTTPException:
        audit("search", user_team, "denied")
        raise

    except Exception:
        audit("search", user_team, "error")
        raise


# --------------------------------------------------
# AI answer endpoint - LangGraph integration
# --------------------------------------------------

@app.post("/ask")
def ask_question(
    request: SearchRequest,
    user_team: str = Depends(get_authenticated_team)
):
    """Generate an answer through the LangGraph workflow."""

    try:
        question = request.question.strip()

        if not question:
            raise HTTPException(
                status_code=422,
                detail="Question cannot be empty"
            )

        # Run the LangGraph workflow.
        # user_team comes from the authenticated API key.
        graph_response = ask_knowledge_graph(
            question=question,
            user_team=user_team
        )

        audit("ask", user_team, "success")

        return {
            "question": graph_response["question"],
            "user_team": graph_response["user_team"],
            "answer": graph_response["answer"],
            "sources": graph_response["sources"]
        }

    except HTTPException:
        audit("ask", user_team, "denied")
        raise

    except Exception:
        audit("ask", user_team, "error")
        raise


# --------------------------------------------------
# List accessible documents endpoint
# --------------------------------------------------

@app.get("/sources")
def list_sources(
    user_team: str = Depends(get_authenticated_team)
):
    """Return unique documents accessible to the authenticated team."""

    try:
        allowed_teams = ALLOWED_TEAMS.get(user_team)

        if not allowed_teams:
            raise HTTPException(
                status_code=403,
                detail="Access denied"
            )

        results = collection.get(
            where={
                "team": {
                    "$in": allowed_teams
                }
            },
            include=["metadatas"]
        )

        unique_documents = {}

        for metadata in results["metadatas"]:

            doc_id = metadata["doc_id"]

            if doc_id not in unique_documents:
                unique_documents[doc_id] = {
                    "title": metadata["title"],
                    "doc_id": doc_id,
                    "team": metadata["team"],
                    "version": metadata["version"],
                    "source": metadata["source"],
                    "date": metadata.get("date", "")
                }

        documents = sorted(
            unique_documents.values(),
            key=lambda document: document["title"].lower()
        )

        audit("list_sources", user_team, "success")

        return {
            "user_team": user_team,
            "total_documents": len(documents),
            "documents": documents
        }

    except HTTPException:
        audit("list_sources", user_team, "denied")
        raise

    except Exception:
        audit("list_sources", user_team, "error")
        raise


# --------------------------------------------------
# Get a specific document section endpoint
# --------------------------------------------------

@app.post("/documents/section")
def get_document_section(
    request: DocumentSectionRequest,
    user_team: str = Depends(get_authenticated_team)
):
    """
    Retrieve a specific document section.

    Inaccessible, nonexistent, and unmatched sections return
    the same generic 404 response.
    """

    try:
        allowed_teams = ALLOWED_TEAMS.get(user_team)

        if not allowed_teams:
            raise HTTPException(
                status_code=403,
                detail="Access denied"
            )

        doc_id = request.doc_id.strip()
        requested_section = request.section.strip()

        if not doc_id or not requested_section:
            raise HTTPException(
                status_code=422,
                detail="Document ID and section are required"
            )

        # Search only within documents authorized for this team.
        results = collection.get(
            where={
                "$and": [
                    {"doc_id": doc_id},
                    {
                        "team": {
                            "$in": allowed_teams
                        }
                    }
                ]
            },
            include=["documents", "metadatas"]
        )

        # Match the exact section name.
        for index, metadata in enumerate(results["metadatas"]):

            if metadata["section"] != requested_section:
                continue

            audit("get_document_section", user_team, "success")

            return {
                "title": metadata["title"],
                "doc_id": metadata["doc_id"],
                "team": metadata["team"],
                "version": metadata["version"],
                "source": metadata["source"],
                "parent_section": metadata["parent_section"],
                "section": metadata["section"],
                "content": results["documents"][index]
            }

        # Same response for inaccessible and nonexistent sections.
        audit(
            "get_document_section",
            user_team,
            "not_found_or_forbidden"
        )

        raise HTTPException(
            status_code=404,
            detail=DOCUMENT_NOT_FOUND
        )

    except HTTPException:
        raise

    except Exception:
        audit("get_document_section", user_team, "error")
        raise
