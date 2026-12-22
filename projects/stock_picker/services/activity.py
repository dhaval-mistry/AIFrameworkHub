"""Readable local activity using existing native events, not a tracing service."""

from datetime import UTC, datetime


class ActivityLog:
    """One flushed, thread-safe stream per artifact run; provider usage is observed."""

    def __init__(self, path, lock, sanitize):
        self.path, self.lock, self.sanitize = path, lock, sanitize
        self.seen_events, self.seen_calls = set(), set()
        self.started_calls, self.failed_calls = set(), set()
        self.completed_tasks, self.failed_tasks = set(), set()
        self.skipped_tasks = {}
        self.guard_attempts, self.guard_failures = 0, 0
        self.calls, self.input_tokens, self.output_tokens = 0, 0, 0
        self.scoring_calls = 0
        self.missing_usage, self.searches, self.blocked = 0, 0, 0
        self.usage = {}
        self.agent_usage = {}
        self.task_usage = {}
        self.approved = set()
        self.companies = "not discovered yet"
        self.started = {}
        self.last_budget = {}

    def write(self, message, actor="execution"):
        with self.lock:
            # No raw prompts, responses or JSON. Known secret values still pass
            # through the same sanitizer as existing technical artifacts.
            line = (
                f"{datetime.now(UTC).isoformat()} [{actor.replace('_', ' ')}] {message}"
            )
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(
                    self.sanitize(line).replace("\r", "").replace("\n", " ") + "\n"
                )
                stream.flush()

    def notice(self, kind, **data):
        actor = data.get("stage", "execution")
        if kind == "llm_budget":
            budget = data["budget"]
            self.write(
                f"LLM allowance {data['action'].upper()}; "
                f"reserved {budget['reserved']}/{budget['limit']}; "
                f"attempted {budget['attempted']}; completed {budget['completed']}; "
                f"failed {budget['failed']}; remaining {budget['remaining']}; "
                f"denied {budget['denied']}. Native inference admissions, not billed HTTP requests.",
                actor,
            )
        elif kind == "factual_fallback":
            self.write(
                "FACTUAL FALLBACK generated; AI-generated expert commentary unavailable. Native narrative task FAILED; approved research and Python Ranking preserved; no new scoring or model call.",
                actor,
            )
        elif kind == "research_validation":
            for issue in data["diagnostics"]:
                self.write(
                    f"{issue['path']}: {issue['action'].upper()}; {issue['reason']}. Original retained in research_validation.jsonl; rejected values are not approved research.",
                    actor,
                )
        elif kind == "research_publication_failed":
            self.write(
                "Task FAILED during publication; no approved snapshot; downstream execution remains blocked.",
                actor,
            )
        elif kind == "task_skipped":
            with self.lock:
                self.skipped_tasks[actor] = data["reason"]
            self.write(
                f"Task SKIPPED; no agent execution; reason {data['reason']}", actor
            )
        elif kind == "company_shortfall":
            self.write(
                f"Requested {data['requested']} companies; approved {data['approved']}; shortfall {data['requested'] - data['approved']}. Use only approved companies."
            )
        elif kind == "qualitative_normalization":
            self.write(
                f"{data['ticker']} {data['category']}: DISCARDED numeric value {data['discarded']} for {data['status']}; normalized to null. Status, reason and evidence IDs preserved. Format cleanup only, not approval or research.",
                "stock_picker",
            )
        elif kind == "scoring":
            with self.lock:
                self.scoring_calls += 1
            self.write(
                f"Python scoring backend invoked #{self.scoring_calls}; no LLM tool request",
                actor,
            )
        elif kind == "scoring_reused":
            self.write("Approved ranking reused; no repeated scoring", actor)
        elif kind == "search_outcome":
            self.write(
                f"Search outcome {data['outcome']}; collected records {data['count']}; "
                f"reused={data['reused']}. Retrieval is not research approval.",
                actor,
            )
        elif kind == "search":
            self.write(
                f"Search query: {data['query']}; allowed domains: {', '.join(data['domains'])}",
                actor,
            )
        elif kind == "budget":
            with self.lock:
                self.searches += 1
                self.last_budget[actor] = data["remaining"]
            self.write(
                f"Outgoing AWS search #{data['number']}; remaining stage budget {data['remaining']}",
                actor,
            )
        elif kind == "empty":
            self.write(
                "Search returned no usable approved evidence; disclose the limitation",
                actor,
            )
        elif kind == "blocked":
            with self.lock:
                self.blocked += 1
            self.write(
                "BLOCKED search: budget exhausted; use collected evidence and disclose gaps",
                actor,
            )
        elif kind == "collected":
            self.write(
                f"COLLECTED {data['evidence_id']}: {data.get('title', '')}; full URL {data['url']}",
                actor,
            )
        elif kind == "rejected":
            self.write(f"REJECTED URL {data['url']}: {data['reason']}", actor)

    def snapshot(self, name, result, invalidated):
        self.approved.difference_update(invalidated)
        self.approved.add(name)
        data = result.model_dump(mode="json")
        companies = data.get("companies", data.get("shortlisted_companies", []))
        if name == "find_trending_companies":
            self.companies = (
                ", ".join(
                    f"{getattr(c, 'company_name', 'Unknown')} ({c.ticker})"
                    for c in result.companies
                )
                or "none; limitations disclosed"
            )
            self.write("Discovered companies: " + self.companies, name)
            self.write(
                "Stock Picker WAITING for Financial, Market and Risk approval", name
            )
        self.write("Validation APPROVED; companies: " + self.companies, name)
        from projects.stock_picker.runtime_context import resolve_evidence
        from projects.stock_picker.services.research_contracts import (
            evidence_ids,
            parameters,
        )

        for company in getattr(result, "companies", []):
            for key, p in parameters(company).items():
                self.write(
                    f"{company.ticker} {key}: {p.status}; {p.reason or 'supported value'}",
                    name,
                )
        for key in sorted(evidence_ids(result)):
            record = resolve_evidence(key)
            self.write(
                f"CITED in approved research {key}: {record['url']}; {record.get('title', '')}; published {record.get('publishedAt') or record.get('published_date') or 'unavailable'}",
                name,
            )
        for company in getattr(result, "company_assessments", []):
            self.write(
                f"{company.company_name} ({company.ticker}): {company.assessment_status}; coverage {company.coverage:g}%; missing categories {', '.join(company.missing_categories) or 'none'}; score {company.weighted_score}; group {company.ranking_group}; rank {company.rank}; reasons {'; '.join(company.reasons) or 'none'}",
                name,
            )
        if name == "generate_final_report":
            self.write(
                "Report assembly completed; JSON and Markdown preserve Python-owned data",
                name,
            )

        if (
            name in {"research_financials", "analyze_market", "evaluate_risks"}
            and {"research_financials", "analyze_market", "evaluate_risks"}
            <= self.approved
        ):
            self.write(
                "All three research tasks APPROVED; Stock Picker synchronization barrier satisfied",
                name,
            )

        def citations(value):
            if isinstance(value, dict):
                if "url" in value:
                    self.write(
                        f"CITED in approved research {value.get('evidence_id') or 'legacy collected URL'}: {value['url']}",
                        name,
                    )
                for child in value.values():
                    citations(child)
            elif isinstance(value, list):
                for child in value:
                    citations(child)

        citations(data)
        if name in {"hybrid_scoring", "rank_companies", "generate_final_report"}:
            for company in companies:
                self.write(
                    f"{company.get('company_name')} ({company.get('ticker')}): category scores {'; '.join(str(k) + '=' + str(v) for k, v in company.get('scores', {}).items())}; weighted score {company.get('weighted_score')}; rank {company.get('rank')}",
                    name,
                )
            for ticker, reasons in data.get("excluded_companies", {}).items():
                self.write(f"EXCLUDED {ticker}: {'; '.join(reasons)}", name)
        if invalidated:
            self.write(
                "Dependent approvals invalidated if present: " + ", ".join(invalidated),
                name,
            )

    def event(self, record):
        with self.lock:
            identity = record.get("event_id")
            if identity and identity in self.seen_events:
                return
            if identity:
                self.seen_events.add(identity)
            task = record.get("task_name", "unattributed task")
            role = record.get("agent_role", "unattributed agent")
            actor = f"{task} / {role}"
            kind = record["type"]
            if kind in {"task_started", "agent_execution_started"}:
                self.started[(kind, record.get("task_id"), role)] = record["timestamp"]
                self.write(
                    f"{kind.replace('_', ' ').capitalize()}; timestamp {record['timestamp']}; assigned companies: {self.companies}",
                    actor,
                )
                if task in {"research_financials", "analyze_market", "evaluate_risks"}:
                    self.write(
                        "Parallel research active; Stock Picker remains WAITING for all three approvals",
                        actor,
                    )
            elif kind in {"task_completed", "agent_execution_completed"}:
                if kind == "task_completed":
                    self.completed_tasks.add(task)
                started = self.started.get(
                    (kind.replace("completed", "started"), record.get("task_id"), role)
                )
                duration = (
                    (
                        datetime.fromisoformat(record["timestamp"])
                        - datetime.fromisoformat(started)
                    ).total_seconds()
                    if started
                    else None
                )
                self.write(
                    f"{kind.replace('_', ' ').capitalize()}; timestamp {record['timestamp']}; duration {duration if duration is not None else 'unavailable'} seconds",
                    actor,
                )
            elif kind == "llm_guardrail_completed":
                self.guard_attempts += 1
                self.guard_failures += not record.get("success", False)
                self.write(
                    f"Guardrail {'PASS' if record.get('success') else 'FAIL'}; retry {record.get('retry_count', 'unavailable')}; {self.reason(record.get('error', ''))}",
                    actor,
                )
            elif kind == "tool_usage_finished" and str(
                record.get("output", "")
            ).startswith("Ranking is already approved."):
                self.write(
                    "Scoring attempt BLOCKED: Ranking is already approved; reuse it for reporting",
                    actor,
                )
            elif kind == "llm_call_started":
                if record.get("call_id"):
                    self.started_calls.add(record["call_id"])
                self.write(
                    f"LLM call started {record.get('call_id', 'ID unavailable')}", actor
                )
            elif kind in {
                "task_failed",
                "agent_execution_error",
                "tool_usage_error",
                "llm_call_failed",
            }:
                if kind == "task_failed":
                    self.failed_tasks.add(task)
                if kind == "llm_call_failed":
                    self.failed_calls.add(record.get("call_id", record.get("event_id")))
                self.write(
                    f"{kind.replace('_', ' ').capitalize()}: {self.reason(record.get('error', 'reason unavailable'))}",
                    actor,
                )
            elif kind == "llm_call_completed":
                call = record.get("call_id") or record.get("event_id")
                if not call or call in self.seen_calls:
                    return
                self.seen_calls.add(call)
                self.calls += 1
                self.usage.setdefault(actor, [0, 0, 0])[2] += 1
                self.agent_usage.setdefault(role, [0, 0, 0])[2] += 1
                self.task_usage.setdefault(task, [0, 0, 0])[2] += 1
                usage = record.get("usage")
                if (
                    isinstance(usage, dict)
                    and isinstance(
                        usage.get("inputTokens", usage.get("prompt_tokens")), int
                    )
                    and isinstance(
                        usage.get("outputTokens", usage.get("completion_tokens")), int
                    )
                ):
                    incoming = (
                        usage.get("inputTokens", usage.get("prompt_tokens", 0)) or 0
                    )
                    outgoing = (
                        usage.get("outputTokens", usage.get("completion_tokens", 0))
                        or 0
                    )
                    self.input_tokens += incoming
                    self.output_tokens += outgoing
                    item = self.usage.setdefault(actor, [0, 0, 0])
                    item[0] += incoming
                    item[1] += outgoing
                    for group, key in (
                        (self.agent_usage, role),
                        (self.task_usage, task),
                    ):
                        totals = group.setdefault(key, [0, 0, 0])
                        totals[0] += incoming
                        totals[1] += outgoing
                    self.write(
                        f"Estimated cumulative LLM USD {self.input_tokens * 0.62 / 1000000 + self.output_tokens * 1.85 / 1000000:.6f}; search USD {self.searches * 0.007:.6f} before credits",
                        actor,
                    )
                    self.write(
                        f"LLM call {call}: provider-reported input {incoming}, output {outgoing}, total {incoming + outgoing}; cumulative {self.input_tokens + self.output_tokens}; calls {self.calls}",
                        actor,
                    )
                else:
                    self.missing_usage += 1
                    self.write(
                        f"LLM call {call}: token usage unavailable; calls {self.calls}",
                        actor,
                    )

    @staticmethod
    def reason(error):
        # Schema exceptions may contain generated output/prompts. Keep the
        # summary and citation rejections, never dump their input payloads.
        lines = str(error).splitlines()
        rejected = [
            line
            for line in lines
            if "Rejected citation " in line or "Rejected URL " in line
        ]
        return (
            "; ".join(rejected)
            if rejected
            else (
                lines[0].split("input_value=")[0][:500]
                if lines
                else "reason unavailable"
            )
        )

    def finish(self, outcome, approved, failure, *, factual_fallback=False):
        self.write(
            f"Python scoring backend invocations {self.scoring_calls}; distinct from native model tool-call counts"
        )
        self.write(
            f"Completed tasks: {', '.join(sorted(self.completed_tasks - self.failed_tasks)) or 'none recorded'}; failed tasks: {', '.join(sorted(self.failed_tasks)) or 'none recorded'}; guard attempts {self.guard_attempts}, guard failures {self.guard_failures}"
        )
        self.write(f"Skipped tasks: {self.skipped_tasks or 'none'}")
        self.write(
            f"Native LLM calls started {len(self.started_calls)}, completed {self.calls}, failed {len(self.failed_calls)}; uncompleted/failed usage unavailable"
        )
        self.write(
            f"Execution {outcome}; approved snapshots {', '.join(approved) or 'none'}; failure {self.reason(failure) if failure else 'none'}"
        )
        for actor, (incoming, outgoing, calls) in self.usage.items():
            self.write(
                f"Reported totals: input {incoming}, output {outgoing}, total {incoming + outgoing}; completed LLM calls {calls}; missing usage excluded from known token totals",
                actor,
            )
        for category, group in (("agent", self.agent_usage), ("task", self.task_usage)):
            for name, (incoming, outgoing, calls) in group.items():
                self.write(
                    f"Total per {category} {name}: known reported input {incoming}, output {outgoing}, total {incoming + outgoing}, calls {calls}"
                )
        llm = self.input_tokens * 0.62 / 1000000 + self.output_tokens * 1.85 / 1000000
        self.write(
            f"Final reported input {self.input_tokens}, output {self.output_tokens}, total {self.input_tokens + self.output_tokens}; LLM calls {self.calls}; calls missing usage {self.missing_usage}; outgoing searches {self.searches}; blocked {self.blocked}"
        )
        self.write(
            f"ESTIMATED USD LLM {llm:.6f}, search {self.searches * 0.007:.6f}, combined {llm + self.searches * 0.007:.6f}; assumptions DeepSeek US standard $0.62/$1.85 per million input/output, search $7/1000 before free allowance/credits; not AWS billing. Missing usage/in-flight requests may add cost."
        )
        self.write(
            f"Artifacts: {self.path.parent}; final report availability is recorded separately from native task approval"
        )

        if "generate_final_report" in approved or factual_fallback:
            self.write(
                f"Final report JSON: {self.path.parent / '06_final_report.json'}; Markdown: {self.path.parent / '06_final_report.md'}"
            )
        else:
            self.write(
                "Final report JSON and Markdown unavailable: no approved final report"
            )
