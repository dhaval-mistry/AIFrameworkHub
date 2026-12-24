# Wayhall plan

Decisions from the owner's planning discussion on 2026-12-22. Steps 1 to 3 of the order below are implemented on `feature/stock-picker-ui` and offline-tested; the rest is planned. `AGENTS.md` still applies: explain each batch and wait for approval before writing code.

## The idea

AIFrameworkHub is one learning project that holds several small AI apps. Visitors arrive in a hallway with a door for each app, go in, and use an exit to return to the main hall.

- The repository stays `AIFrameworkHub`. The public name is **Wayhall**, with a small "by Mahantai".
- Every screen is built in Gradio. There is no React, Node or separate API.
- It is one app with one deployment, one address and one login. Projects are never hosted separately.
- Apps so far: Stock Lens (in this repository, folder `projects/stock_picker`), Digital Twin (`projects/digital_twin`) and QueryQuest (`projects/query_quest`). More will follow.

## Agreed

- Each project lives in `projects/<name>/` with its own backend, docs, tests and UI.
- The hallway design is "Pick a door": arched doors that swing open on hover.
- Each room has an "Exit to main hall" button at the top left.
- It will be hosted on AWS for a small group of invited users, with no usage limits on them.

## Proposed structure

```text
run.py                  starts everything
portal/                 the hallway only
  app.py                creates the one Gradio app and its routes
  hall.py               the doors
  registry.py           name, text, route, color and status of each project
  room.py               shared top bar, exit door and title for new rooms
  theme.py              shared look
projects/
  stock_picker/ui/      build_page(hall_url)
  digital_twin/ui/      build_page(hall_url)
  query_quest/ui/       build_page(hall_url)
shared/                 code used by more than one project
```

- The portal mounts each project's `build_page()` at its own route: `/stock-picker`, `/digital-twin`, `/query-quest`.
- The portal holds no project logic. Adding a project means adding its folder and one registry entry.
- Projects do not import from each other.
- Each project's CSS applies only to its own page.
- All projects share the root UV environment, so package versions must be compatible.

## Order

1. **Done:** Stock Picker page, Batch 1 of its [UI brief](../projects/stock_picker/docs/ui/UI_BRIEF.md) (commit `66eb468`).
2. **Done:** hallway with Stock Picker as the only open door (commit `66eb468`).
3. **Done:** remaining Stock Picker batches: confirmation, progress, results and the real service (commit `fd455ed`). One live run from the browser succeeded on 2026-12-22 (Live Test #5).
   - **Since then (offline-tested):** renamed on screen to Stock Lens; the user enters one ticker instead of an industry and a company count (`feature/stock-lens`).
4. **Digital Twin:** built on `feature/digital-twin` and offline-tested (2026-12-23). The knowledge index was rebuilt live and the owner confirmed a live certifications answer from it the same day. Email has not run live yet.
5. **QueryQuest:** built on `feature/query-quest` and offline-tested (2026-12-23). One live report completed the same day. The first live email was refused: the AWS role lacks `ses:SendEmail`.
6. **Planned:** AWS hosting.

The hallway follows `projects/stock_picker/docs/ui/screens/00_hall.png`, without its sample projects, filters or search. As implemented, all three doors open. Start it with `python run.py wayhall`.

## Proposed hosting, for later

- One small EC2 server, starting at about 4 GB of memory, running one copy of the app.
- An IAM role for Bedrock access, with no keys stored on the server.
- Reports stay on the server's disk.
- A domain name with HTTPS.
- Gradio's built-in login, with one account per invited person.
- An AWS budget alert that emails the owner. It does not block anyone.

Until then, bind to `127.0.0.1` with `share=False`.

## Known limit

Stock Lens can run one research job at a time, because its output capture and event handlers are shared across the process. A second start is refused with a message; it is not queued, so the second person has to try again later. This does not affect the hallway or other projects.

## Answered questions

- **Branch:** the UI work is on `feature/stock-picker-ui`, from `feature/stock-picker-sequential`.
- **`on_started`:** approved and implemented as an optional argument on `execute_stock_picker()`; the command line does not use it.

- **Digital Twin source:** copied from the `AIAgents` repository, which stays as it is. Imports, settings, email and the page changed; the search and prompts did not.
- **QueryQuest source:** copied from the AWS version in the `QueryQuest` repository. The agents, prompts and order did not change; search, sign-in check and email now use the shared code.
- **Existing QueryQuest site and repositories:** they stay online and unchanged.

## Open questions

- Hosting: the Digital Twin chat model uses a Bedrock API key, but the plan above is an IAM role with no keys on the server. Choose one before hosting.
