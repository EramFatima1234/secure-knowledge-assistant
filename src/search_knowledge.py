
import chromadb
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

client = chromadb.PersistentClient(
    path=str(PROJECT_ROOT / "data" / "chroma_db")
)

collection = client.get_collection(
    name="company_knowledge"
)


def get_allowed_teams(user_team):
    """Return the document teams accessible to the authenticated team."""

    allowed_teams = {
        "hr": ["hr", "all"],
        "finance": ["finance", "all"],
        "general": ["all"],
        "admin": ["hr", "finance", "all"]
    }

    team = user_team.lower()

    if team not in allowed_teams:
        raise ValueError("Invalid team")

    return allowed_teams[team]


def search_knowledge(question, user_team, number_of_results=5):

    allowed_teams = get_allowed_teams(user_team)

    results = collection.query(
        query_texts=[question],
        n_results=number_of_results,
        where={
            "team": {"$in": allowed_teams}
        }
    )

    documents = []

    for i, document in enumerate(results["documents"][0]):

        metadata = results["metadatas"][0][i]
        distance = results["distances"][0][i]

        documents.append({
            "title": metadata["title"],
            "doc_id": metadata["doc_id"],
            "team": metadata["team"],
            "version": metadata["version"],
            "source": metadata["source"],
            "parent_section": metadata["parent_section"],
            "section": metadata["section"],
            "content": document,
            "distance": distance
        })

    return documents


if __name__ == "__main__":

    user_team = "hr"
    question = "How many days of annual leave do employees get?"

    results = search_knowledge(question, user_team)

    print("\nQuestion:", question)
    print("Authenticated team:", user_team)

    print("\nRelevant information:")

    if not results:
        print("I don't know.")

    for result in results:

        print("\n----------------------------")
        print("DOCUMENT:", result["title"])
        print("DOCUMENT ID:", result["doc_id"])
        print("TEAM:", result["team"])
        print("VERSION:", result["version"])
        print("CHAPTER:", result["parent_section"])
        print("SECTION:", result["section"])
        print("DISTANCE:", round(result["distance"], 4))
        print("CONTENT:", result["content"])
