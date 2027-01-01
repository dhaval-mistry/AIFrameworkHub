"""Live retrieval evaluation. Each question makes a billable Titan request."""

import argparse
import json
from pathlib import Path

from projects.digital_twin.rag.chat import retrieval_question
from projects.digital_twin.rag.vectors import LocalVectors


# A file inside an expected repository counts too: its title is the repository's
# title, a space and the path.
def expected_source(found: str, expected: str) -> bool:
    found, expected = found.casefold(), expected.casefold()
    return found == expected or (
        expected.startswith("github: ") and found.startswith(expected + " ")
    )


# Run labeled questions against live retrieval and report whether an expected
# source title appears among the top matches; this evaluates retrieval, not prose.
def evaluate(cases) -> int:
    library = LocalVectors()
    passed = 0
    for case in cases:
        hits = library.search(
            retrieval_question(case["question"], case.get("history", []))
        )
        ok = any(
            expected_source(hit["title"], title)
            for hit in hits
            for title in case["expected_titles"]
        )
        passed += int(ok)
        print(f"{'PASS' if ok else 'REVIEW'}: {case['question']}")
        print("  Retrieved: " + ", ".join(h["title"] for h in hits))
    print(
        f"{passed}/{len(cases)} questions retrieved an expected title in the top results."
    )
    print(
        "This checks source retrieval only. Review factual answer quality separately."
    )
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "cases", type=Path, help="JSON list of questions and expected source titles"
    )
    cases = json.loads(parser.parse_args().cases.read_text(encoding="utf-8"))
    raise SystemExit(0 if evaluate(cases) == len(cases) else 1)


if __name__ == "__main__":
    main()
