# Wayhall plan

Decisions from the owner's planning discussion on 2026-12-22. Nothing here is implemented yet. `AGENTS.md` still applies: explain each batch and wait for approval before writing code.

## The idea

AIFrameworkHub is one learning project that holds several small AI apps. Visitors arrive in a hallway with a door for each app, go in, and use an exit to return to the main hall.

- The repository stays `AIFrameworkHub`. The public name is **Wayhall**, with a small "by Mahantai".
- Every screen is built in Gradio. There is no React, Node or separate API.
- It is one app with one deployment, one address and one login. Projects are never hosted separately.
- Apps so far: Stock Picker (in this repository), Digital Twin and QueryQuest (to be added). More will follow.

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

## Proposed order

1. Stock Picker page, Batch 1 of its [UI brief](../projects/stock_picker/docs/ui/UI_BRIEF.md)
2. Hallway with Stock Picker as the only door
3. Remaining Stock Picker batches
4. Digital Twin, then QueryQuest
5. AWS hosting

The hallway should follow `projects/stock_picker/docs/ui/screens/00_hall.png`, without its sample projects, filters or search. Show only projects that exist.

## Proposed hosting, for later

- One small EC2 server, starting at about 4 GB of memory, running one copy of the app.
- An IAM role for Bedrock access, with no keys stored on the server.
- Reports stay on the server's disk.
- A domain name with HTTPS.
- Gradio's built-in login, with one account per invited person.
- An AWS budget alert that emails the owner. It does not block anyone.

Until then, bind to `127.0.0.1` with `share=False`.

## Known limit

Stock Picker can run one research job at a time, because its output capture and event handlers are shared across the process. A second person has to wait. This does not affect the hallway or other projects.

## Open questions

- Which branch holds the UI work? Suggested: `feature/stock-picker-ui`, from `feature/stock-picker-sequential`.
- Is an optional `on_started` argument on `execute_stock_picker()` acceptable? The UI needs it to show live progress.
- Where is the Digital Twin code today, and what must change to move it here?
