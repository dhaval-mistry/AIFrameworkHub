"""One job to update the twin: collect, show, learn, test and publish.

Double-click update_digital_twin.bat to start it. The live twin never runs this.
It answers only from the index file that this job makes.
"""

import json
import re
import subprocess
from datetime import datetime

from projects.digital_twin.evaluate_retrieval import evaluate
from projects.digital_twin.rag.embeddings import BedrockEmbedder
from projects.digital_twin.rag.settings import (
    CACHE_DIR,
    CONFIG_FILE,
    INDEX_DIR,
    KNOWLEDGE_DIR,
    PROJECT_ROOT,
)
from projects.digital_twin.rag.vectors import (
    atomic_json,
    build_index,
    cache_key,
    embedding_text,
    make_chunks,
)
from projects.digital_twin.refresh_knowledge import collect

QUESTIONS = PROJECT_ROOT / "evaluation" / "questions.json"
KNOWLEDGE = "projects/digital_twin/knowledge"
# AWS price list, Titan Text Embeddings V2 in us-east-2, read on 2026-12-31.
DOLLARS_PER_MILLION_TOKENS = 0.02
SECRET = re.compile(
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}"
    r"|\bglc_\w{20,}|\bsk-[\w-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)


class Stop(Exception):
    """A clear reason to end the job. Nothing is published."""


def run(*command: str) -> str:
    result = subprocess.run(
        command, check=False, capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode:
        raise Stop(f"'{' '.join(command[:3])}' failed: {result.stderr.strip()[-400:]}")
    return result.stdout.strip()


def yes(question: str) -> bool:
    return input(f"\n{question} Type yes or no: ").strip().lower() in ("y", "yes")


def prepare() -> bool:
    """Return True when the result can be published from main."""
    outside = [
        line
        for line in run("git", "status", "--porcelain").splitlines()
        if KNOWLEDGE not in line
    ]
    if outside:
        raise Stop("Other files have unsaved changes:\n" + "\n".join(outside))
    if run("git", "branch", "--show-current") != "main":
        print("You are not on the main branch, so this run will not publish.")
        return False
    run("git", "pull", "--ff-only")
    return True


def find_secrets(docs: list[dict]) -> list[str]:
    return sorted({doc["title"] for doc in docs if SECRET.search(doc["text"])})


def show_changes(docs: list[dict], old: list[dict], identity: dict) -> int:
    """Print what is new or gone and the cost. Return how many passages changed."""
    new = make_chunks(docs)
    before, after = {c["id"] for c in old}, {c["id"] for c in new}
    changed = sorted({c["title"] for c in new if c["id"] not in before})
    gone = sorted({c["title"] for c in old} - {c["title"] for c in new})
    for name, titles in (("New or changed", changed), ("Removed", gone)):
        print(f"\n{name}: {len(titles)}")
        for title in titles:
            print(f"  - {title}")
    texts = [embedding_text(c) for c in new]
    paid = [
        text
        for text in texts
        if not (CACHE_DIR / f"{cache_key(text, identity)}.json").exists()
    ]
    tokens = sum(map(len, paid)) / 3  # A careful guess: 3 letters for each token.
    cost = tokens / 1_000_000 * DOLLARS_PER_MILLION_TOKENS
    print(f"\n{len(new)} passages in total, {len(paid)} to send to AWS.")
    print(f"Expected AWS cost: less than ${max(0.01, round(cost + 0.005, 2)):.2f}")
    return len(before ^ after)


def publish() -> None:
    branch = f"knowledge/{datetime.now():%Y%m%d-%H%M%S}"
    run("git", "switch", "-c", branch)
    try:
        run("git", "add", KNOWLEDGE)
        run("git", "commit", "-m", "Update the Digital Twin's knowledge")
        run("git", "push", "-u", "origin", branch)
        link = run(
            *("gh", "pr", "create", "--base", "main", "--head", branch),
            *("--title", "Update the Digital Twin's knowledge"),
            *("--body", "Made by `update_digital_twin.bat`. Merge, then redeploy."),
        )
    except Stop as error:
        raise Stop(f"{error}\nYour update is safe on the branch {branch}.") from error
    run("git", "switch", "main")
    print(f"\nPull request: {link}\nMerge it, then update Wayhall on the server.")


def main() -> None:
    can_publish = prepare()

    print("\n1. Collect")
    docs = collect(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    atomic_json(KNOWLEDGE_DIR / "source_preview.json", docs)
    if found := find_secrets(docs):
        raise Stop("This text looks like a password or key: " + ", ".join(found))

    print("\n2. Show")
    # Compare with the saved version in Git, so a run that stopped halfway or was
    # not published is offered again.
    old = json.loads(run("git", "show", f"HEAD:{KNOWLEDGE}/index/chunks.json"))
    embedder = BedrockEmbedder()
    if not show_changes(docs, old, embedder.config.identity()):
        print("\nNothing changed. Your twin is up to date.")
        return
    print(f"Read the full text here: {KNOWLEDGE}/source_preview.json")
    if not yes("Teach this to your twin?"):
        print("Stopped. Your twin did not change.")
        return

    print("\n3. Learn")
    build_index(docs, INDEX_DIR, embedder=embedder)

    print("\n4. Test")
    evaluate(json.loads(QUESTIONS.read_text(encoding="utf-8")))

    print("\n5. Publish")
    if not can_publish:
        print("Not published. The new files are in your current branch.")
    elif yes("Open a pull request with this update?"):
        publish()
    else:
        print("Not published. The new files stay on this computer.")


if __name__ == "__main__":
    try:
        main()
    except (Stop, RuntimeError, ValueError, OSError) as error:
        # EmbeddingError and IndexError are RuntimeErrors with a readable text.
        print(f"\nStopped: {error}")
        if not isinstance(error, Stop):
            print("If AWS refused, sign in with 'aws login' and start again.")
        raise SystemExit(1) from None
