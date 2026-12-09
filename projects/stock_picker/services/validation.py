
"""Business validation rules independent of AI frameworks."""

from datetime import date

from ..models.company import CompanyDiscoveryResult


def validate_company_discovery(
    result: CompanyDiscoveryResult,
    expected_date: date,
    company_count: int,
) -> list[str]:
    """Validate company discovery against business requirements.

    Return a list of validation errors.
    An empty list indicates successful validation.
    """

    errors: list[str] = []

    # Ensure the research uses the correct runtime date.
    if result.research_date != expected_date:
        errors.append(
            f"Research date must be {expected_date}."
        )

    # Do not exceed the requested number of companies.
    if len(result.companies) > company_count:
        errors.append(
            f"Return no more than {company_count} companies."
        )

    tickers: set[str] = set()

    for company in result.companies:
        ticker = company.ticker.strip().upper()

        # Reject missing ticker symbols.
        if not ticker:
            errors.append("Company ticker cannot be empty.")
            continue

        # Prevent duplicate companies.
        if ticker in tickers:
            errors.append(f"Duplicate company ticker: {ticker}")

        tickers.add(ticker)

        # Verify basic supporting evidence.
        if not company.sources:
            errors.append(
                f"{ticker} must have supporting sources."
            )

        for source in company.sources:

            if not source.evidence.strip():
                errors.append(
                    f"{ticker} contains empty source evidence."
                )

            # Reject sources dated after the research date.
            if (
                source.published_date is not None
                and source.published_date > expected_date
            ):
                errors.append(
                    f"{ticker} contains a future-dated source."
                )

    # Allow an empty result if insufficient evidence is disclosed.
    if not result.companies and not any(
        item.strip() for item in result.limitations
    ):
        errors.append(
            "Explain why no companies could be selected."
        )

    return errors
