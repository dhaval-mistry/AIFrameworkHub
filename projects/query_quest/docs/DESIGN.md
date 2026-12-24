# Design

[QueryQuest](../README.md) | [Technical details](TECHNICAL.md)

## Three agents, one job each

| Agent | Does | Never does | Uses a model? |
|---|---|---|---|
| Planner | Turns the question into 5 searches | Answers the question | Yes |
| Search | Runs the first 2 searches | Changes the page text | No |
| Writer | Writes the report from the evidence | Searches the web | Yes |

Plain Python runs them in order. No agent decides what happens next, so every run is easy to follow.

```mermaid
sequenceDiagram
    participant You
    participant Python as workflow.py
    participant Model as Claude on Bedrock
    participant Web as AWS Web Search
    You->>Python: question
    Python->>Model: plan the searches
    Model-->>Python: 5 searches
    loop first 2 searches
        Python->>Web: search
        Web-->>Python: pages
    end
    Python->>Model: write from these numbered sources
    Model-->>Python: report
    Python->>Python: check every source number
    Python-->>You: report
```

## How sources stay honest

1. Python gives each page a number and removes repeats.
2. The Writer must give at least one source number for each paragraph.
3. Python rejects the report if a number does not exist.

This proves the source is real. It does **not** prove that the source supports the sentence, so check important claims yourself.

## Choices

| Choice | Why | Trade-off |
|---|---|---|
| No agent framework | You can read every step | We write the small loop ourselves |
| 2 of 5 searches run | Lower cost and faster | Less coverage; the report says so |
| Writer returns data, not HTML | Safe, and one layout for page and email | Layout changes need code |
| Email only after **Send** | Nothing leaves by surprise | One more click |
