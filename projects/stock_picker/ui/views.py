"""Run, progress and report data turned into HTML for the Stock Picker room.

No Gradio here: each function takes plain data and returns an HTML string, so
it can be tested directly. Company names, tickers, narrative, reasons, source
titles and URLs come from models or the web, so every value passes through
``_e`` (HTML escaping) and only ``http``/``https`` sources become links.

Scores are shown exactly as Python scoring produced them. A missing value is
shown as "Unknown", never as 0, and companies are ranked only against others
in the same ``ranking_group`` (scored on the same categories).
"""

import re
from collections.abc import Iterable
from html import escape
from urllib.parse import urlparse

from projects.stock_picker.ui.progress import Progress
from projects.stock_picker.ui.runs import FAILURE_NOTE, Run
from projects.stock_picker.ui.workflow import COLUMNS, REPORT, STEPS, Step

STATUS_LABELS = {
    "waiting": "Waiting",
    "working": "Working",
    "done": "Done",
    "failed": "Failed",
    "skipped": "Skipped",
    "stopped": "Stopped",
    "factual": "Factual report",
}
SUBTITLES = {
    "running": "Researching now",
    "report": "Your report is ready",
    "factual": "Your factual report is ready",
    "no_companies": "No companies found",
    "failed": "Stopped early",
}
SETUP_SUBTITLE = "Researches companies in one industry and scores them on evidence"

CATEGORIES = {
    "financial_strength": "Financial strength",
    "growth_potential": "Growth",
    "valuation": "Valuation",
    "competitive_advantage": "Advantage",
    "risk_profile": "Risk profile",
}
# Plain names for the fixed research parameters (see crew.jsonc).
DISCOVERY_LABELS = {
    "D01": "Company name",
    "D02": "Ticker",
    "D03": "Exchange",
    "D04": "Industry",
    "D05": "Business description",
    "D06": "Industry relevance",
}
FINANCIAL_LABELS = {
    "F01": "Revenue",
    "F02": "Revenue growth, year over year",
    "F03": "Net income",
    "F04": "Gross margin",
    "F05": "Operating margin",
    "F06": "Total debt",
    "F07": "Cash and equivalents",
    "F08": "Free cash flow",
    "F09": "Earnings per share",
    "F10": "Price to earnings",
    "F11": "Forward price to earnings",
}
MARKET_LABELS = {
    "M01": "Industry outlook",
    "M02": "Recent developments",
    "M03": "Competitive position",
    "M04": "Major competitors",
    "M05": "Competitive advantages",
    "M06": "Growth opportunities",
    "M07": "Market sentiment",
}
RISK_LABELS = {
    "R01": "Financial risks",
    "R02": "Competitive risks",
    "R03": "Regulatory risks",
    "R04": "Geopolitical risks",
    "R05": "Operational risks",
    "R06": "Valuation risks",
    "R07": "Technology risks",
}
# Python's checks set a value aside with "Python validation: F01: Value
# error, <rule>". These say the same rule in plain words.
SET_ASIDE = "A value was found but set aside: "
CHECK_WORDING = {
    "Flow metrics need a reporting period start.": (
        "the source gave no start date for its reporting period, so it could "
        "not be safely compared with other figures."
    ),
    "Publication date cannot precede period end.": (
        "it was dated as published before its period ended."
    ),
    "Reporting period start cannot follow its end.": (
        "its reporting period dates were in the wrong order."
    ),
    "Available financial values require a currency.": "no currency was given.",
    "Financial values must be finite.": "it was not a usable number.",
}
CHECK_PREFIX = re.compile(
    r"^Python validation:\s*(?:[DFMR]\d{2}:\s*)?(?:Value error,\s*)?"
)
LIMITATION_LINE = re.compile(r"^(\S+) ([DFMR]\d{2}): (UNAVAILABLE|UNVERIFIED): (.*)$")
LIMITATIONS_NOTE = (
    "These items had no approved evidence behind them. They are left out of the "
    "scores, never counted as 0."
)
SCORES_NOTE = (
    "Coverage is how much of the score had evidence behind it. Below the minimum, "
    "a company isn't scored. Only companies with the same categories available "
    "are ranked against each other. A higher risk profile score means lower risk."
)


def _e(value) -> str:
    """Escape any value for HTML text or attributes."""
    return escape(str(value), quote=True)


def plain_reason(reason: str | None) -> str:
    """A reason an item is unknown, in plain words.

    Reasons the researcher wrote are kept as they are. Reasons from Python's
    checks lose their internal codes and say which rule set the value aside.
    """
    reason = (reason or "").strip()
    if not reason.startswith("Python validation:"):
        return reason or "No reason was recorded."
    rule = CHECK_PREFIX.sub("", reason)
    return SET_ASIDE + CHECK_WORDING.get(rule, f"it did not pass the checks ({rule})")


