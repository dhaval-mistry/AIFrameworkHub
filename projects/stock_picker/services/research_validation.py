"""Local research preparation, not a fact generator or an LLM repair loop."""

import json
import re
from copy import deepcopy
from typing import get_args

from pydantic import TypeAdapter, ValidationError


def unknown_parameter(model, reason):
    """Null metadata expresses rejected/omitted information, never inferred facts."""
    data = dict.fromkeys(model.model_fields)
    data.update(
        status="UNVERIFIED",
        value=None,
        evidence_ids=[],
        reason="Python validation: " + reason,
    )
    return data


def financial_compatibility_errors(fields):
    """The same rules serve strict models and conservative quarantine.

    With ambiguous statement signatures there is no evidence-based winner.
    Exclude that group rather than selecting the first or majority signature.
    Unrelated parameters (for example valuation) remain usable.
    """
    errors = {}

    def bad(keys, reason):
        for key in keys:
            errors.setdefault(key, []).append(reason)

    flow_keys = ("F01", "F02", "F03", "F04", "F05", "F08", "F09")
    flows = {k: fields[k] for k in flow_keys if fields[k].status == "AVAILABLE"}
    for key, p in flows.items():
        if p.period_type not in {"quarter", "annual", "TTM"}:
            bad(
                [key],
                "Reported actuals require quarter, annual or TTM, not forecast/instant.",
            )
    for key, allowed in (("F10", {"instant", "TTM"}), ("F11", {"instant", "forecast"})):
        if fields[key].status == "AVAILABLE" and fields[key].period_type not in allowed:
            bad([key], "Incorrect valuation period type.")
    signatures = {
        (p.period_start, p.period_end, p.period_type, p.basis, p.currency)
        for p in flows.values()
    }
    if len(signatures) > 1:
        bad(
            flows,
            "Incompatible financial reporting periods, currency or GAAP basis; no signature inferred.",
        )
    if (
        fields["F08"].status == "AVAILABLE"
        and fields["F08"].measure != "free_cash_flow"
    ):
        bad(["F08"], "Operating cash flow cannot be substituted for free cash flow.")
    for key, unit in {
        "F01": "millions",
        "F02": "percent",
        "F03": "millions",
        "F04": "percent",
        "F05": "percent",
        "F06": "millions",
        "F07": "millions",
        "F08": "millions",
        "F09": "per_share",
        "F10": "ratio",
        "F11": "ratio",
    }.items():
        if fields[key].status == "AVAILABLE" and fields[key].unit != unit:
            bad([key], f"Incorrect unit; expected {unit}.")
    balances = {k: fields[k] for k in ("F06", "F07") if fields[k].status == "AVAILABLE"}
    if len({(p.period_end, p.currency, p.basis) for p in balances.values()}) > 1:
        bad(balances, "Balance-sheet values must share an instant, currency and basis.")
    for key, p in balances.items():
        if p.period_type != "instant":
            bad([key], "Balance-sheet values require an instant.")
        if len(signatures) == 1 and flows:
            flow = next(iter(flows.values()))
            if (p.period_end, p.currency, p.basis) != (
                flow.period_end,
                flow.currency,
                flow.basis,
            ):
                bad([key], "Balance-sheet and statement periods must match for ratios.")
    return errors


