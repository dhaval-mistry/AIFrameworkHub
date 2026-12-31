"""Offline tests: fake model, fake embeddings, no AWS and no real email."""

import json
import os
from types import SimpleNamespace

# Set before Gradio is imported, so it sends no usage data.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
import numpy as np
import pytest
import requests
from botocore.exceptions import BotoCoreError

from portal.room import ROOM_CSS
from projects.digital_twin import chat_service, refresh_knowledge, tools, update_twin
from projects.digital_twin.evaluate_retrieval import expected_source
from projects.digital_twin.rag import chat as rag_chat
from projects.digital_twin.rag import sources
from projects.digital_twin.rag.embeddings import EmbeddingConfig
from projects.digital_twin.rag.vectors import LocalVectors, build_index
from projects.digital_twin.ui import CSS, build_page


class FakeEmbedder:
    """Turns text into a vector by counting letters: similar text, close vector."""

    config = EmbeddingConfig(dimensions=256)

    def embed(self, text):
        vector = np.zeros(256, dtype=np.float32)
        for char in text.lower():
            vector[ord(char) % 256] += 1
        return vector


def reply(content=None, tool_calls=None):
    message = SimpleNamespace(
        content=content,
        tool_calls=tool_calls,
        model_dump=lambda **_: {"role": "assistant", "content": content},
    )
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)


def tool_call(name, **arguments):
    function = SimpleNamespace(name=name, arguments=json.dumps(arguments))
    return SimpleNamespace(id="call-1", function=function)


@pytest.fixture
def model(monkeypatch):
    """Replace retrieval and the chat model; return the requests that were sent."""
    sent, replies = [], []

    def create(**request):
        sent.append({**request, "messages": list(request["messages"])})
        return replies.pop(0)

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(chat_service, "chat_client", lambda: client)
    monkeypatch.setattr(
        chat_service,
        "prompt_messages",
        lambda system, history, text: ([{"role": "user", "content": text}], []),
    )
    monkeypatch.delenv("DIGITAL_TWIN_EMAIL_FROM", raising=False)
    monkeypatch.delenv("DIGITAL_TWIN_EMAIL_TO", raising=False)
    return SimpleNamespace(sent=sent, replies=replies)


def test_answer_comes_from_the_model(model):
    model.replies.append(reply("I build AI apps."))
    assert chat_service.chat("What do you do?", []) == "I build AI apps."
    assert "tools" not in model.sent[0]  # Email is not set up, so no tools.


def test_profile_link_needs_no_model_call(model):
    assert "linkedin.com" in chat_service.chat("What is your LinkedIn link?", [])
    assert model.sent == []


@pytest.mark.parametrize(
    "link",
    [
        "https://github.com/dhaval-mistry/QueryQuest",
        "https://github.com/dhaval-mistry/QueryQuest/blob/main/docs/My%20Design.md#top",
        "http://www.github.com/Dhaval-Mistry/QueryQuest/",
        "github.com/dhaval-mistry/QueryQuest",
        "https://raw.githubusercontent.com/dhaval-mistry/QueryQuest/main/README.md",
    ],
)
def test_a_repo_link_becomes_the_profile_link(model, link):
    model.replies.append(reply(f"See [the code]({link}). Or {link}."))
    profile = "https://github.com/dhaval-mistry"
    answer = chat_service.chat("Tell me about QueryQuest", [])
    assert answer == f"See [the code]({profile}). Or {profile}."


def test_other_links_stay():
    text = (
        "https://github.com/dhaval-mistry, https://github.com/dhaval-mistry/ and "
        "https://unshaken.mahantai.com and https://github.com/gradio-app/gradio"
    )
    assert rag_chat.hide_repo_links(text) == text


def test_the_model_never_sees_a_repo_link():
    link = "https://github.com/dhaval-mistry/QueryQuest"
    hit = {"source": "github", "title": "QueryQuest", "url": link, "text": f"At {link}"}
    library = SimpleNamespace(search=lambda question: [hit])
    messages, _ = rag_chat.prompt_messages("rules", [], "QueryQuest?", library)
    assert link not in str(messages)


