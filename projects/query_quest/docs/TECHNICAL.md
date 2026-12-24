# Technical details

[QueryQuest](../README.md) | [Design](DESIGN.md)

## Files

```text
config.py               settings from the root .env
workflow.py             runs the three steps and checks the sources
report_html.py          draws the report for the page and the email
agents/
  bedrock_agent.py      one model call that returns checked data
  planner.py            Planner prompt and output shape
  search.py             web search, no model
  writer.py             Writer prompt and output shape
ui/                     the Wayhall page
  how_it_works.py       facts for the public "How it works" page
tests/                  offline tests
```

Shared code: AWS sign-in check, web search and email live in `shared/providers/aws/`.

## Settings

All are optional.

| Name | Default | Meaning |
|---|---|---|
| `QUERY_QUEST_MODEL` | `us.anthropic.claude-sonnet-4-6` | Bedrock model for the Planner and Writer |
| `QUERY_QUEST_PLANNED_SEARCHES` | 5 | Searches the Planner suggests |
| `QUERY_QUEST_MAX_SEARCHES` | 2 | Searches that really run |
| `QUERY_QUEST_SEARCH_RESULTS` | 5 | Pages per search, up to 10 |
| `QUERY_QUEST_MAX_TOKENS` | 4096 | Longest model answer |
| `QUERY_QUEST_EMAIL_FROM` | empty | Verified SES sender. Empty hides the email box |
| `QUERY_QUEST_EMAIL_BCC` | the sender | Gets a hidden copy of each report |
| `AWS_SES_REGION` | `AWS_DEFAULT_REGION` | Region where the sender is verified. Shared by all rooms |

`QUERY_QUEST_SEARCH_RESULTS` cannot be higher than the shared `WEB_SEARCH_MAX_RESULTS`.

## Email

- The email box appears when the report is ready, if a sender is set.
- The report is sent as HTML, with a plain-text version for older mail apps.
- The owner gets a BCC of every email. The page tells the visitor.
- A new SES account is in a test mode ("sandbox"): it can only send to addresses you have verified.
- The AWS role needs the `ses:SendEmail` permission. Without it the terminal shows `AccessDeniedException`.

## When something goes wrong

- **Not signed in:** the page tells you before any paid call.
- **Wrong data from the model:** it is asked once more, then the run stops.
- **Answer cut off:** the run stops. Raise `QUERY_QUEST_MAX_TOKENS`.
- **No sources found:** the Writer never runs.

The page shows the step that failed. The terminal shows token counts and the type of error, not the question or report.

**New question**, or leaving the page, stops a run after its current step. A call already sent is still paid for.

## Tests

These use fake AWS replies and cost nothing:

```powershell
.venv\Scripts\python.exe -m pytest projects/query_quest/tests -q
```
