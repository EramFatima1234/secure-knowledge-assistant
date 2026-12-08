
import re
from pathlib import Path

import chromadb


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "documents"

HANDBOOK_DOC_ID = "all-employee-handbook"
TOP_K = 5

# The same eight handbook questions used in our evaluation.
# Each question has one or more acceptable subsection headings.

TEST_CASES = [
    {
        "question": "How many days can employees work from abroad each year, and how early must they request approval?",
        "expected_sections": ["5.3 Working from Another Location"],
    },
    {
        "question": "What is the home office stipend?",
        "expected_sections": ["5.4 Home Office Support"],
    },
    {
        "question": "How long is the Performance Improvement Plan period?",
        "expected_sections": [
            "6.6 Performance Improvement Plans",
            "24.8 Handling Underperformance",
        ],
    },
    {
        "question": "What percentage of tuition costs are reimbursed, and what is the annual limit?",
        "expected_sections": ["7.4 Tuition Support for Degrees"],
    },
    {
        "question": "How does the company match employee retirement contributions?",
        "expected_sections": ["8.3 Retirement Savings"],
    },
    {
        "question": "What is the standard laptop replacement cycle, and what is it for engineers and designers?",
        "expected_sections": ["9.2 Laptop Refresh"],
    },
    {
        "question": "What is the weekly on-call allowance?",
        "expected_sections": ["19.4 On-Call Allowance"],
    },
    {
        "question": "How much can employees claim annually for gym memberships under the wellness allowance?",
        "expected_sections": ["8.4 Wellness Allowance"],
    },
]


def normalize(value):
    """Normalize text for reliable heading comparisons."""
    return re.sub(r"\s+", " ", value).strip().casefold()


def find_handbook():
    """Find the current Employee Handbook using its document ID."""

    for file_path in DOCUMENTS_DIR.rglob("*.md"):
        content = file_path.read_text(encoding="utf-8")

        match = re.search(
            r"(?m)^doc_id:\s*['\"]?([^'\"\n]+)",
            content,
        )

        if match and match.group(1).strip() == HANDBOOK_DOC_ID:
            return file_path, content

    raise FileNotFoundError(
        f"Could not find document with doc_id: {HANDBOOK_DOC_ID}"
    )


def extract_frontmatter(content):
    """Extract title and document ID from YAML front matter."""

    match = re.match(
        r"\A---\s*\n(.*?)\n---\s*\n",
        content,
        flags=re.DOTALL,
    )

    if not match:
        raise ValueError("Handbook YAML front matter was not found")

    frontmatter = match.group(1)

    def get_value(key):
        value_match = re.search(
            rf"(?m)^{re.escape(key)}:\s*['\"]?([^'\"\n]+)",
            frontmatter,
        )
        return value_match.group(1).strip() if value_match else ""

    return {
        "title": get_value("title"),
        "doc_id": get_value("doc_id"),
        "team": get_value("team"),
        "version": get_value("version"),
        "date": get_value("date"),
    }, content[match.end():]


def create_chapter_chunks(markdown, metadata):
    """
    Strategy A:
    One chunk for each ## chapter.
    The chunk contains all its ### subsections.
    """

    lines = markdown.splitlines()
    chunks = []

    chapter_indexes = [
        index
        for index, line in enumerate(lines)
        if re.match(r"^##\s+[^#]", line)
    ]

    for position, start in enumerate(chapter_indexes):

        end = (
            chapter_indexes[position + 1]
            if position + 1 < len(chapter_indexes)
            else len(lines)
        )

        section = lines[start].replace("##", "", 1).strip()
        chunk_content = "\n".join(lines[start:end]).strip()

        if not chunk_content:
            continue

        chunks.append({
            **metadata,
            "section": section,
            "parent_section": section,
            "content": chunk_content,
            "chunk_type": "chapter",
        })

    return chunks


def create_subsection_chunks(markdown, metadata):
    """
    Strategy B:
    One chunk for each ### subsection.
    Each chunk retains its parent ## chapter.
    """

    lines = markdown.splitlines()
    chunks = []

    current_chapter = None
    subsection_start = None

    def save_subsection(end_index):
        nonlocal subsection_start

        if subsection_start is None:
            return

        section = lines[subsection_start].replace(
            "###", "", 1
        ).strip()

        chunk_content = "\n".join(
            lines[subsection_start:end_index]
        ).strip()

        if chunk_content:
            chunks.append({
                **metadata,
                "section": section,
                "parent_section": current_chapter or "",
                "content": chunk_content,
                "chunk_type": "subsection",
            })

    for index, line in enumerate(lines):

        # A new chapter ends the previous subsection.
        if re.match(r"^##\s+[^#]", line):

            save_subsection(index)
            subsection_start = None

            current_chapter = line.replace("##", "", 1).strip()

        # A new subsection ends the previous subsection.
        elif re.match(r"^###\s+[^#]", line):

            save_subsection(index)
            subsection_start = index

    save_subsection(len(lines))

    return chunks


def build_collection(client, collection_name, chunks):
    """Create a temporary ChromaDB collection and index chunks."""

    collection = client.create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    collection.add(
        ids=[
            f"{collection_name}_{index}"
            for index in range(len(chunks))
        ],
        documents=[chunk["content"] for chunk in chunks],
        metadatas=[
            {
                "title": chunk["title"],
                "doc_id": chunk["doc_id"],
                "team": chunk["team"],
                "version": chunk["version"],
                "source": chunk["source"],
                "section": chunk["section"],
                "parent_section": chunk["parent_section"],
            }
            for chunk in chunks
        ],
    )

    return collection