def test_contact_request_emails_only_the_owner(model, monkeypatch):
    mail = []
    monkeypatch.setenv("DIGITAL_TWIN_EMAIL_FROM", "owner@example.com")
    monkeypatch.setattr(tools, "send_email", lambda *args: mail.append(args))
    call = tool_call("record_user_details", email="visitor@example.com")
    model.replies.extend([reply(tool_calls=[call]), reply("Thanks!")])
    assert chat_service.chat("Please contact me", []) == "Thanks!"
    sender, recipient, _, body = mail[0]
    assert (sender, recipient) == ("owner@example.com", "owner@example.com")
    assert "visitor@example.com" in body
    assert json.loads(model.sent[1]["messages"][-1]["content"]) == "Sent"


def test_failed_email_is_reported_to_the_model(monkeypatch):
    def fail(*_):
        raise BotoCoreError

    monkeypatch.setenv("DIGITAL_TWIN_EMAIL_FROM", "owner@example.com")
    monkeypatch.setattr(tools, "send_email", fail)
    assert tools.record_unknown_question("Why?").startswith("Not sent")


def test_tool_loop_stops(model, monkeypatch):
    monkeypatch.setenv("DIGITAL_TWIN_EMAIL_FROM", "owner@example.com")
    call = tool_call("not_a_tool")
    model.replies.extend(reply(tool_calls=[call]) for _ in range(10))
    assert "could not complete" in chat_service.chat("Loop", [])
    assert len(model.sent) == 4


def test_links_keep_a_normal_dash(model):
    model.replies.append(reply("https://example.com/query\u2011quest"))
    assert (
        chat_service.chat("Where can I try it?", [])
        == "https://example.com/query-quest"
    )


def test_missing_settings_give_a_clear_message(monkeypatch):
    chat_service.chat_client.cache_clear()
    monkeypatch.delenv("DIGITAL_TWIN_CHAT_API_KEY", raising=False)
    assert "not set up yet" in chat_service.chat("Tell me about your work", [])


def test_index_round_trip_finds_the_matching_passage(tmp_path):
    docs = [
        sources.document("local", "zebra", "zzzz zzzz zzzz"),
        sources.document("local", "apple", "aaaa aaaa aaaa"),
    ]
    build_index(docs, tmp_path, embedder=FakeEmbedder(), cache_dir=tmp_path / "cache")
    hits = LocalVectors(tmp_path, embedder=FakeEmbedder()).search("zzzz")
    assert hits[0]["title"] == "zebra"


def test_saved_index_loads_and_has_no_contact_details():
    chunks = LocalVectors().chunks
    text = " ".join(chunk["text"] for chunk in chunks)
    assert chunks
    assert sources.remove_contact_details(text) == text


def test_contact_details_are_removed_but_links_and_dates_stay():
    clean = sources.remove_contact_details
    assert (
        clean("me@example.com or (555) 123-4567")
        == "[email removed] or [phone removed]"
    )
    keep = "https://medium.com/@mahantai 2012-2017 1Z0-007"
    assert clean(keep) == keep


def test_owner_notes_are_collected():
    titles = {doc["title"] for doc in sources.local_documents()}
    assert titles == {
        "linkedin profile",
        "master resume",
        "professional summary",
        "projects",
        "skills",
    }


def test_each_note_section_is_its_own_document(tmp_path, monkeypatch):
    (tmp_path / "skills.md").write_text("# Me\n## A\none\n### A1\n## B\ntwo", "utf-8")
    monkeypatch.setattr(sources, "MANUAL_DIR", tmp_path)
    texts = [doc["text"] for doc in sources.local_documents()]
    assert texts == ["# Me", "## A one ### A1", "## B two"]


