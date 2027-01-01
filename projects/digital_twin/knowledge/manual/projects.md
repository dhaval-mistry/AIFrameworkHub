# Dhaval Mistry's projects

These are personal learning projects shared with the community. They are not commercial products or enterprise deployments.

## Wayhall and AIFrameworkHub

AIFrameworkHub is Dhaval's hands-on project for learning AI agent frameworks by building small, practical apps. Wayhall is its public name: one Gradio site with a main hall and a door for each app. The rooms are Stock Lens, Digital Twin, QueryQuest and Mahantai Journal, and one more door leads to UNShaken. Wayhall is live on AWS at https://wayhall.mahantai.com. More rooms using other frameworks, such as LangChain and LangGraph, are planned and not built yet. Code: https://github.com/dhaval-mistry/AIFrameworkHub

## Stock Lens

Stock Lens researches one company from its ticker symbol. It uses CrewAI with five specialist agents, DeepSeek V3.2 on AWS Bedrock, and AWS AgentCore Web Search. Financial, market and risk research run at the same time. Python, not the model, checks the evidence, calculates the scores and assembles the report. What it teaches: agent workflows, guardrails, structured output and cost limits. It is not investment advice. It was earlier called Stock Picker.

## Digital Twin

The Digital Twin answers questions about Dhaval's career, skills, projects, articles and videos. It uses retrieval-augmented generation (RAG): Amazon Titan embeddings find matching passages in a local index, and a chat model answers from them. It can email Dhaval when a visitor wants to connect or asks something it cannot answer. What it teaches: embeddings, semantic search, grounded prompts and tool calling. It began in the AIAgents repository and is now a room in Wayhall.

## QueryQuest

QueryQuest turns a question into a researched article with clickable sources. A Planner writes search queries, a Search step collects evidence, and a Writer produces the article. There are two versions: one uses the OpenAI Agents SDK with GPT, the other uses Claude on Amazon Bedrock with AWS web search. The AWS version is live as a room in Wayhall. Try it: https://wayhall.mahantai.com/query-quest Code: https://github.com/dhaval-mistry/AIFrameworkHub (original version: https://github.com/dhaval-mistry/QueryQuest)

## UNShaken Smart Coach

UNShaken Smart Coach is a collaborative learning project: a web app to plan workouts, log every set and follow body numbers such as weight, body fat and waist. It is live at https://unshaken.mahantai.com, and anyone can sign in with Google. It uses React, FastAPI and PostgreSQL in Docker on AWS, with nightly backups, and logs, metrics and traces in Grafana Cloud. AI coaching and nutrition features are planned and not built yet. Code: https://github.com/dhaval-mistry/unshaken-smart-coach

## Happy Wallet Bank: Grafana observability

Happy Wallet Bank is a made-up banking app used to learn observability. It follows one customer action from a React page through FastAPI to PostgreSQL, using OpenTelemetry, Grafana, Loki, Prometheus, Tempo and Alloy. All customers and accounts are synthetic. Code: https://github.com/dhaval-mistry/grafana-poc

## Azure AI inference and search

Dhaval has hands-on experience with Azure AI inference and Azure AI Search. Examples from his personal projects, whose code is private:

- Calling a GPT model hosted on Azure from Python through Microsoft Foundry, and checking the response and token usage.
- Searching software incidents with Azure AI Search: keyword search and vector search, with embeddings and HNSW, on made-up data.
- Creating the Azure resources with Bicep: validate, preview, then deploy.

These are a few examples of his wider Azure work, which also includes payment modernization on Azure at work, Microsoft Azure certifications and a series of Azure AI agent projects.

## Azure AI agent series

A set of small Python projects built while studying Azure AI. Each one teaches one idea:

- Azure AI Search, embeddings and RAG: https://github.com/dhaval-mistry/FirstAzureAIProject
- Calling REST APIs with tools: https://github.com/dhaval-mistry/AzureAI-AiAgentWithRestAPIIntegration
- Model Context Protocol (MCP) tools: https://github.com/dhaval-mistry/AzureAI-AIAgentWithMCPTools
- Short-term memory with Redis: https://github.com/dhaval-mistry/AzureAI-AiAgentWithShortTermMemory-Redis
- Long-term memory with Cosmos DB: https://github.com/dhaval-mistry/AzureAI-AiAgentWithLongTermMemory-CosmosDB
- Tracing with OpenTelemetry: https://github.com/dhaval-mistry/AzureAI-AIAgentWithOpenTelemetry
- Sequential and concurrent agents: https://github.com/dhaval-mistry/AzureAI-MultiAgent-Sequential-ConcurrentPattern
- Agent handoff: https://github.com/dhaval-mistry/AzureAI-MultiAgentHandOffPattern
- Manager (Magentic) pattern: https://github.com/dhaval-mistry/AzureAI-MultiAgentMagenticPattern