def prepare_research_payload(raw, model, stage):
    """Prepare only known parameters; extra fields and identity shapes fail closed.

    Called by output-model before validators, including Bedrock's native
    model_validate call. Strict leaf validators still own types/metadata.
    Contextual evidence checks belong to the guard, not an unscoped constructor.
    """
    from projects.stock_picker.runtime_context import record_research_validation

    data = deepcopy(raw)
    issues = []

    def issue(action, path, reason, original):
        issues.append(
            {
                "action": action,
                "path": path,
                "reason": reason,
                "original_json": json.dumps(original, default=str),
            }
        )

    def reject(path, reason):
        issue("rejected", path, reason, raw)
        record_research_validation(stage, raw, issues)
        raise ValueError(f"{stage} / {path}: {reason}")

    if not isinstance(data, dict):
        reject("output", "Expected a JSON object.")
    if set(data) - set(model.model_fields) or set(model.model_fields) - set(data):
        reject("output", "Missing or undefined envelope fields.")
    if not isinstance(data.get("companies"), list):
        reject("companies", "Expected a company list.")
    for name, field in model.model_fields.items():
        if name == "companies":
            continue
        try:
            TypeAdapter(field.rebuild_annotation()).validate_python(data[name])
        except ValidationError as exc:
            reject(name, "; ".join(e["msg"] for e in exc.errors(include_input=False)))
    company_model = get_args(model.model_fields["companies"].annotation)[0]
    for number, company in enumerate(data["companies"]):
        if not isinstance(company, dict) or set(company) - set(
            company_model.model_fields
        ):
            reject(f"companies[{number}]", "Malformed company or undefined fields.")
        if stage != "discovery" and (
            not isinstance(company.get("ticker"), str) or not company["ticker"].strip()
        ):
            reject(f"companies[{number}].ticker", "Missing company identity.")
        ticker = company.get("ticker", f"candidate[{number}]")
        parsed = {}
        for key, field in company_model.model_fields.items():
            if not re.fullmatch(r"[DFMR]\d+", key):
                continue
            original = deepcopy(company.get(key))
            value = deepcopy(original)
            if (
                isinstance(value, dict)
                # Only recognized string statuses authorize normalization.
                # Lists/dicts must reach strict validation and diagnostics,
                # rather than crashing set membership before quarantine.
                and isinstance(value.get("status"), str)
                and value.get("status") in {"UNAVAILABLE", "UNVERIFIED"}
                and value.get("value") is not None
            ):
                value["value"] = None
                issue(
                    "normalized",
                    f"{ticker}.{key}",
                    "Explicitly unknown value discarded; status/reason/evidence IDs preserved.",
                    original,
                )
            if stage == "discovery":
                if key not in company:
                    reject(
                        f"{ticker}.{key}",
                        "Missing Discovery parameter; no identities inferred.",
                    )
                try:
                    TypeAdapter(field.annotation).validate_python(value)
                except ValidationError as exc:
                    reject(
                        f"{ticker}.{key}",
                        "; ".join(e["msg"] for e in exc.errors(include_input=False)),
                    )
                company[key] = value
                continue
            if key not in company:
                reason = "Predefined parameter not supplied by the agent; unverified, not a research finding."
                issue("quarantined", f"{ticker}.{key}", reason, None)
                value = unknown_parameter(field.annotation, reason)
            try:
                parameter = TypeAdapter(field.annotation).validate_python(value)
            except ValidationError as exc:
                if any(e["type"] == "extra_forbidden" for e in exc.errors()):
                    reject(f"{ticker}.{key}", "Undefined parameter/finding fields.")
                reason = "; ".join(
                    f"{'.'.join(map(str, e['loc'])) or key}: {e['msg']}"
                    for e in exc.errors(include_input=False)
                )
                value = unknown_parameter(field.annotation, reason)
                parameter = TypeAdapter(field.annotation).validate_python(value)
                issue("quarantined", f"{ticker}.{key}", reason, original)
            company[key] = parameter.model_dump(mode="json")
            parsed[key] = parameter
        if stage == "financial":
            for key, reasons in financial_compatibility_errors(parsed).items():
                reason = "; ".join(reasons)
                issue("quarantined", f"{ticker}.{key}", reason, company[key])
                company[key] = unknown_parameter(type(parsed[key]), reason)
    record_research_validation(stage, raw, issues)
    return data


