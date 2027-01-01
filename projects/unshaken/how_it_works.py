"""The facts on UNShaken's "How it works" page. portal/blueprint.py draws it.

UNShaken is a separate app with its own repository, so Wayhall keeps only this
page about it. It is public: describe the design only, never addresses,
accounts or settings from the server.
"""

from portal.blueprint import Blueprint, Step

BLUEPRINT = Blueprint(
    project="UNShaken",
    room_url="https://unshaken.mahantai.com",
    summary=(
        "Plan your workouts, log every set, and see how your body changes. "
        "It is a web app, for a phone or a computer."
    ),
    pattern="Web app: screens, an API and a database",
    parts_title="What each part is responsible for",
    teamwork=(
        "GitHub tests every change, and builds the app after a merge. The owner then "
        "updates the server with one command."
    ),
    steps=(
        Step(
            "1. Screens",
            "code",
            "What you see and tap",
            role="React draws the pages and sends what you type to the API.",
        ),
        Step(
            "2. API",
            "code",
            "Checks and saves",
            service="Google sign-in",
            service_note="Proves who you are",
            role=(
                "FastAPI, in Python, checks who is asking. Each person reaches only "
                "their own workouts and numbers."
            ),
        ),
        Step(
            "3. Database",
            "code",
            "Keeps your workouts",
            service="AWS storage",
            service_note="A backup every night",
            role=(
                "PostgreSQL keeps the exercises, plans, finished workouts and body "
                "numbers."
            ),
        ),
        Step(
            "4. Watcher",
            "code",
            "Collects logs, metrics and traces",
            service="Grafana Cloud",
            service_note="Shows what is slow or broken",
            role=(
                "Grafana Alloy sends how the app is doing, never your weights or body "
                "numbers."
            ),
        ),
    ),
    result="Your workout",
    result_note="Saved, on every device",
    note="Every save leaves a log, a count and a trace, never your numbers",
    materials=(
        ("React", "Builds the screens."),
        ("FastAPI", "The API, written in Python."),
        ("PostgreSQL", "The database."),
        ("Caddy", "Serves the screens and passes calls to the API."),
        ("Docker", "Runs each part in its own box on the server."),
        ("OpenTelemetry", "Records logs, metrics and traces for Grafana."),
        ("GitHub Actions", "Tests every change, and builds the app after a merge."),
    ),
    decisions=(
        (
            "One web app, no app store",
            "It opens in any browser, on a phone or a computer.",
        ),
        ("Sign in with Google", "UNShaken never sees or keeps a password."),
        (
            "Your past workouts never change",
            "You can change or delete a plan, and the history stays as it was.",
        ),
        (
            "No AI yet",
            "Planning and logging had to work well first. An AI coach is planned.",
        ),
    ),
    code_url="https://github.com/dhaval-mistry/unshaken-smart-coach",
    sheet="US-01",
    date="December 2026",
    server="UNShaken",
    services="Outside services",
    services_note="Each one has a single job",
    code_label="Part of UNShaken",
    service_label="Outside service",
)
