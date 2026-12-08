from search_knowledge import search_knowledge
from answer_generator import generate_answer


test_cases = [
    {
        "team": "hr",
        "question": "What is the salary range for Band C?"
    },
    {
        "team": "general",
        "question": "What is the CEO salary?"
    },
    {
        "team": "general",
        "question": "Does the Company offer stock options?"
    },
    {
        "team": "finance",
        "question": "What is the salary range for Band C?"
    }
]


for test in test_cases:
    team = test["team"]
    question = test["question"]

    print("\n" + "=" * 60)
    print("TEAM:", team)
    print("QUESTION:", question)

    # Retrieve only documents allowed for this team
    documents = search_knowledge(question, team)

    # Generate an answer from retrieved documents
    answer = generate_answer(question, documents)

    print("\nAI ANSWER:")
    print(answer)

    print("=" * 60)
