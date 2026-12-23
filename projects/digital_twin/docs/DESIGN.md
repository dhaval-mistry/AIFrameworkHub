# Design

[Back to Digital Twin](../README.md)

There are two separate flows. One prepares the knowledge. The other answers questions.

## 1. Prepare the knowledge (now and then)

```mermaid
flowchart LR
    N[Notes] --> C[Clean and<br/>cut into passages]
    W[Medium, YouTube,<br/>GitHub] --> C
    C --> T[Titan turns each<br/>passage into numbers]
    T --> I[(Local index file)]
```

## 2. Answer a question (every time)

```mermaid
sequenceDiagram
    participant V as Visitor
    participant P as Chat page
    participant S as Search
    participant M as Chat model
    V->>P: Asks a question
    P->>S: Find similar passages
    S-->>P: Up to 6 passages
    P->>M: Question + passages + rules
    M-->>P: Answer
    P-->>V: Shows the answer
```

## Why it is built this way

| Choice | Reason |
|---|---|
| One local index file | A few hundred passages do not need a database |
| Search before answering | The model answers from facts, not guesses |
| Email goes only to the owner | A visitor cannot send mail to other people |
| Tools appear only when email is set up | The twin never promises an email it cannot send |
| Contact details are removed | The repository is public |

## Limits

- A close match is not always the right match.
- The model can still make mistakes.
- There is no login yet, so it runs on this computer only.