def _label(key: str) -> str:
    for labels in (DISCOVERY_LABELS, FINANCIAL_LABELS, MARKET_LABELS, RISK_LABELS):
        if key in labels:
            return labels[key]
    return key


def _number(value) -> str:
    return "Unknown" if value is None else f"{value:,g}"


def clock(seconds: float | None) -> str:
    """Elapsed time as m:ss, or h:mm:ss after an hour."""
    if seconds is None:
        return ""
    total = max(int(seconds), 0)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def icon(path: str, size: int = 22) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true"><path d="{path}"></path></svg>'
    )


def title_html(subtitle: str = SETUP_SUBTITLE) -> str:
    return (
        '<div class="sp-title"><span class="sp-title-door">'
        '<svg width="38" height="38" viewBox="0 0 24 24" fill="none" '
        'stroke="#FFFFFF" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 20V13M10 20V9M16 20v-6M22 20H2M4 8l6-4 5 3 6-5"></path>'
        f"</svg></span><div><h1>Stock Picker</h1><p>{_e(subtitle)}</p></div></div>"
    )


# ---------------------------------------------------------------- progress


def stage_statuses(run: Run, progress: Progress) -> dict[str, str]:
    """Event statuses, adjusted once the run has ended.

    A step still "working" when the run ended was stopped by the failure. In a
    factual fallback the report task failed, but Python wrote a factual report.
    """
    statuses = dict(progress.statuses)
    if not run.running:
        for name, status in statuses.items():
            if status == "working":
                statuses[name] = "stopped"
        if run.outcome == "factual":
            statuses[REPORT.task_name] = "factual"
    return statuses


def board_summary(statuses: dict[str, str]) -> str:
    """The collapsed label, e.g. "2 of 6 steps done · Working: Finances, Market"."""
    done = sum(status in {"done", "factual"} for status in statuses.values())
    parts = [f"{done} of {len(STEPS)} steps done"]
    for status, word in (
        ("working", "Working"),
        ("failed", "Failed"),
        ("stopped", "Stopped"),
    ):
        names = [step.label for step in STEPS if statuses[step.task_name] == status]
        if names:
            parts.append(f"{word}: {', '.join(names)}")
    return " · ".join(parts)


def _node(step: Step, status: str, progress: Progress) -> str:
    facts = []
    searches = progress.searches.get(step.task_name)
    limit = progress.search_limits.get(step.task_name)
    if searches or (limit and progress.statuses[step.task_name] != "waiting"):
        # Real outgoing searches against this stage's budget, e.g. "3 of 3".
        used = f"{searches or 0} of {limit}" if limit else str(searches)
        facts.append(f"{used} web searches")
    checks = progress.failed_checks.get(step.task_name)
    if checks:
        facts.append(f"{checks} failed check{'s' if checks != 1 else ''}")
    meta = f'<span class="sp-node-meta">{_e(" · ".join(facts))}</span>' if facts else ""
    return (
        f'<div class="sp-node is-{_e(status)}" style="--accent: {step.color}">'
        f'<span class="sp-step-icon">{icon(step.icon)}</span>'
        f'<span class="sp-node-text"><strong>{_e(step.label)}</strong>'
        f"<span>{_e(step.agent)}</span>{meta}</span>"
        f'<span class="sp-pill is-{_e(status)}">{_e(STATUS_LABELS[status])}</span>'
        "</div>"
    )


def board_html(statuses: dict[str, str], progress: Progress) -> str:
    """Four columns; the middle one holds the three steps that run together."""
    columns = []
    for column in COLUMNS:
        nodes = "".join(_node(s, statuses[s.task_name], progress) for s in column)
        if len(column) == 1:
            columns.append(f'<li class="sp-col">{nodes}</li>')
        else:
            columns.append(
                '<li class="sp-col sp-parallel">'
                '<span class="sp-together">At the same time</span>'
                f'<div class="sp-parallel-steps">{nodes}</div></li>'
            )
    return f'<ol class="sp-board" aria-label="Agent workflow">{"".join(columns)}</ol>'


def commentary_summary(progress: Progress) -> str:
    if not progress.activity:
        return "Waiting for the first update"
    latest = progress.activity[-1].text
    return latest if len(latest) <= 90 else latest[:87] + "..."