def evaluate_strategy(collection, strategy_name):
    """Evaluate retrieval and citation performance."""

    hit_count = 0
    exact_citation_count = 0
    top1_citation_count = 0

    print(f"\n{'=' * 70}")
    print(f"STRATEGY: {strategy_name}")
    print("=" * 70)

    for index, test in enumerate(TEST_CASES, start=1):

        result = collection.query(
            query_texts=[test["question"]],
            n_results=min(TOP_K, collection.count()),
        )

        retrieved_documents = result["documents"][0]
        retrieved_metadata = result["metadatas"][0]

        expected_sections = {
            normalize(section)
            for section in test["expected_sections"]
        }

        # Hit@5:
        # Did any of the top five chunks contain the expected
        # subsection heading in its content?
        hit = any(
            any(
                normalize(expected) in normalize(document)
                for expected in test["expected_sections"]
            )
            for document in retrieved_documents
        )

        # Exact citation@5:
        # Did any of the top five chunks have the exact expected
        # subsection as its section metadata?
        exact_citation = any(
            normalize(metadata.get("section", "")) in expected_sections
            for metadata in retrieved_metadata
        )

        # Top-1 citation:
        # Was the first result the expected subsection?
        top1_citation = (
            normalize(retrieved_metadata[0].get("section", ""))
            in expected_sections
        )

        if hit:
            hit_count += 1

        if exact_citation:
            exact_citation_count += 1

        if top1_citation:
            top1_citation_count += 1

        print(f"\nQuestion {index}: {test['question']}")
        print(f"Expected subsection: {test['expected_sections']}")
        print(f"Hit@5: {'PASS' if hit else 'FAIL'}")
        print(
            f"Exact subsection citation@5: "
            f"{'PASS' if exact_citation else 'FAIL'}"
        )
        print(
            f"Top-1 exact citation: "
            f"{'PASS' if top1_citation else 'FAIL'}"
        )

        print("Retrieved sections:")

        for rank, metadata in enumerate(retrieved_metadata, start=1):
            print(
                f"  {rank}. {metadata.get('section')} "
                f"(Chapter: {metadata.get('parent_section')})"
            )

    total = len(TEST_CASES)

    return {
        "strategy": strategy_name,
        "chunks": collection.count(),
        "hit_at_5": hit_count,
        "hit_rate": hit_count / total * 100,
        "exact_citations": exact_citation_count,
        "citation_rate": exact_citation_count / total * 100,
        "top1_citations": top1_citation_count,
        "top1_rate": top1_citation_count / total * 100,
    }


def main():

    print("\nEMPLOYEE HANDBOOK CHUNKING EXPERIMENT")
    print("=" * 70)

    handbook_path, raw_content = find_handbook()

    metadata, markdown = extract_frontmatter(raw_content)

    metadata["source"] = handbook_path.name

    print(f"Handbook: {metadata['title']}")
    print(f"Document ID: {metadata['doc_id']}")
    print(f"File: {handbook_path}")
    print(f"Version: {metadata['version']}")

    # Create both chunking strategies.
    chapter_chunks = create_chapter_chunks(markdown, metadata)
    subsection_chunks = create_subsection_chunks(markdown, metadata)

    print("\nCHUNK COUNTS")
    print("-" * 70)
    print(f"Chapter-level chunks (##): {len(chapter_chunks)}")
    print(f"Subsection-level chunks (###): {len(subsection_chunks)}")

    if not chapter_chunks or not subsection_chunks:
        raise RuntimeError(
            "One of the chunking strategies produced no chunks. "
            "Check the handbook heading format."
        )

    # EphemeralClient keeps this experiment separate from the
    # existing persistent production ChromaDB database.
    client = chromadb.EphemeralClient()

    chapter_collection = build_collection(
        client,
        "handbook_chapter_experiment",
        chapter_chunks,
    )

    subsection_collection = build_collection(
        client,
        "handbook_subsection_experiment",
        subsection_chunks,
    )

    chapter_results = evaluate_strategy(
        chapter_collection,
        "CHAPTER-LEVEL CHUNKING (##)",
    )

    subsection_results = evaluate_strategy(
        subsection_collection,
        "SUBSECTION-LEVEL CHUNKING (###)",
    )

    # Final comparison.
    print("\n\nFINAL CHUNKING COMPARISON")
    print("=" * 70)

    print(
        f"{'Metric':<30}"
        f"{'Chapter ##':>18}"
        f"{'Subsection ###':>20}"
    )

    print("-" * 70)

    print(
        f"{'Total chunks':<30}"
        f"{chapter_results['chunks']:>18}"
        f"{subsection_results['chunks']:>20}"
    )

    print(
        f"{'Hit Rate@5':<30}"
        f"{chapter_results['hit_rate']:>17.2f}%"
        f"{subsection_results['hit_rate']:>19.2f}%"
    )

    print(
        f"{'Exact citation@5':<30}"
        f"{chapter_results['citation_rate']:>17.2f}%"
        f"{subsection_results['citation_rate']:>19.2f}%"
    )

    print(
        f"{'Top-1 exact citation':<30}"
        f"{chapter_results['top1_rate']:>17.2f}%"
        f"{subsection_results['top1_rate']:>19.2f}%"
    )

    print("=" * 70)

    print("\nEXPERIMENT COMPLETE")
    print("The existing production ChromaDB collection was not modified.")


if __name__ == "__main__":
    main()
