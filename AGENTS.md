# Repository instructions

## Current scope

- Focus on Stock Picker using CrewAI, Claude on AWS Bedrock, Python and Gradio.
- Keep the MVP lightweight: one process, no database or separate frontend/backend.
- During documentation-only assignments, do not implement code, install dependencies or generate scaffolding. Commit or push only when requested.
- Inspect existing files and the local environment before changing them. Preserve unrelated work and never commit credentials.

## Documentation conventions

- Write simple, professional English with meaningful headings, short paragraphs and concise bullets.
- Keep the root README understandable in two minutes and each project README in five minutes.
- Use README pages for purpose, status and navigation. Put platform architecture and common setup in root `docs/`.
- Give every project its own README and `docs/`. Follow [Stock Picker's structure](projects/stock_picker/README.md) for requirements, design, agents/tasks, data sources and roadmap when relevant.
- Use Mermaid for architecture and workflows. Add practical examples when useful.
- Avoid repetition, long tables and a separate file for every technical concern. Give each topic one primary home and use relative links to it.
- Preserve requirement, decision and question IDs. Never reuse an ID for a different meaning.
- Distinguish **approved** requirements/decisions, **proposed** designs, **open** questions and **implemented** functionality. Do not imply a documented feature works.
- Date technical findings, record observed versions and verification limits, and retain official source links. Label historical prices and unresolved compatibility claims.
- When behavior or decisions change, update the relevant README, detailed document and roadmap together.
- Check local links, anchors, Mermaid fences, IDs and the final diff. Keep setup commands accurate; do not invent an application launch command.

## Navigation

Start with [README.md](README.md), [architecture](docs/ARCHITECTURE.md) and the relevant project README. Stock Picker's [requirements](projects/stock_picker/docs/REQUIREMENTS.md) are the acceptance baseline.
