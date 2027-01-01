"""One job to update the twin: collect, show, learn, test and publish.

Double-click update_digital_twin.bat to start it. The live twin never runs this.
It answers only from the index file that this job makes.
"""

import json
import os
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
# The only files this job may publish.
MAY_PUBLISH = re.compile(
    re.escape(KNOWLEDGE)
    + r"/(sources\.json|external_cache\.json|index/(chunks\.json|metadata\.json|vectors\.npz)"
    r"|manual/.+\.(md|txt|json|srt|vtt))"
)
# AWS price list, Titan Text Embeddings V2 in us-east-2, read on 2026-12-31.
DOLLARS_PER_MILLION_TOKENS = 0.02
SECRET = re.compile(
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}"
    r"|\bglc_\w{20,}|\bsk-[\w-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)


class Stop(Exception):
    """A clear reason to end the job. Nothing is published."""


def run(*command: str) -> str:
    try:
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, encoding="utf-8"
        )
    except FileNotFoundError:
        raise Stop(f"The program '{command[0]}' is not installed.") from None
    if result.returncode:
        raise Stop(f"'{' '.join(command[:3])}' failed: {result.stderr.strip()[-400:]}")
    return result.stdout.strip()


def yes(question: str) -> bool:
    return input(f"\n{question} Type yes or no: ").strip().lower() in ("y", "yes")


def changed_files() -> list[str]:
    """Every changed or new file, except the ones Git ignores."""
    git = ("git", "-c", "core.quotepath=off")
    changed = run(*git, "diff", "--name-only", "--no-renames", "HEAD")
    new = run(*git, "ls-files", "--others", "--exclude-standard", "--full-name", ":/")
    return sorted({*changed.splitlines(), *new.splitlines()})


def prepare() -> bool:
    """Return True when the result can be published from main."""
    if other := [name for name in changed_files() if not MAY_PUBLISH.fullmatch(name)]:
        raise Stop(
            "These changed files do not belong to an update. Save them in Git or "
            "move them away first:\n  " + "\n  ".join(other)
        )
    if run("git", "branch", "--show-current") != "main":
        print("You are not on the main branch, so this run will not publish.")
        return False
    run("gh", "auth", "status")
    waiting = run(
        *("gh", "pr", "list", "--state", "open", "--json", "headRefName,url"),
        *("--jq", '.[] | select(.headRefName | startswith("knowledge/")) | .url'),
    )
    if waiting:
        raise Stop(f"An update is already waiting. Merge or close it first: {waiting}")
    before = run("git", "rev-parse", "HEAD")
    try:
        run("git", "pull", "--ff-only", "origin", "main")
    except Stop as error:
        raise Stop(
            "The newest version could not be downloaded. Your changed files may "
            f"clash with it, or the internet is down.\n{error}"
        ) from error
    if run("git", "rev-list", "origin/main..HEAD"):
        raise Stop("Your main branch has work that is not on GitHub yet.")
    if run("git", "rev-parse", "HEAD") != before:
        raise Stop("A newer version was downloaded. Please start again.")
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


def publish(files: list[str]) -> None:
    branch = f"knowledge/{datetime.now():%Y%m%d-%H%M%S}"
    run("git", "switch", "-c", branch)
    place = "on this computer"
    try:
        run("git", "reset", "--quiet")  # So deleted and renamed notes work too.
        run("git", "add", "--all", "--", *files)
        run("git", "commit", "-m", "Update the Digital Twin's knowledge", "--", *files)
        place = f"on the branch {branch}"
        run("git", "push", "-u", "origin", branch)
        link = run(
            *("gh", "pr", "create", "--base", "main", "--head", branch),
            *("--title", "Update the Digital Twin's knowledge"),
            *("--body", "Made by `update_digital_twin.bat`. Merge, then redeploy."),
        )
    except Stop as error:
        # Go back to main but keep every file as it is, edited notes included, so
        # the next run offers the same update again.
        run("git", "symbolic-ref", "HEAD", "refs/heads/main")
        run("git", "reset", "--quiet")
        raise Stop(f"{error}\nNot published. Your update is safe {place}.") from error
    run("git", "switch", "main")
    print(f"\nPull request: {link}\nMerge it, then update Wayhall on the server.")


def main() -> None:
    can_publish = prepare()

    print("\n1. Collect")
    failed = []
    docs = collect(json.loads(CONFIG_FILE.read_text(encoding="utf-8")), failed=failed)
    atomic_json(KNOWLEDGE_DIR / "source_preview.json", docs)
    if found := find_secrets(docs):
        raise Stop("This text looks like a password or key: " + ", ".join(found))

    print("\n2. Show")
    # Compare with the saved version in Git, so a run that stopped halfway or was
    # not published is offered again.
    old = json.loads(run("git", "show", f"HEAD:{KNOWLEDGE}/index/chunks.json"))
    embedder = BedrockEmbedder()
    if failed:
        print(f"\nCould not read now: {', '.join(failed)}. The last copy is used.")
        print("GitHub has an hourly limit, so try again in an hour.")
    if not show_changes(docs, old, embedder.config.identity()):
        if not failed:
            print("\nNothing changed. Your twin is up to date.")
        return
    print(f"Read the full text here: {KNOWLEDGE}/source_preview.json")
    if not yes("Teach this to your twin?"):
        print("Stopped. Your twin did not change.")
        return

    print("\n3. Learn")
    build_index(docs, INDEX_DIR, embedder=embedder)

    print("\n4. Test")
    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    passed = evaluate(cases)

    print("\n5. Publish")
    if not can_publish:
        print("Not published. The new files are in your current branch.")
        return
    files = changed_files()
    if other := [name for name in files if not MAY_PUBLISH.fullmatch(name)]:
        raise Stop("Unexpected changed files: " + ", ".join(other))
    print("These files become public on GitHub:\n  " + "\n  ".join(files))
    if yes(f"{passed} of {len(cases)} test questions passed. Open a pull request?"):
        publish(files)
    else:
        print("Not published. The new files stay on this computer.")


def sign_in_hint():
    profile = os.getenv("AWS_PROFILE") or "default"
    return (
        "If AWS refused, sign in with this command and start again:\n"
        f"  aws login --profile {profile}"
    )


if __name__ == "__main__":
    try:
        main()
    except (Stop, RuntimeError, ValueError, OSError) as error:
        # EmbeddingError and IndexError are RuntimeErrors with a readable text.
        print(f"\nStopped: {error}")
        if not isinstance(error, Stop):
            print(sign_in_hint())
        raise SystemExit(1) from None
