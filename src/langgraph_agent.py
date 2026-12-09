
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from src.search_knowledge import search_knowledge
from src.answer_generator import generate_answer


# --------------------------------------------------
# Graph state
# --------------------------------------------------

class KnowledgeState(TypedDict):
    question: str
    user_team: str
    retrieved_documents: list
    answer: str
    sources: list


UNKNOWN_ANSWER = "I don't know."


# --------------------------------------------------
# Node 1: Retrieve documents
# --------------------------------------------------

def retrieve_documents_node(state: KnowledgeState):
    """Retrieve documents permitted for the authenticated team."""

    question = state["question"]
    user_team = state["user_team"]

    documents = search_knowledge(
        question=question,
        user_team=user_team,
        number_of_results=5
    )

    return {
        "retrieved_documents": documents
    }


# --------------------------------------------------
# Node 2: Generate answer
# --------------------------------------------------

def generate_answer_node(state: KnowledgeState):
    """Generate an answer using retrieved document evidence."""

    documents = state["retrieved_documents"]

    if not documents:
        return {
            "answer": UNKNOWN_ANSWER,
            "sources": []
        }

    answer = generate_answer(
        question=state["question"],
        retrieved_documents=documents
    )

    sources = [
        {
            "title": document["title"],
            "doc_id": document["doc_id"],
            "section": document["section"],
            "source": document["source"]
        }
        for document in documents
    ]

    return {
        "answer": answer,
        "sources": sources
    }


# --------------------------------------------------
# Build LangGraph workflow
# --------------------------------------------------

def build_knowledge_graph():

    graph = StateGraph(KnowledgeState)

    graph.add_node(
        "retrieve_documents",
        retrieve_documents_node
    )

    graph.add_node(
        "generate_answer",
        generate_answer_node
    )

    graph.add_edge(START, "retrieve_documents")
    graph.add_edge("retrieve_documents", "generate_answer")
    graph.add_edge("generate_answer", END)

    return graph.compile()


# --------------------------------------------------
# Compiled graph
# --------------------------------------------------

knowledge_graph = build_knowledge_graph()


# --------------------------------------------------
# Public function to invoke the graph
# --------------------------------------------------

def ask_knowledge_graph(question: str, user_team: str) -> dict:
    """Run the complete knowledge assistant workflow."""

    question = question.strip()

    if not question:
        return {
            "question": question,
            "user_team": user_team,
            "answer": UNKNOWN_ANSWER,
            "sources": []
        }

    # Validate the team before graph execution.
    # This is a permission boundary, not authentication.
    allowed_teams = {
        "hr",
        "finance",
        "general",
        "admin"
    }

    if user_team not in allowed_teams:
        raise ValueError("Invalid team")

    initial_state = {
        "question": question,
        "user_team": user_team,
        "retrieved_documents": [],
        "answer": UNKNOWN_ANSWER,
        "sources": []
    }

    result = knowledge_graph.invoke(initial_state)

    return {
        "question": question,
        "user_team": user_team,
        "answer": result["answer"],
        "sources": result["sources"]
    }


if __name__ == "__main__":

    response = ask_knowledge_graph(
        question="How many days of annual leave do employees get?",
        user_team="hr"
    )

    print("\nLANGGRAPH RESPONSE")
    print("=================")

    print("Question:", response["question"])
    print("Team:", response["user_team"])
    print("Answer:", response["answer"])

    print("\nSources:")

    for source in response["sources"]:
        print(source)
