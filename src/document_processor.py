
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_FOLDER = PROJECT_ROOT / "documents" / "company"
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed_sections.json"


def extract_front_matter(content):
    """Extract YAML-style metadata from the beginning of a Markdown file."""

    lines = content.splitlines()
    metadata = {}

    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing YAML front matter")

    end_index = None

    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end_index = index
            break

    if end_index is None:
        raise ValueError("Front matter closing delimiter not found")

    for line in lines[1:end_index]:
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")

    body = "\n".join(lines[end_index + 1:])

    return metadata, body


def version_key(version):
    """Convert a version such as 2.1 into a sortable tuple."""

    numbers = re.findall(r"\d+", str(version or "0"))
    return tuple(int(number) for number in numbers) or (0,)


def select_current_documents(document_paths):
    """Keep only the latest current version for each document ID."""

    grouped_documents = {}

    for path in document_paths:
        content = path.read_text(encoding="utf-8")
        metadata, body = extract_front_matter(content)

        doc_id = metadata.get("doc_id")

        if not doc_id:
            raise ValueError(f"Missing doc_id in {path.name}")

        grouped_documents.setdefault(doc_id, []).append({
            "path": path,
            "metadata": metadata,
            "body": body
        })

    selected_documents = []

    for doc_id, versions in grouped_documents.items():

        current_versions = [
            item for item in versions
            if item["metadata"].get("status", "").lower() == "current"
        ]

        candidates = current_versions if current_versions else versions

        latest = max(
            candidates,
            key=lambda item: version_key(item["metadata"].get("version"))
        )

        selected_documents.append(latest)

        print(
            f"Selected: {latest['path'].name} "
            f"| Version: {latest['metadata'].get('version', 'unknown')}"
        )

    return selected_documents


def split_into_sections(document):
    """Split Markdown by chapters and numbered subsections."""

    lines = document["body"].splitlines()
    metadata = document["metadata"]
    source = document["path"].name

    sections = []

    parent_section = None
    current_section = None
    current_content = []

    def save_section():
        if current_section is None:
            return

        content = "\n".join(current_content).strip()

        if not content:
            return

        sections.append({
            "title": metadata.get("title", ""),
            "doc_id": metadata["doc_id"],
            "team": metadata.get("team", ""),
            "date": metadata.get("date", ""),
            "version": metadata.get("version", ""),
            "status": metadata.get("status", ""),
            "source": source,
            "parent_section": parent_section,
            "section": current_section,
            "content": content
        })

    for line in lines:

        if line.startswith("## ") and not line.startswith("### "):
            save_section()

            parent_section = line[3:].strip()
            current_section = parent_section
            current_content = []

        elif line.startswith("### "):
            save_section()

            current_section = line[4:].strip()
            current_content = []

        elif current_section is not None:
            current_content.append(line)

    save_section()

    return sections


def main():
    if not DOCUMENTS_FOLDER.exists():
        raise FileNotFoundError(
            f"Documents folder not found: {DOCUMENTS_FOLDER}"
        )

    document_paths = sorted(DOCUMENTS_FOLDER.glob("*.md"))

    print(f"Markdown files discovered: {len(document_paths)}")

    selected_documents = select_current_documents(document_paths)

    all_sections = []

    for document in selected_documents:
        sections = split_into_sections(document)
        all_sections.extend(sections)

        print(
            f"Processed: {document['path'].name} "
            f"| Sections: {len(sections)}"
        )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT_FILE.write_text(
        json.dumps(all_sections, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\n================================")
    print("DOCUMENT PROCESSING COMPLETED")
    print("================================")
    print(f"Documents selected: {len(selected_documents)}")
    print(f"Total indexed sections: {len(all_sections)}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
