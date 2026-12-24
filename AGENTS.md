# Repository development and learning guidelines

## Branches and approved workflow

`main` is the one baseline and matches what runs on AWS (owner's decision, 2026-12-23). Do new work on a short-lived branch and merge it into `main` only with explicit approval.

Stock Lens uses native sequential execution with independent asynchronous Financial/Market/Risk tasks, no Research Manager, and disabled delegation. The older manager-led design is in Git history at commit `bf2ffcf`.

## Purpose and scope

AIFrameworkHub is a hands-on learning project, not an autonomous software delivery project. The owner must understand concepts, architecture, implementation decisions and execution behavior.

Stock Lens (code in `projects/stock_picker`) using CrewAI is the first application, Digital Twin (`projects/digital_twin`) is the second, and QueryQuest (`projects/query_quest`) is the third. In Stock Lens, the user enters one ticker; Discovery only confirms it and finds its industry from evidence, so never hardcode an industry or let an agent choose companies. Preserve Stock Lens's AWS Bedrock/DeepSeek V3.2 integration and its native sequential workflow of five specialist agents with explicit task assignments. Future applications may use other frameworks through one Gradio portal.

## Working agreement

1. Before a significant feature, explain the concept, proposed approach, alternatives/trade-offs and files that would change. Wait for explicit owner approval before implementing it.
2. Use small, logically grouped batches. Do not treat a broad roadmap as approval to implement its next phase.
3. Explain important CrewAI concepts in simple language with practical examples. Distinguish native framework behavior from application code.
4. Add meaningful comments/docstrings explaining why important code exists. Reuse existing components; avoid unnecessary abstractions, dependencies and infrastructure.
5. Keep business logic independent of framework adapters so other frameworks can reuse it.
6. After implementation, give a guided walkthrough of important files, functions and execution flow. Identify study priorities and ordinary supporting code.
7. Keep documentation synchronized with code. Separate implemented, offline-tested, live-verified and planned behavior; do not present unverified behavior as confirmed.
8. Inspect Git status and existing files before editing. Preserve uncommitted user changes. Documentation-only work must not change application behavior, configuration or dependencies.
9. Do not make live AWS/LLM calls, run paid smoke tests or execute a research crew without explicit approval. Inspect tests before running them; never use `crewai eval` as an automatic offline check.
10. Do not automatically pull, upgrade packages, log in, deploy, commit or push. These require an explicit task or approval.

## Architecture constraints

- One shared root UV environment and root `.env`; prefer existing AWS profiles and future IAM roles.
- Never print secrets or copy sensitive settings into documentation. Maintain safe placeholders in `.env.example`.
- One future Gradio portal; no separate frontend/backend or database service.
- No observability infrastructure or OpenTelemetry/Grafana/Prometheus/Loki/Tempo integration. Built-in CrewAI output and token metrics are sufficient; do not add tracing/exporters.
- Use offline tests and configuration validation for routine verification. Report failures; do not fix code during documentation-only assignments.

## Documentation conventions

- Write simple, professional English with meaningful headings, short paragraphs and concise bullets.
- Keep the root README understandable in two minutes and each project README in five minutes.
- Use README pages for purpose, status and navigation. Put platform architecture and common setup in root `docs/`.
- Give every project its own README and `docs/`. Follow [Stock Lens's structure](projects/stock_picker/README.md) for requirements, design, agents/tasks, data sources and roadmap when relevant.
- Use Mermaid for architecture and workflows. Add practical examples when useful.
- Keep project docs short: simple English, one topic per file, and a diagram where it helps.
- Avoid repetition, long tables and a separate file for every technical concern. Give each topic one primary home and use relative links to it.
- Preserve requirement, decision and question IDs. Never reuse an ID for a different meaning.
- Distinguish **approved** requirements/decisions, **proposed** designs, **open** questions and **implemented** functionality. Do not imply a documented feature works.
- Date technical findings, record observed versions and verification limits, and retain official source links. Label historical prices and unresolved compatibility claims.
- When behavior or decisions change, update the relevant README, detailed document and roadmap together.
- Check local links, anchors, Mermaid fences, IDs and the final diff. Keep setup commands accurate; do not invent an application launch command.

## Navigation

Start with [README](README.md), [architecture](docs/ARCHITECTURE.md), [setup](docs/GETTING_STARTED.md) and the [Stock Lens overview](projects/stock_picker/README.md). Five detailed Stock Lens documents are currently missing; do not recreate deleted user files without an agreed restoration plan.