def commentary_html(progress: Progress, running: bool) -> str:
    """Newest first, so the latest line is always in view."""
    if not progress.found:
        text = (
            "Starting up. Details appear once the run folder is created."
            if running
            else "No progress details were saved for this run."
        )
        return f'<p class="sp-muted">{_e(text)}</p>'
    if not progress.activity:
        return '<p class="sp-muted">Waiting for the first update.</p>'
    items = []
    for line in reversed(progress.activity[-60:]):
        color = line.step.color if line.step else "#B42318"
        who = line.step.agent if line.step else "Run"
        items.append(
            f'<li style="--accent: {color}"><span class="sp-dot" aria-hidden="true">'
            f'</span><time>{_e(clock(line.seconds))}</time><span class="sp-who">'
            f'{_e(who)}</span><span class="sp-said">{_e(line.text)}</span></li>'
        )
    return f'<ol class="sp-feed">{"".join(items)}</ol>'


def run_strip_html(run: Run, progress: Progress) -> str:
    """The run's inputs, elapsed time and observed counts."""
    inputs = run.inputs
    companies = inputs.get("company_count")
    chips = [
        inputs.get("industry", ""),
        f"{companies} compan{'y' if companies == 1 else 'ies'}",
        f"News from {inputs.get('news_days')} days",
        f"{inputs.get('risk_tolerance')} risk",
        f"{inputs.get('investment_horizon')} horizon",
    ]
    counts = [f"Elapsed {clock(run.elapsed())}"]
    if progress.model_calls is not None:
        counts.append(f"Model calls {progress.model_calls} of {progress.call_limit}")
    if progress.found:
        limit = progress.total_search_limit
        searched = progress.total_searches
        counts.append(
            f"Web searches {searched} of {limit}"
            if limit
            else f"Web searches {searched}"
        )
    state, kind = {
        "running": ("Working", "working"),
        "failed": ("Stopped", "failed"),
    }.get(run.outcome, ("Finished", "done"))
    return (
        '<div class="sp-strip">'
        f'<ul class="sp-chips">{"".join(f"<li>{_e(c)}</li>" for c in chips)}</ul>'
        f'<p class="sp-counts"><span class="sp-pill is-{kind}">{state}</span>'
        f"{''.join(f'<span>{_e(c)}</span>' for c in counts)}</p></div>"
    )


# ---------------------------------------------------------------- results


def _paragraphs(text: str) -> str:
    return "".join(
        f"<p>{_e(part.strip())}</p>" for part in str(text).split("\n\n") if part.strip()
    )


def _card(body: str, extra: str = "") -> str:
    return f'<section class="sp-card sp-result{extra}">{body}</section>'


def _details(title: str, body: str) -> str:
    return f"<details><summary>{_e(title)}</summary><div>{body}</div></details>"


def _bullets(items: Iterable[str]) -> str:
    items = [f"<li>{_e(item)}</li>" for item in items]
    return f"<ul>{''.join(items)}</ul>" if items else '<p class="sp-muted">None.</p>'


def _score_row(company, show_rank: bool) -> str:
    scored = company.weighted_score is not None
    name = f"{company.company_name} ({company.ticker})"
    if scored and show_rank and company.rank is not None:
        name = f"{company.rank}. {name}"
    cells = "".join(
        f"<td>{_e(_number(company.scores.get(key)))}</td>" for key in CATEGORIES
    )
    score = (
        f'<td class="sp-score">{_e(_number(company.weighted_score))}</td>'
        if scored
        else '<td class="sp-unscored">Not scored</td>'
    )
    return (
        f'<tr><th scope="row">{_e(name)}</th>{score}{cells}'
        f"<td>{_e(f'{company.coverage:g}%')}</td></tr>"
    )


def _scores_table(companies, show_rank: bool) -> str:
    head = "".join(f"<th scope='col'>{_e(label)}</th>" for label in CATEGORIES.values())
    rows = "".join(_score_row(c, show_rank) for c in companies)
    return (
        '<div class="sp-table-wrap"><table class="sp-scores"><thead><tr>'
        f"<th scope='col'>Company</th><th scope='col'>Score</th>{head}"
        f"<th scope='col'>Coverage</th></tr></thead><tbody>{rows}</tbody></table></div>"
    )


