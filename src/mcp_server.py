
import os
import secrets
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from src.audit_logger import log_audit_event
from src.langgraph_agent import ask_knowledge_graph as run_knowledge_graph


# --------------------------------------------------
# Environment configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# --------------------------------------------------
# MCP server
# --------------------------------------------------

mcp = FastMCP("Secure Knowledge Assistant")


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
# Audit logging
# --------------------------------------------------

def audit(action: str, team: str, outcome: str) -> None:
    """Record MCP activity without sensitive information."""

    log_audit_event(
        service="mcp",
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
    # Listed last so a duplicated key value resolves to the lower privilege.
    (os.getenv("ADMIN_API_KEY"), "admin"),
]

ALLOWED_TEAMS = {
    "hr": ["hr", "all"],
    "finance": ["finance", "all"],
    "general": ["all"],
    "admin": ["hr", "finance", "all"],
}


def get_authenticated_team() -> str:
    """Authenticate the MCP server using its configured API key."""

    api_key = os.getenv("MCP_API_KEY")

    if not api_key:
        raise PermissionError("Missing or invalid API key")

    for configured_key, team in API_KEYS:
        if configured_key and secrets.compare_digest(
            api_key, configured_key
        ):
            return team

    raise PermissionError("Missing or invalid API key")


def authenticate_tool(action: str) -> str:
    """Authenticate a tool call and audit failed authentication."""

    try:
        return get_authenticated_team()

    except PermissionError:
        audit(action, "unknown", "denied")
        raise


# --------------------------------------------------
# Tool 1: Search knowledge
# --------------------------------------------------

@mcp.tool()
def search_knowledge(question: str) -> dict:
    """Search company documents accessible to the authenticated team."""

    action = "search_knowledge"
    team = authenticate_tool(action)

    try:
        if not question.strip():
            audit(action, team, "empty_query")
            return {"results": []}

        results = collection.query(
            query_texts=[question],
            n_results=5,
            where={
                "team": {
                    "$in": ALLOWED_TEAMS[team]
                }
            }
        )

        documents = []

        if results["documents"] and results["documents"][0]:
            for index, content in enumerate(results["documents"][0]):
                metadata = results["metadatas"][0][index]

                documents.append({
                    "title": metadata["title"],
                    "doc_id": metadata["doc_id"],
                    "team": metadata["team"],
                    "version": metadata["version"],
                    "source": metadata["source"],
                    "chapter": metadata["parent_section"],
                    "section": metadata["section"],
                    "content": content,
                })

        audit(action, team, "success")

        return {
            "user_team": team,
            "question": question,
            "results": documents,
        }

    except Exception:
        audit(action, team, "error")
        raise


# --------------------------------------------------
# Tool 2: Get document section
# --------------------------------------------------

@mcp.tool()
def get_document_section(doc_id: str, section: str) -> dict:
    """Retrieve an exact section if the authenticated team can access it."""

    action = "get_document_section"
    team = authenticate_tool(action)

    try:
        results = collection.get(
            where={
                "$and": [
                    {"doc_id": doc_id},
                    {"section": section},
                    {
                        "team": {
                            "$in": ALLOWED_TEAMS[team]
                        }
                    },
                ]
            },
            include=["documents", "metadatas"],
        )

        if not results["ids"]:
            audit(action, team, "not_found_or_forbidden")
            return {"detail": "Document section not found"}

        metadata = results["metadatas"][0]

        response = {
            "title": metadata["title"],
            "doc_id": metadata["doc_id"],
            "team": metadata["team"],
            "version": metadata["version"],
            "source": metadata["source"],
            "parent_section": metadata["parent_section"],
            "section": metadata["section"],
            "content": results["documents"][0],
        }

        audit(action, team, "success")
        return response

    except Exception:
        audit(action, team, "error")
        raise


# --------------------------------------------------
# Tool 3: List accessible sources
# --------------------------------------------------

@mcp.tool()
def list_sources() -> dict:
    """List unique document metadata accessible to the authenticated team."""

    action = "list_sources"
    team = authenticate_tool(action)

    try:
        results = collection.get(
            where={
                "team": {
                    "$in": ALLOWED_TEAMS[team]
                }
            },
            include=["metadatas"],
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
                    "date": metadata.get("date", ""),
                }

        documents = sorted(
            unique_documents.values(),
            key=lambda item: item["title"].lower(),
        )

        audit(action, team, "success")

        return {
            "user_team": team,
            "total_documents": len(documents),
            "documents": documents,
        }

    except Exception:
        audit(action, team, "error")
        raise


# --------------------------------------------------
# Tool 4: Ask through LangGraph
# --------------------------------------------------

@mcp.tool()
def ask_knowledge_graph(question: str) -> dict:
    """
    Ask a company knowledge question using LangGraph.

    The authenticated MCP team is passed to LangGraph.
    The caller cannot select or override their team.
    """

    action = "ask_knowledge_graph"
    team = authenticate_tool(action)

    try:
        if not question.strip():
            audit(action, team, "empty_query")

            return {
                "user_team": team,
                "answer": "I don't know.",
                "sources": [],
            }

        response = run_knowledge_graph(
            question=question,
            user_team=team,
        )

        audit(action, team, "success")

        return response

    except Exception:
        audit(action, team, "error")
        raise


# --------------------------------------------------
# Start MCP server
# --------------------------------------------------

if __name__ == "__main__":
    mcp.run(transport="stdio")
