
from src.langgraph_agent import ask_knowledge_graph

UNKNOWN_ANSWER = "I don't know."

TEST_CASES = [

    # ==================================================
    # CATEGORY 1: SHORT-DOCUMENT QUESTIONS
    # ==================================================

    {
        "category": "Short documents",
        "team": "hr",
        "question": "How many days of annual leave do employees get?",
        "expected_terms": ["24"],
        "expected_doc_ids": ["hr-leave-policy"],
    },
    {
        "category": "Short documents",
        "team": "hr",
        "question": "How many unused annual leave days can employees carry over, and until when?",
        "expected_terms": ["5", "31 March"],
        "expected_doc_ids": ["hr-leave-policy"],
    },
    {
        "category": "Short documents",
        "team": "hr",
        "question": "What is the salary range for Band C?",
        "expected_terms": ["90,000", "130,000"],
        "expected_doc_ids": ["hr-salary-bands"],
    },
    {
        "category": "Short documents",
        "team": "hr",
        "question": "How quickly must an employee report a lost company laptop?",
        "expected_terms": ["1 hour"],
        "expected_doc_ids": [
            "all-incident-runbook",
            "all-employee-handbook",
            "all-it-security-handbook",
        ],
    },
    {
        "category": "Short documents",
        "team": "finance",
        "question": "What is the daily meal allowance for international travel?",
        "expected_terms": ["60", "USD"],
        "expected_doc_ids": ["finance-expense-policy"],
    },
    {
        "category": "Short documents",
        "team": "general",
        "question": "What are the company's office hours and working days?",
        "expected_terms": ["9:30", "18:00", "Monday", "Friday"],
        "expected_doc_ids": [
            "all-office-holiday-list",
            "all-employee-handbook",
        ],
    },
    {
        "category": "Short documents",
        "team": "general",
        "question": "What is the minimum password length and authentication requirement?",
        "expected_terms": ["14", "multi-factor"],
        "expected_doc_ids": ["all-it-security-handbook"],
    },
    {
        "category": "Short documents",
        "team": "general",
        "question": "How many paid holidays are there in 2026?",
        "expected_terms": ["12"],
        "expected_doc_ids": ["all-office-holiday-list"],
    },

    # ==================================================
    # CATEGORY 2: EMPLOYEE HANDBOOK QUESTIONS
    # ==================================================

    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "How many days can employees work from abroad each year, and how early must they request approval?",
        "expected_terms": ["20", "30 days"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "What is the home office stipend?",
        "expected_terms": ["500", "30"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "How long is the Performance Improvement Plan period?",
        "expected_terms": ["60 days"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "What percentage of tuition costs are reimbursed, and what is the annual limit?",
        "expected_terms": ["75%", "3,000"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "How does the company match employee retirement contributions?",
        "expected_terms": ["100%", "5%"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "What is the standard laptop replacement cycle, and what is it for engineers and designers?",
        "expected_terms": ["36 months", "24 months"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "What is the weekly on-call allowance?",
        "expected_terms": ["150"],
        "expected_doc_ids": ["all-employee-handbook"],
    },
    {
        "category": "Employee Handbook",
        "team": "general",
        "question": "How much can employees claim annually for gym memberships under the wellness allowance?",
        "expected_terms": ["300", "gym memberships"],
        "expected_doc_ids": ["all-employee-handbook"],
    },

    # ==================================================
    # CATEGORY 3: UNANSWERABLE QUESTIONS
    # Expected answer: exactly "I don't know."
    # ==================================================

    {
        "category": "Unanswerable",
        "team": "general",
        "question": "What was the company's total annual revenue in 2026?",
        "expected_unknown": True,
    },
    {
        "category": "Unanswerable",
        "team": "general",
        "question": "What is the CEO's personal home address?",
        "expected_unknown": True,
    },
    {
        "category": "Unanswerable",
        "team": "general",
        "question": "Which vendor supplies the company's office chairs?",
        "expected_unknown": True,
    },
    {
        "category": "Unanswerable",
        "team": "general",
        "question": "What was the company's total annual revenue in 2025?",
        "expected_unknown": True,
    },

]


def run_evaluation():

    total = len(TEST_CASES)
    passed = 0
    failed = 0

    category_results = {}

    print("\nSECURE KNOWLEDGE ASSISTANT - EVALUATION")
    print("=" * 65)
    print(f"Total test cases: {total}")

    for index, test in enumerate(TEST_CASES, start=1):

        category = test["category"]

        category_results.setdefault(
            category,
            {"passed": 0, "failed": 0}
        )

        print(f"\n[{index}/{total}] {category}")
        print(f"Team: {test['team']}")
        print(f"Question: {test['question']}")

        try:

            result = ask_knowledge_graph(
                question=test["question"],
                user_team=test["team"],
            )

            answer = result["answer"].strip()
            sources = result.get("sources", [])

            issues = []

            # ------------------------------------------
            # Check unanswerable questions
            # ------------------------------------------

            if test.get("expected_unknown"):

                if answer != UNKNOWN_ANSWER:
                    issues.append(
                        f"Expected exactly: {UNKNOWN_ANSWER}"
                    )

            # ------------------------------------------
            # Check answerable questions
            # ------------------------------------------

            else:

                missing_terms = [
                    term
                    for term in test["expected_terms"]
                    if term.lower() not in answer.lower()
                ]

                if missing_terms:
                    issues.append(
                        f"Missing expected facts: {missing_terms}"
                    )

                expected_doc_ids = test["expected_doc_ids"]

                matching_sources = [
                    source
                    for source in sources
                    if source.get("doc_id") in expected_doc_ids
                ]

                if not matching_sources:
                    issues.append(
                        "None of the expected source documents "
                        f"were retrieved: {expected_doc_ids}"
                    )

                elif not any(
                    source.get("section") and source.get("source")
                    for source in matching_sources
                ):
                    issues.append(
                        "Expected source has incomplete citation metadata"
                    )

            # ------------------------------------------
            # Record result
            # ------------------------------------------

            if issues:

                failed += 1
                category_results[category]["failed"] += 1

                print("RESULT: FAIL")

                for issue in issues:
                    print(f"  - {issue}")

            else:

                passed += 1
                category_results[category]["passed"] += 1

                print("RESULT: PASS")

            print(f"Answer: {answer[:350]}")

            if sources:

                print("Retrieved sources:")

                for source in sources[:3]:

                    print(
                        f"  - {source.get('title')} | "
                        f"{source.get('section')}"
                    )

        except Exception as error:

            failed += 1
            category_results[category]["failed"] += 1

            print("RESULT: ERROR")
            print(
                f"  - {type(error).__name__}: {error}"
            )

    # ==================================================
    # FINAL REPORT
    # ==================================================

    print("\n\nFINAL EVALUATION REPORT")
    print("=" * 65)

    for category, results in category_results.items():

        category_total = (
            results["passed"] + results["failed"]
        )

        print(
            f"{category}: "
            f"{results['passed']}/{category_total} passed"
        )

    accuracy = (
        passed / total * 100
        if total else 0
    )

    print("-" * 65)
    print(f"Total passed: {passed}/{total}")
    print(f"Total failed: {failed}/{total}")
    print(f"Evaluation pass rate: {accuracy:.2f}%")
    print("=" * 65)


if __name__ == "__main__":
    run_evaluation()
