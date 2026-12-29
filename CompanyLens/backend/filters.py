"""State and status filtering for CompanyLens search results."""


def _filter_key(value, field):
    """Treat blank or the appropriate 'All' option as no filter."""
    if value is None:
        return ""
    key = " ".join(value.casefold().split())
    if key in ("all", f"all {field}"):
        return ""
    return key


def apply_filters(results, state=None, status=None):
    """Return matching search results without changing relevance order."""
    state_key = _filter_key(state, "states")
    status_key = _filter_key(status, "statuses")
    filtered = []

    for result in results:
        record = result["record"]

        if state_key and _filter_key(record["state"], "states") != state_key:
            continue

        if status_key and _filter_key(record["status"], "statuses") != status_key:
            continue

        filtered.append(result)

    return filtered


def get_filter_options(companies):
    """Build filter choices from all validated records, not just matches."""
    states = sorted({record["state"] for record in companies})
    statuses = sorted({record["status"] for record in companies})

    return {
        "states": states,
        "statuses": statuses
    }
