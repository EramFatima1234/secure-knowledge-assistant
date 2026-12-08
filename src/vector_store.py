
import json
import hashlib
from pathlib import Path

import chromadb


# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "data" / "chroma_db"
JSON_PATH = PROJECT_ROOT / "data" / "processed_sections.json"

COLLECTION_NAME = "company_knowledge"


def create_vector_store():

    # Check that processed data exists
    if not JSON_PATH.exists():
        raise FileNotFoundError(
            f"Processed sections not found: {JSON_PATH}"
        )

    # Read processed sections
    with JSON_PATH.open("r", encoding="utf-8") as file:
        sections = json.load(file)

    if not sections:
        raise ValueError("No sections found to index.")

    # Connect to ChromaDB
    client = chromadb.PersistentClient(
        path=str(DATABASE_PATH)
    )

    # Rebuild the collection to remove old sample data
    try:
        client.delete_collection(name=COLLECTION_NAME)
        print("Existing collection deleted.")
    except Exception:
        print("No existing collection to delete.")

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "Company knowledge by team and section"}
    )

    ids = []
    documents = []
    metadatas = []

    for section in sections:

        # Build a stable ID from the document and section
        unique_text = (
            f"{section['doc_id']}-"
            f"{section['source']}-"
            f"{section['section']}"
        )

        section_id = hashlib.sha256(
            unique_text.encode("utf-8")
        ).hexdigest()

        ids.append(section_id)

        # Text used for semantic search
        documents.append(section["content"])

        # Metadata used for access control and citations
        metadatas.append({
            "title": section["title"],
            "doc_id": section["doc_id"],
            "team": section["team"],
            "date": section["date"],
            "version": section["version"],
            "status": section["status"],
            "source": section["source"],
            "parent_section": section["parent_section"],
            "section": section["section"]
        })

    # Add all sections to ChromaDB
    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas
    )

    print("\n================================")
    print("VECTOR STORE CREATED")
    print("================================")
    print("Collection:", collection.name)
    print("Total sections indexed:", collection.count())

    # Show team distribution
    from collections import Counter

    team_counts = Counter(
        metadata["team"] for metadata in metadatas
    )

    print("\nSections by team:")

    for team, count in team_counts.items():
        print(f"{team}: {count}")


if __name__ == "__main__":
    create_vector_store()
