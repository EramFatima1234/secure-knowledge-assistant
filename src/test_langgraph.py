
from src.langgraph_agent import ask_knowledge_graph


def run_test(label, question, team, expected_answer=None):
    print("\n" + "=" * 60)
    print(label)
    print("=" * 60)

    response = ask_knowledge_graph(
        question=question,
        user_team=team
    )

    print("Team:", response["user_team"])
    print("Question:", response["question"])
    print("Answer:", response["answer"])
    print("Sources:")

    for source in response["sources"]:
        print(
            f"- {source['title']} | "
            f"{source['section']} | "
            f"{source['source']}"
        )

    if expected_answer:
        if expected_answer.lower() in response["answer"].lower():
            print("TEST RESULT: PASS")
        else:
            print("TEST RESULT: CHECK ANSWER")
    else:
        if response["answer"] == "I don't know.":
            print("TEST RESULT: PASS")
        else:
            print("TEST RESULT: CHECK ANSWER")


def main():

    # HR can access HR documents.
    run_test(
        label="TEST 1: HR salary access",
        question="What is the salary range for Band C?",
        team="hr",
        expected_answer="90,000"
    )

    # Finance cannot access HR salary documents.
    run_test(
        label="TEST 2: Finance restricted salary access",
        question="What is the salary range for Band C?",
        team="finance"
    )

    # General cannot access HR salary documents.
    run_test(
        label="TEST 3: General restricted salary access",
        question="What is the salary range for Band C?",
        team="general"
    )

    # General can access shared documents.
    run_test(
        label="TEST 4: General shared document access",
        question="What is the minimum password length required?",
        team="general",
        expected_answer="14"
    )


if __name__ == "__main__":
    main()
