# Stock Picker UI brief

Build a Gradio UI for Stock Picker inside `projects/stock_picker/ui/`. It runs on its own first. Later it becomes one room in **Wayhall**, the shared portal for AIFrameworkHub. See the [Wayhall plan](../../../../docs/WAYHALL_PLAN.md).

"Front end" here means Gradio pages in Python. Do not add React, Node or a separate API: `AGENTS.md` rules out a separate frontend and backend.

Written against `feature/stock-picker-sequential` at commit `8e900d6`. If the branch has moved on, check the facts below against the code first.

## Implementation status (2026-12-22)

All four batches are done on `feature/stock-picker-ui` (commits `66eb468` and `fd455ed`) and offline-tested; one live run from the browser succeeded (Live Test #5). The rest of this brief is the original handoff. Where the build differs:

- **Launch:** through the portal only, `python run.py wayhall`, at `/stock-picker`. There is no standalone `stock-picker-ui` target or `ui/app.py`; the page always has a hall, so the exit button is always shown.
- **Setup form (Stock Lens, `feature/stock-lens`, offline-tested):** one **Ticker symbol** text box replaces the industry list and the company count. The heading and door read **Stock Lens**, step 1 is **Confirm ticker**, and the no-companies ending reads "We couldn't confirm this ticker". The default horizon is Medium, not Long. The input tables below are the original handoff and are out of date.
- **Files:** the run manager is `ui/runs.py` and event reading is `ui/progress.py`. `ui/inputs.py` holds the form checks and `ui/workflow.py` the step labels.
- **Running screen:** adds elapsed time, model calls and real web searches against their limits. The workflow and the commentary are separate collapsible sections. A step that was still working when a run ended shows **Stopped**, and the report step shows **Factual report** for a fallback.
- **Result:** the no-companies status can also be downloaded. A failed run offers **Change the inputs**, never an automatic retry.
- **Gradio:** the installed version is 6.33.0; the notes below were tested with 6.34.0 in a throwaway app.
- **Questions for the owner:** both answered. The branch is `feature/stock-picker-ui`, and `on_started` was approved and added.

Current behavior is described in the [Stock Picker README](../../README.md#7-running-the-application-paid-aws-usage) and [Architecture](../../../../docs/ARCHITECTURE.md#wayhall-and-the-browser-ui).

## Reference files

- `screens/*.png`: what each screen should look like.
- `html/*.html`: the same screens as plain HTML and CSS, for exact text, sizes and colors. They are reference only. Do not serve them or copy their sample data into the app.

| Screen | File name |
|---|---|
| Main hall (later, not in this work) | `00_hall` |
| Set up | `01_setup` |
| Confirm a paid run | `02_confirm` |
| Running | `03_running` |
| Report | `04_report` |
| Factual report | `05_factual_report` |
| No companies | `06_no_companies` |
| Failed | `07_failed` |

## Before writing code

1. Read `AGENTS.md` and `projects/stock_picker/AGENTS.md`. They win over this brief if the two disagree.
2. Explain the approach, trade-offs and files to change. **Wait for the owner's approval.**
3. Work in the batches listed below and stop after each one for a walkthrough.
4. Make no live AWS or LLM calls. Build and test with fake runs.
5. Do not commit, push, merge or upgrade packages unless asked.

## What the user sees

A blue bar sits at the top of every screen. The images show an **Exit to main hall** button in it. The hall does not exist yet, so leave the button out unless the page is given a hall address. Keep the bar and the "Stock Picker" heading. Without a hall, also change the text on the setup and running screens that mentions leaving the room or exiting to the hall: "You can close this page while it works. It keeps going as long as the app is running."

**1. Set up.** These are the only inputs `ResearchContext` accepts:

| Label | Key | Control | Rule |
|---|---|---|---|
| Industry | `industry` | Text | Required |
| Companies, 1 to 10 | `company_count` | Whole number | 1 to 10, default from settings |
| News from the last (days) | `news_days` | Whole number | Above 0, default from settings |
| Risk tolerance | `risk_tolerance` | Radio | Low, Moderate (default), High |
| Investment horizon | `investment_horizon` | Radio | Short, Medium, Long (default) |

`company_count` and `news_days` are strict integers. Gradio may return floats, so convert them before calling the service. Do not send `current_date`; the service sets it.

Clicking **Start research** shows a confirmation: "This run uses paid AWS calls. Once it starts, requests already sent can't be cancelled." The buttons are **Run it** and **Not now**.

**2. Running.** Show the six real tasks in four columns, each marked Waiting, Working, Done, Skipped or Failed:

| Column | Label | Task name |
|---|---|---|
| 1 | Find companies | `find_trending_companies` |
| 2 | Finances | `research_financials` |
| 2 | Market | `analyze_market` |
| 2 | Risks | `evaluate_risks` |
| 3 | Score and rank | `rank_companies` |
| 4 | Write report | `generate_final_report` |

Below it, show a short plain-language activity list. Do not show raw log lines, prompts or JSON.

**3. Result.** Handle all four endings:

| Ending | How to recognize it | What to show |
|---|---|---|
| Report | `AssembledReport`, `report_mode="ai_narrative"` | Summary, conclusion, scores, analysis, limitations, sources |
| Factual report | `AssembledReport`, `report_mode="factual_fallback"` | A notice that commentary is unavailable, then everything except the narrative |
| No companies | `NoCompaniesFoundReport` | Its `message`, and a way to change the inputs |
| Failed | An exception | A plain message, with no traceback, settings or provider details |

For validation and AWS sign-in errors, follow how `run.py` words them.

**Scores table.** Use `ranking.company_assessments` so unscored companies are included. Columns: company and ticker, `weighted_score`, the five category scores, `coverage`.

- Show missing scores as "Unknown", never 0.
- Show companies without a score as "Not scored", with their `reasons`.
- Ranks only compare companies in the same `ranking_group`. If there is more than one group, give each its own table. Never show one overall order across groups.
- Say on the page that a higher `risk_profile` score means lower risk. It reads backwards otherwise.
- Do not recalculate or round scores into new meanings. Python scoring stays the authority.

Offer the saved Markdown report as a download. Keep this line on the page: "For learning only. Scores are rules of thumb, not investment advice."

## How to connect it

Call `execute_stock_picker(inputs)` in `projects/stock_picker/services/execution.py`. It is already the boundary shared by the CLI and a future UI. Do not shell out to `run.py` or copy its logic.

It blocks until the run ends, and three things follow from that.

**A run must outlive the page.** Leaving the room must not lose the run. Start it in a server-side worker thread and keep its state in a small in-memory run manager. The page polls that manager with `gr.Timer`. Call the service inside the worker so its context variables stay in one place.

**One run at a time.** The service redirects process-wide stdout and stderr, and its event handlers are registered on the global CrewAI event bus without a crew filter. Two runs at once would mix their logs and events. Guard the start with a lock and tell a second visitor that a run is in progress.

**The UI needs progress.** Each run writes `events.jsonl` in its own folder, including `task_started`, `task_completed` and `task_failed` with `task_name`. But the service does not tell its caller which folder it is using. Recommended small change: an optional `on_started` callback argument that receives the run folder, with CLI behavior unchanged. Alternatives to put to the owner: pass an activity observer instead, or find the newest folder, which is fragile.

- Read `events.jsonl` tolerantly, because the last line may be half-written.
- Skipped tasks are not native events. Take them from `execution_summary.json` (`skipped_tasks`).
- With `STOCK_PICKER_SAVE_OUTPUTS=false` there is no folder. Show "Working" without task detail.

There is no safe cancel, so do not add a Stop button or a timeout that leaves paid requests running.

## Suggested files

```text
projects/stock_picker/ui/
  __init__.py
  app.py            # Standalone launch
  page.py           # build_page(hall_url=None): the screens
  run_manager.py    # One worker, lock, state; no Gradio imports
  views.py          # Report data to display text and escaped HTML
  theme.py          # Theme and CSS
projects/stock_picker/tests/
  test_ui_*.py
```

- `build_page()` must work inside any `gr.Blocks`, so Wayhall can later place it at `/stock-picker` without a rewrite. Pass `hall_url="/"` then to show the exit button.
- Import from the UI into the services, never the other way round.
- Launch through the existing root launcher, for example `python run.py stock-picker-ui`, so `.env` loads the same way.
- Keep the one shared environment. Gradio is already a dependency.

## Gradio notes

Tested on 2026-12-22 with Gradio 6.34.0, in a small throwaway app with no CrewAI or AWS:

- `with demo.route("Stock Picker", "/stock-picker", show_in_navbar=False):` gives the room its own address. This is for the later portal.
- `css` and `theme` go to `launch()`, not `gr.Blocks()`.
- For later: doors work as plain `<a href>` links in `gr.HTML`, and the browser Back button works.
- A worker thread kept running after the page was left, and `gr.Timer` picked it up on return.
- Gradio still draws its own top bar with a "Home" link. Hide it if routes are used.

Escape every model- or web-sourced value before putting it in `gr.HTML`. Prefer `gr.Markdown` or `gr.Dataframe` for report content, and only link `http` and `https` sources.

Bind to `127.0.0.1` and keep `share=False`. Anyone who can open the portal can spend money on AWS, so it needs a login before it goes online.

## Look

| Use | Value |
|---|---|
| Stock Picker and Research color | `#2563EB` |
| Room background | `#EAF1FF` |
| Text | `#0F172A` |
| Secondary text | `#3F4A64` |
| Field border | `#7B86A3` |
| Table lines | `#DDE1EF` |
| Notice background | `#FFF4D6` |
| Error background | `#FDE7E4` |

Headings use Manrope at 700 to 800. Everything else uses Inter. Cards are white with a 20px radius and no shadow. Buttons and fields have a 12px radius and are at least 46px tall. Light mode only for now.

Keep native Gradio inputs and style them lightly. Exact pixel matching is not the goal.

## Batches

1. **Page and setup screen.** Folder, theme, launcher target, the form and its checks. "Run it" does nothing yet.
2. **Fake runs.** Confirmation, run manager, progress and all four endings, driven by fakes.
3. **Real service.** The `on_started` change and event reading, tested offline with the existing native fixtures.
4. **Docs.** Update the README, architecture and setup pages.

A paid live run comes after these, only with separate approval. The main hall is separate work.

## Done when

- The page opens from the root launcher and matches the reference screens closely.
- Reloading or reopening the page mid-run shows the same run.
- A second start during a run is refused and makes no service call.
- Each of the four endings renders from a fake.
- Bad inputs are caught before the service is called.
- HTML in a company name or source title shows as text.
- The existing offline tests still pass, and the CLI behaves as before.
- No test makes a live AWS or LLM call.

## Questions for the owner

1. Which branch should this go on? A new branch from `feature/stock-picker-sequential` keeps UI work separate.
2. Is the optional `on_started` argument acceptable?
