# Wayhall plan

Decisions from the owner's planning discussion on 2026-12-22. All steps in the order below are done and live on AWS since 2026-12-23, and on a [shared server](../deploy/shared/README.md) since 2026-12-30. `AGENTS.md` still applies: explain each batch and wait for approval before writing code.

## The idea

AIFrameworkHub is one learning project that holds several small AI apps. Visitors arrive in a hallway with a door for each app, go in, and use an exit to return to the main hall.

- The repository stays `AIFrameworkHub`. The public name is **Wayhall**, with a small "by Mahantai".
- Every screen is built in Gradio. There is no React, Node or separate API.
- It is one app with one deployment and one address. Projects are never hosted separately.
- Apps so far: Stock Lens (in this repository, folder `projects/stock_picker`), Digital Twin (`projects/digital_twin`) and QueryQuest (`projects/query_quest`). More will follow.

## Agreed

- Each project lives in `projects/<name>/` with its own backend, docs, tests and UI.
- The hallway design is "Pick a door": arched doors that swing open on hover.
- Each room has an "Exit to main hall" button at the top left.
- It will be hosted on AWS for a small group of users, with no login and no usage limits.

## Proposed structure

```text
run.py                  starts everything
portal/                 the hallway only
  app.py                creates the one Gradio app and its routes
  hall.py               the doors
  registry.py           name, text, route, color and status of each project
  room.py               shared top bar, exit door and title for new rooms
  blueprint.py          draws the "How it works" pages
  theme.py              shared look
  favicon.png           the door icon in the browser tab
projects/
  stock_picker/ui/      build_page(hall_url)
  digital_twin/ui/      build_page(hall_url)
  query_quest/ui/       build_page(hall_url)
  journal/ui/           build_page(hall_url)
  unshaken/             only the facts for its "How it works" page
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
   - **Since then:** renamed on screen to Stock Lens; the user enters one ticker instead of an industry and a company count.
4. **Digital Twin:** built and offline-tested (2026-12-23). The knowledge index was rebuilt live and the owner confirmed a live certifications answer from it the same day. Email has not run live yet.
5. **QueryQuest:** built and offline-tested (2026-12-23). One live report completed the same day. The first live email was refused: the AWS role lacks `ses:SendEmail`.
6. **AWS hosting:** files built in [deploy/](../deploy/README.md) and created in AWS on 2026-12-23. All three rooms completed a real run there the same day. It has its own web address, and the old QueryQuest stack was then deleted. On 2026-12-30 Wayhall moved to a shared server and this one was deleted.

The hallway follows `projects/stock_picker/docs/ui/screens/00_hall.png`, without its sample projects, filters or search. As implemented, all doors open. Start it with `python run.py wayhall`.

## Second release (live since 2026-12-24)

These went live together, after the owner checked them.

1. **Live:** centered hall with the "Long corridor" background. Phones show two doors per row. Larger screens show four big doors in one row, or five smaller ones per row once there is a fifth door.
2. **"How it works" pages:** a blueprint-style page per project with one architecture map, opened in a new tab from the hall and the room. **Live** for the three AI projects.
3. **Live:** a fourth door, [Mahantai Journal](../projects/journal/README.md), with cards that link to Medium and YouTube. New articles are added with a refresh command, not automatically.

4. **Live:** a fifth door, UNShaken. It is another app with its own address, so it opens in a new tab. In `portal/registry.py` such a door has a `url` and no room.

**Next: a "How it works" page for UNShaken.** The page is in Wayhall; the app stays separate. Its facts are in `projects/unshaken/how_it_works.py`. Update that file when UNShaken's design changes.

A project gets its page by exporting `BLUEPRINT` from its `ui` package and setting `has_plan=True` in `portal/registry.py`. A separate app also names its own server and services there.

## Hosting

Since 2026-12-30 Wayhall shares one small server with another app. Details are in [Wayhall on a shared server](../deploy/shared/README.md). Its first own server is deleted; the [code for it](../deploy/README.md) stays.

- One server with 2 GB of memory, running one copy of the app. Wayhall may use 800 MB of it; a Stock Lens run peaked at about 600 MB.
- A limited AWS key for Bedrock and web search, stored on the server.
- Reports stay on the server's disk.
- HTTPS through the shared front door, which gets the certificate by itself.
- No login and no usage limits for now (owner's decision, 2026-12-23): only a few people have the link.
- An AWS budget alert (`monthly-35`) emails the owner when a month passes $35, counted before credits. It does not block anyone or stop spending.

## Known limit

Stock Lens can run one research job at a time, because its output capture and event handlers are shared across the process. A second start is refused with a message; it is not queued, so the second person has to try again later. This does not affect the hallway or other projects.

## Answered questions

- **Branch:** everything is on `main`, which matches the live site.
- **`on_started`:** approved and implemented as an optional argument on `execute_stock_picker()`; the command line does not use it.

- **Digital Twin source:** copied from the `AIAgents` repository, which stays as it is. Imports, settings, email and the page changed; the search and prompts did not.
- **QueryQuest source:** copied from the AWS version in the `QueryQuest` repository. The agents, prompts and order did not change; search, sign-in check and email now use the shared code.
- **Existing QueryQuest site:** replaced by Wayhall after testing (changed 2026-12-23). The old repositories stay unchanged.
- **Digital Twin chat key:** the server has none; it signs requests with the server's limited AWS key.

## Open questions

- None for the first release.