def scores_html(ranking) -> str:
    """One table per comparison group, then any companies that weren't scored."""
    groups: dict[str, list] = {}
    unscored = []
    for company in ranking.company_assessments:
        if company.weighted_score is None or not company.ranking_group:
            unscored.append(company)
        else:
            groups.setdefault(company.ranking_group, []).append(company)
    parts = ['<div class="sp-result-head"><h2>Scores</h2><span>Out of 100</span></div>']
    if len(groups) > 1:
        parts.append(
            '<p class="sp-muted">These companies were scored on different '
            "categories, so each group is ranked separately. There is no overall "
            "order across groups.</p>"
        )
    for group, companies in groups.items():
        companies = sorted(companies, key=lambda c: (c.rank is None, c.rank or 0))
        if len(groups) > 1:
            names = [CATEGORIES.get(key, key) for key in group.split("|")]
            parts.append(f"<h3>Ranked on: {_e(', '.join(names))}</h3>")
        parts.append(_scores_table(companies, show_rank=True))
    if unscored:
        if groups:
            parts.append("<h3>Not scored</h3>")
        parts.append(_scores_table(unscored, show_rank=False))
        for company in unscored:
            reasons = company.reasons or ["No reason was recorded."]
            parts.append(
                f"<p class='sp-muted'><strong>{_e(company.ticker)}:</strong> "
                f"{_e(' '.join(reasons))}</p>"
            )
    parts.append(f'<p class="sp-muted">{_e(SCORES_NOTE)}</p>')
    return _card("".join(parts))


def _financial_value(p) -> str:
    if p.status != "AVAILABLE":
        return f"Unknown. {plain_reason(p.reason)}"
    value, currency = p.value, p.currency or ""
    text = {
        "millions": f"{value:,g} million {currency}".strip(),
        "percent": f"{value:g}%",
        "per_share": f"{value:g} {currency} per share".strip(),
    }.get(p.unit, f"{value:g}")
    if p.period_end:
        text += f" ({p.period_type or 'period'} ending {p.period_end})"
    return text


def _finding_text(value) -> list[str]:
    """Readable lines for a market or risk parameter value."""
    if isinstance(value, str):
        return [value]
    lines = []
    for item in value or []:
        if isinstance(item, str):
            lines.append(item)
        elif hasattr(item, "severity"):  # a risk finding
            lines.append(
                f"{item.severity.capitalize()}: {item.description} "
                f"Impact: {item.potential_impact}"
            )
        elif hasattr(item, "summary"):  # a recent development
            when = f" ({item.event_date})" if item.event_date else ""
            lines.append(f"{item.title}{when}: {item.summary}")
    return lines


def _parameter_rows(company, labels: dict[str, str], financial: bool = False) -> str:
    rows = []
    for key, label in labels.items():
        p = getattr(company, key)
        if financial:
            value = _e(_financial_value(p))
        elif p.status == "AVAILABLE":
            value = _bullets(_finding_text(p.value))
        else:
            value = _e(f"Unknown. {plain_reason(p.reason)}")
        rows.append(f"<tr><th scope='row'>{_e(label)}</th><td>{value}</td></tr>")
    return f"<table class='sp-facts'><tbody>{''.join(rows)}</tbody></table>"


def findings_html(report) -> str:
    """Approved research for each company, plus how each score was worked out."""
    research = report.research
    names = {c.ticker.upper(): c.company_name for c in research.discovery.companies}
    by_ticker = {
        kind: {c.ticker.upper(): c for c in getattr(research, kind).companies}
        for kind in ("financial", "market", "risk")
    }
    assessments = {c.ticker.upper(): c for c in report.ranking.company_assessments}
    parts = []
    for ticker, name in names.items():
        parts.append(f"<h3>{_e(name)} ({_e(ticker)})</h3>")
        for kind, title, labels in (
            ("financial", "Financial figures", FINANCIAL_LABELS),
            ("market", "Market findings", MARKET_LABELS),
            ("risk", "Risk findings", RISK_LABELS),
        ):
            company = by_ticker[kind].get(ticker)
            if company is not None:
                parts.append(f"<h4>{title}</h4>")
                parts.append(_parameter_rows(company, labels, kind == "financial"))
        assessment = assessments.get(ticker)
        if assessment is not None and assessment.score_explanations:
            lines = []
            for key, text in assessment.score_explanations.items():
                if assessment.scores.get(key) is None:
                    # Python still writes its method; there was nothing to apply it to.
                    text = "Unknown: not enough approved figures to score it."
                lines.append(f"{CATEGORIES.get(key, key)}: {text}")
            parts.append("<h4>How the scores were worked out</h4>")
            parts.append(_bullets(lines))
    return "".join(parts)