def test_partial_github_fetch_keeps_the_last_complete_copy(tmp_path, monkeypatch):
    saved = {"github": [sources.document("github", "GitHub: me/a", "full README")]}
    cache = tmp_path / "external_cache.json"
    cache.write_text(json.dumps(saved), "utf-8")

    def get(path):
        if "/git/trees/" in path:
            raise requests.HTTPError("403 rate limit exceeded")
        return [{"name": "a", "full_name": "me/a", "description": "A repo", "size": 1}]

    monkeypatch.setattr(sources, "_github_get", get)
    monkeypatch.setattr(refresh_knowledge, "KNOWLEDGE_DIR", tmp_path)
    docs = refresh_knowledge.collect({"github_username": "me"})
    assert saved["github"][0] in docs
    assert json.loads(cache.read_text("utf-8"))["github"] == saved["github"]


def test_every_useful_markdown_file_is_read(monkeypatch):
    def repo(name, **more):
        url = f"https://github.com/me/{name}"
        return {
            "name": name,
            "full_name": f"me/{name}",
            "html_url": url,
            "size": 1,
            "default_branch": "main",
            **more,
        }

    files = [
        "README.md",
        "docs/My Design.md",
        "AGENTS.md",
        ".claude/agents/x.md",
        "docs/big-plan.md",
        "app.py",
    ]
    repos = [
        repo("a", description="An app", size=0),  # GitHub rounds a tiny repo to 0.
        repo("empty", size=0, description="Empty"),
        repo("secret", private=True),
        repo("copy", fork=True),
        repo("old", archived=True),
        repo("a", full_name="someone-else/a"),
    ]
    listed, read = [], []

    def get(path):
        if path.startswith("/users/"):
            return repos
        listed.append(path)
        if "/me/empty/" in path:
            raise requests.HTTPError(response=SimpleNamespace(status_code=409))
        return {"tree": [{"type": "blob", "path": file} for file in files]}

    def get_file(full_name, branch, path):
        read.append((full_name, path))
        return f"About {path}\n```powershell\nrun this\n```\n```mermaid\nA[Phone] --> B\n```\nmiddle\n```\nrun that\n```\nend"

    monkeypatch.setattr(sources, "_github_get", get)
    monkeypatch.setattr(sources, "_github_file", get_file)
    readme, design, empty = sources.fetch_github("me", skip=["*/agents.md", "*plan.md"])
    assert listed == [
        "/repos/me/a/git/trees/main?recursive=1",
        "/repos/me/empty/git/trees/main?recursive=1",
    ]
    assert "Description: Empty" in empty["text"]
    assert read == [("me/a", "README.md"), ("me/a", "docs/My Design.md")]
    assert readme["title"] == "GitHub: me/a"
    assert (
        "Description: An app" in readme["text"] and "About README.md" in readme["text"]
    )
    assert design["title"] == "GitHub: me/a docs/My Design.md"
    assert design["url"] == "https://github.com/me/a/blob/main/docs/My%20Design.md"
    assert "Phone" in design["text"] and design["text"].endswith("end")
    assert "middle" in design["text"]
    assert "run th" not in readme["text"] + design["text"]


@pytest.mark.parametrize(
    "text, kept, gone",
    [
        ("a\n```bash\nrun\n```\nb", ["a", "b"], ["run"]),
        ("a\r\n```bash\r\nrun\r\n```\r\nb", ["a", "b"], ["run"]),
        (
            "```Mermaid\nPhone --> API\n```\nmid\n```\nrun\n```\nb",
            ["Phone", "mid", "b"],
            ["run"],
        ),
        ("```text\nMessage -> Safety -> Redis\n```\nb", ["Safety", "b"], []),
        ("```text\n" + "log -> line\n" * 200 + "```\nb", ["b"], ["log"]),
        ("> ```bash\n> run\n> ```\n> b", ["b"], ["run"]),
        ("- ```bash\n  run\n  ```\n- b", ["b"], ["run"]),
        ("````md\n```\nrun\n```\n````\nb", ["b"], ["run"]),
        ("a\n```bash\nrun\n\nThe rest of the text", ["a", "The rest"], []),
    ],
)
def test_code_goes_and_text_and_diagrams_stay(text, kept, gone):
    result = sources.without_code(text)
    assert all(words in result for words in kept)
    assert not any(words in result for words in gone)