def research_json_text(text):
    """Decode one object, optionally bounded by a single formatting wrapper.

    Never repair JSON tokens or pick among multiple candidates. Native tool
    arguments/reasoning text are not research envelopes and remain untouched.
    """

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    candidate = text.strip()
    fences = list(re.finditer(r"```(?:json)?\s*([\s\S]*?)```", candidate))
    if fences:
        if len(fences) != 1:
            raise ValueError("Multiple JSON blocks are ambiguous.")
        outside = candidate[: fences[0].start()] + candidate[fences[0].end() :]
        if any(c in outside for c in "{}[]`"):
            raise ValueError("Additional JSON/formatting outside the block.")
        candidate = fences[0].group(1).strip()

    def constant(value):
        raise ValueError(f"Non-standard JSON constant: {value}")

    decoder = json.JSONDecoder(object_pairs_hook=pairs, parse_constant=constant)
    start = candidate.find("{")
    if start < 0:
        raise ValueError("No research JSON object.")
    value, end = decoder.raw_decode(candidate, start)
    if any(c in candidate[:start] + candidate[end:] for c in "{}[]`"):
        raise ValueError("Multiple or incomplete JSON objects.")
    if not isinstance(value, dict) or not {
        "research_date",
        "industry",
        "companies",
    } <= set(value):
        raise ValueError("Not a research envelope.")
    return candidate[start:end]


def prepare_qualitative_payload(raw):
    """Reject an individual score, never its evidence obligations or other scores."""
    from math import isfinite

    from pydantic import StrictFloat

    from projects.stock_picker.models.common import ResearchParameter
    from projects.stock_picker.runtime_context import record_research_validation

    if not isinstance(raw, dict):
        return raw
    data = deepcopy(raw)
    issues = []

    def reject(category, reason):
        record_research_validation(
            "qualitative",
            raw,
            [
                {
                    "action": "rejected",
                    "path": category,
                    "reason": reason,
                    "original_json": json.dumps(raw, default=str),
                }
            ],
        )
        raise ValueError(f"{category}: {reason}")

    for category in ("competitive_advantage", "risk_profile"):
        original = data.get(category)
        if not isinstance(original, dict) or set(original) - {
            "status",
            "value",
            "reason",
            "evidence_ids",
        }:
            reject(category, "Missing/malformed judgment or undefined fields.")
        status = original.get("status")
        ids = original.get("evidence_ids")
        if not isinstance(status, str) or status not in {
            "AVAILABLE",
            "UNAVAILABLE",
            "UNVERIFIED",
        }:
            reject(category, "Invalid availability status.")
        if (
            not isinstance(ids, list)
            or any(not isinstance(k, str) or not k.strip() for k in ids)
            or len(ids) != len(set(ids))
        ):
            reject(category, "Malformed evidence IDs.")
        if original.get("reason") is not None and not isinstance(
            original["reason"], str
        ):
            reject(category, "Malformed explanation type; expected text or null.")
        candidate = deepcopy(original)
        # Test the existing numerical cleanup without replacing it: its field
        # validator still logs and preserves valid unknown judgments unchanged.
        value = candidate.get("value")
        if (
            status != "AVAILABLE"
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        ):
            candidate["value"] = None
        try:
            parameter = ResearchParameter[StrictFloat].model_validate(candidate)
            if not parameter.reason or not parameter.reason.strip():
                raise ValueError("Missing qualitative explanation.")
            if status == "AVAILABLE" and (
                not isfinite(parameter.value) or not 0 <= parameter.value <= 100
            ):
                raise ValueError("Score must be finite and between 0 and 100.")
        except ValueError as exc:
            reason = (
                "; ".join(e["msg"] for e in exc.errors(include_input=False))
                if isinstance(exc, ValidationError)
                else str(exc)
            )
            explanation = original.get("reason")
            # Keep original textual references visible to authorization even
            # when their associated score is rejected. Never launder citations.
            if isinstance(explanation, str):
                reason += " Original explanation: " + explanation
            data[category] = {
                "status": "UNVERIFIED",
                "value": None,
                "evidence_ids": ids,
                "reason": "Python validation: " + reason,
            }
            issues.append(
                {
                    "action": "quarantined",
                    "path": f"{raw.get('ticker', 'unknown')}.{category}",
                    "reason": reason,
                    "original_json": json.dumps(original, default=str),
                }
            )
    record_research_validation("qualitative", raw, issues)
    return data