def limitations_html(report) -> str:
    """Unknown items grouped by company, then the notes from scoring."""
    names = {
        c.ticker.upper(): c.company_name for c in report.research.discovery.companies
    }
    # company -> reason -> item labels, so a shared reason is said once.
    by_company: dict[str, dict[str, list[str]]] = {}
    notes = []
    for item in report.research_limitations:
        match = LIMITATION_LINE.match(item)
        if match is None:
            notes.append(item)
            continue
        ticker, key, _status, reason = match.groups()
        reasons = by_company.setdefault(ticker.upper(), {})
        reasons.setdefault(plain_reason(reason), []).append(_label(key))
    parts = [f"<p class='sp-muted'>{_e(LIMITATIONS_NOTE)}</p>"]
    for ticker, reasons in by_company.items():
        name = names.get(ticker)
        heading = f"{name} ({ticker})" if name else ticker
        lines = [f"{', '.join(labels)}: {reason}" for reason, labels in reasons.items()]
        parts.append(f"<h3>{_e(heading)}</h3>{_bullets(lines)}")
    if notes:
        parts.append(f"<h3>Scoring and coverage notes</h3>{_bullets(notes)}")
    if not by_company and not notes:
        parts.append("<p>Nothing was reported missing.</p>")
    return "".join(parts)


def sources_html(sources) -> str:
    items = []
    for source in sources:
        url = str(source.url or "")
        title = source.title or ""
        # Some pages report a template placeholder (e.g. META_TITLE_QUOTE).
        if not title.strip() or re.fullmatch(r"[A-Z0-9_]+", title.strip()):
            host = urlparse(url).netloc
            title = f"Page on {host}" if host else "Untitled source"
        title = _e(title)
        if url.lower().startswith(("https://", "http://")):
            title = (
                f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">'
                f"{title}</a>"
            )
        facts = [source.evidence_id or ""]
        if source.published_date:
            facts.append(f"published {source.published_date}")
        items.append(
            f"<li>{title} <span class='sp-muted'>"
            f"{_e(' · '.join(f for f in facts if f))}</span></li>"
        )
    return f"<ol class='sp-sources'>{''.join(items)}</ol>" if items else "<p>None.</p>"


def report_html(report) -> str:
    """The AI-written report, or the factual report when commentary failed."""
    narrative = report.narrative
    parts = []
    if narrative is None:
        parts.append(
            _card(
                "<h2>AI commentary is unavailable</h2>"
                f"<p>{_e(report.narrative_failure or '')}</p>"
                "<p>The scores and research below were approved before the "
                "commentary step failed. No new model call was made for this "
                "report.</p>",
                " sp-notice",
            )
        )
    else:
        parts.append(
            _card(
                "<h2>Summary</h2>"
                f"{_paragraphs(narrative.executive_summary)}"
                "<h3>Conclusion</h3>"
                f"{_paragraphs(narrative.expert_conclusion)}"
            )
        )
    parts.append(scores_html(report.ranking))
    analysis = ""
    if narrative is not None:
        for title, text in (
            ("Industry outlook", narrative.industry_outlook),
            ("Financial analysis", narrative.financial_analysis),
            ("Market analysis", narrative.market_analysis),
            ("Risk analysis", narrative.risk_analysis),
        ):
            analysis += f"<h3>{_e(title)}</h3>{_paragraphs(text)}"
    analysis += findings_html(report)
    parts.append(
        _card(
            _details("Financial, market and risk analysis", analysis)
            + _details(
                "What the research couldn't confirm",
                limitations_html(report),
            )
            + _details("Sources", sources_html(report.sources)),
            " sp-more",
        )
    )
    return "".join(parts)


def no_companies_html(status) -> str:
    return _card(
        "<h2>No companies were approved</h2>"
        f"<p>{_e(status.message)}</p>"
        f"<p class='sp-muted'>Industry: {_e(status.industry)}. Requested "
        f"{_e(status.requested_company_count)}, approved 0.</p>"
        "<p>Try another industry, or a longer news window.</p>"
    )


def failure_html(run: Run, statuses: dict[str, str]) -> str:
    finished = [s.label for s in STEPS if statuses.get(s.task_name) == "done"]
    done = (
        f"<p>Finished before it stopped: {_e(', '.join(finished))}.</p>"
        if finished
        else ""
    )
    folder = (
        f"<p class='sp-muted'>Saved run: {_e(run.folder.name)}</p>"
        if run.folder
        else ""
    )
    return _card(
        "<h2>This run didn't finish</h2>"
        f"<p>{_e(run.failure_message or '')}</p><p>{_e(FAILURE_NOTE)}</p>"
        f"{done}{folder}",
        " sp-failed",
    )


def result_html(run: Run, statuses: dict[str, str]) -> str:
    """Everything shown once the run has ended; empty while it is working."""
    outcome = run.outcome
    if outcome == "running":
        return ""
    if outcome == "failed":
        return failure_html(run, statuses)
    if outcome == "no_companies":
        return no_companies_html(run.result)
    return report_html(run.result)