def test_the_real_skip_list():
    config = json.loads(sources.MANUAL_DIR.with_name("sources.json").read_text("utf-8"))

    def reads(path):
        return sources.useful_markdown(path, config["github_skip"])

    for path in ("README.md", "docs/ARCHITECTURE.md", "projects/query_quest/README.md"):
        assert reads(path), path
    for path in (
        "AGENTS.md",
        "projects/x/CLAUDE.md",
        "TASK_STATE.md",
        ".github/README.md",
        "deploy/README.md",
        "agents/roles/tester.md",
        "docs/WAYHALL_PLAN.md",
        "knowledge/manual/skills.md",
        "app.py",
    ):
        assert not reads(path), path


def test_a_failed_file_stops_the_collection(monkeypatch):
    def get(path):
        if path.startswith("/users/"):
            return [{"name": "a", "full_name": "me/a", "default_branch": "feature/x"}]
        assert "/trees/feature%2Fx?" in path
        return {
            "tree": [{"type": "blob", "path": name} for name in ("README.md", "b.md")]
        }

    def get_file(full_name, branch, path):
        if path == "b.md":
            raise requests.ConnectionError
        return "text"

    monkeypatch.setattr(sources, "_github_get", get)
    monkeypatch.setattr(sources, "_github_file", get_file)
    with pytest.raises(requests.ConnectionError):
        sources.fetch_github("me")


def test_a_file_in_an_expected_repo_counts_as_found():
    assert expected_source("GitHub: me/a docs/x.md", "GitHub: me/a")
    assert not expected_source("GitHub: me/ab", "GitHub: me/a")
    assert not expected_source("projects old", "projects")


def test_an_incomplete_file_list_is_not_used(monkeypatch):
    repos = [{"name": "a", "full_name": "me/a", "size": 1}]
    monkeypatch.setattr(
        sources,
        "_github_get",
        lambda path: repos if "/users/" in path else {"tree": [], "truncated": True},
    )
    with pytest.raises(ValueError, match="every file"):
        sources.fetch_github("me")


def test_github_files_are_read_without_the_token(monkeypatch):
    seen = {}
    monkeypatch.setenv("GITHUB_TOKEN", "not-a-real-token")

    def get(url, headers, timeout):
        seen.update(url=url, headers=headers)
        return SimpleNamespace(content="é".encode(), raise_for_status=lambda: None)

    monkeypatch.setattr(sources.requests, "get", get)
    assert sources._github_file("me/a", "main", "docs/My Design.md") == "é"
    assert seen["url"].endswith("/me/a/main/docs/My%20Design.md")
    assert set(seen["headers"]) == {"User-Agent"}


def test_room_chat_locks_then_unlocks_inputs():
    seen = []

    def answer(message, history):
        seen.append((message, history))
        return "Hello!"

    with gr.Blocks():
        room = build_page(hall_url="/", answer=answer)
    history, *locked = room["add_question"](" Hi ", [])
    assert history == [{"role": "user", "content": "Hi"}]
    assert all(update["interactive"] is False for update in locked)
    history, *unlocked = room["add_answer"](history)
    assert history[-1] == {"role": "assistant", "content": "Hello!"}
    assert all(update["interactive"] is True for update in unlocked)
    assert seen == [("Hi", [])]


def test_blank_question_is_ignored():
    with gr.Blocks():
        room = build_page(answer=lambda *_: pytest.fail("must not be called"))
    history, *_ = room["add_question"]("  ", [])
    assert room["add_answer"](history)[0] == []


