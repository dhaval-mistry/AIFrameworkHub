# Data sources

[Project overview](../README.md) - [Design](DESIGN.md) - [Roadmap](ROADMAP.md)

## Selection status

All providers remain under evaluation. SEC EDGAR is the proposed primary financial source; no search or market-data provider is selected. No providers were called or accounts created during documentation review.

Findings/prices below were recorded on **2026-12-06**, not revalidated during this refactor. Recheck pricing, availability and terms before implementation.

## Web search and financial data

### Tavily

- Research-oriented search/extraction; published free tier is 1,000 credits/month and pay-as-you-go is $0.008/credit at review.
- Endpoint/depth determines credits; a credit is not necessarily one research call. [Official pricing](https://www.tavily.com/pricing).

**Evaluate next:** Trial dated news, source quality and per-run credit accounting; candidate default for a small prototype.

### Serper

- Search/news results and a published 2,500-query free offer; do not treat the offer as a recurring allowance.
- Often requires separate page retrieval/validation. [Official site](https://serper.dev/).

**Evaluate next:** Compare the same sample industries against Tavily, including extraction overhead and current paid plans.

### AWS-native

- Bedrock Web Search is model/API specific; inspected docs describe a Responses route, whereas installed CrewAI native Bedrock uses Converse.
- AWS also documents an AgentCore search connector, which adds service setup.
- Neither is automatically available as a CrewAI search tool. [Bedrock search](https://docs.aws.amazon.com/bedrock/latest/userguide/web-search.html), [AgentCore connector](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-target-connector-web-search-tool.html).

**Evaluate next:** Verify exact endpoint, model, Ohio availability, IAM, pricing and bounded usage. Retrieved AWS pages differed on endpoint support, so require a direct compatibility experiment. Defer AgentCore if it adds unnecessary infrastructure.

### SEC EDGAR

- Official submissions and extracted XBRL APIs require no API key.
- Good primary financial evidence, not a live quote feed; company-specific tags and period normalization need care. [SEC APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).

**Evaluate next:** Recommended financial source subject to prototype mapping. Identify the client with a configured contact User-Agent; throttle and cache under SEC fair access (currently no more than 10 requests/second in aggregate). [SEC developer guidance](https://www.sec.gov/about/developer-resources).

### Market data

- Unselected.
- Needed for dated prices, market cap and comparable valuation ratios not supplied by SEC alone.

**Evaluate next:** Compare a small licensed API shortlist for US listings, timestamps, fundamentals, split handling, usage/redistribution terms and cost. Without it, disclose unavailable valuation and withhold complete rankings under the proposed scoring policy.

AWS-native search must remain compatible with the approved Claude model family; do not silently select a different LLM to obtain search support.

## Evidence rules

- Retain URLs, publishers, retrieval times and publication/reporting dates.
- Treat search snippets as leads; verify financial figures against underlying sources.
- Separate reported facts, Python-derived metrics and AI interpretation.
- Label older context and unknown publication dates; do not count them as recent news.
- Compare matching units/periods. Do not mix annual, quarterly and trailing-twelve-month figures without valid conversion.
- Preserve amendments and conflicts; resolve against the relevant filing, not the most favorable value.
- News lookback does not limit financial history. Label quote timestamps and market-data delay.
- An old SEC filing does not verify a current ticker/exchange listing.

## Provider decision gate

Use the same small industry sample for Tavily, Serper and AWS-native evaluation. Compare relevance, dates, citations, coverage, request control, total cost, licensing and data handling. Select one search provider; do not silently enable a paid fallback.

Adapters return structured evidence, cap result sizes, enforce timeouts and record billed units. See [evidence records](DESIGN.md#evidence-records), [execution controls](DESIGN.md#execution-controls) and [scoring](DESIGN.md#scoring).