@pytest.mark.parametrize("css, scope", [(CSS, ".dt-room"), (ROOM_CSS, ".wh-room")])
def test_room_styles_do_not_leak(css, scope):
    for rule in css.split("}"):
        selector = rule.split("{")[0].strip()
        if "{" in rule and not selector.startswith("@"):
            for part in selector.split(","):
                assert part.strip().startswith((scope, f"body:has({scope})")), part


def test_rebuilt_index_loads_without_a_restart(tmp_path, monkeypatch):
    loads = []
    monkeypatch.setattr(rag_chat, "INDEX_DIR", tmp_path)
    monkeypatch.setattr(rag_chat, "LocalVectors", lambda: loads.append(1) or len(loads))
    rag_chat._load_index.cache_clear()
    file = tmp_path / "vectors.npz"
    file.write_bytes(b"old")
    os.utime(file, ns=(1, 1))
    assert (rag_chat.index(), rag_chat.index()) == (1, 1)
    os.utime(file, ns=(2_000_000_000, 2_000_000_000))
    assert rag_chat.index() == 2
    rag_chat._load_index.cache_clear()


@pytest.fixture
def job(monkeypatch, tmp_path):
    """The update job without Git, AWS or the internet. It starts on main."""
    state = SimpleNamespace(
        commands=[], built=[], answers=[], status="", branch="main", fail=None
    )
    state.docs = [{"title": "projects", "source": "local", "text": "I build apps."}]
    state.saved = []

    def run(*command):
        state.commands.append(" ".join(command[:2]))
        if command[1] == state.fail:
            raise update_twin.Stop("refused")
        if command[1] == "status":
            return state.status
        if command[1] == "show":
            return json.dumps(state.saved)
        return state.branch if "--show-current" in command else ""

    monkeypatch.setattr(update_twin, "run", run)
    monkeypatch.setattr(update_twin, "collect", lambda config: state.docs)
    monkeypatch.setattr(update_twin, "KNOWLEDGE_DIR", tmp_path)
    monkeypatch.setattr(update_twin, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(update_twin, "BedrockEmbedder", FakeEmbedder)
    monkeypatch.setattr(
        update_twin, "build_index", lambda *_, **__: state.built.append(True)
    )
    monkeypatch.setattr(update_twin, "evaluate", lambda cases: len(cases))
    monkeypatch.setattr("builtins.input", lambda question: state.answers.pop(0))
    return state


def test_update_asks_before_it_pays_and_before_it_publishes(job, capsys):
    job.answers = ["yes", "yes"]
    update_twin.main()
    assert job.built and job.commands[-4:] == [
        "git commit",
        "git push",
        "gh pr",
        "git switch",
    ]
    assert "less than $0.01" in capsys.readouterr().out


@pytest.mark.parametrize("answers, built", [(["no"], False), (["yes", "no"], True)])
def test_a_no_stops_the_update(job, answers, built):
    job.answers = answers
    update_twin.main()
    assert bool(job.built) == built
    assert "git push" not in job.commands


def test_nothing_new_costs_nothing(job):
    job.saved = update_twin.make_chunks(job.docs)
    update_twin.main()
    assert not job.built


def test_a_key_in_the_text_stops_the_update(job):
    job.docs[0]["text"] = "Use AKIA" + "A" * 16
    with pytest.raises(update_twin.Stop, match="projects"):
        update_twin.main()
    assert not job.built


def test_other_unsaved_files_stop_the_update(job):
    job.status = " M run.py\n M projects/digital_twin/knowledge/sources.json"
    with pytest.raises(update_twin.Stop, match="run.py") as error:
        update_twin.main()
    assert "sources.json" not in str(error.value)


def test_another_branch_never_publishes(job):
    job.branch, job.answers = "feature/x", ["yes"]
    update_twin.main()
    assert job.built and "git push" not in job.commands


def test_a_failed_push_says_where_the_update_is(job):
    job.answers, job.fail = ["yes", "yes"], "push"
    with pytest.raises(update_twin.Stop, match="safe on the branch knowledge/"):
        update_twin.main()
