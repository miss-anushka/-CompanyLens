"""Explain unsuccessful searches and suggest explicit recovery actions."""

if __package__:
    from .filters import apply_filters, _filter_key
    from .fuzzy_search import core_name, normalize, fuzzy_search
else:
    from filters import apply_filters, _filter_key
    from fuzzy_search import core_name, normalize, fuzzy_search


def build_recovery(engine, query, unfiltered_results, filtered_results,
                   state=None, status=None):
    """Return a recovery explanation only when no results remain."""
    if filtered_results:
        return None

    state = state if _filter_key(state, "states") else None
    status = status if _filter_key(status, "statuses") else None
    query = query.strip()

    # Case 1: Search found records, but the selected filters excluded them.
    if unfiltered_results:
        suggestions = []

        # Only suggest a single-filter removal if it would actually help.
        if state:
            count = len(apply_filters(unfiltered_results, status=status))
            if count:
                suggestions.append({
                    "action": "clear_state",
                    "label": f"Search all states ({count} matches)",
                    "state": None,
                    "status": status,
                    "match_count": count
                })

        if status:
            count = len(apply_filters(unfiltered_results, state=state))
            if count:
                suggestions.append({
                    "action": "clear_status",
                    "label": f"Search all statuses ({count} matches)",
                    "state": state,
                    "status": None,
                    "match_count": count
                })

        if state and status:
            count = len(unfiltered_results)
            suggestions.append({
                "action": "clear_filters",
                "label": f"Clear both filters ({count} matches)",
                "state": None,
                "status": None,
                "match_count": count
            })

        return {
            "reason": "filters_excluded_matches",
            "message": (
                f"{len(unfiltered_results)} matching company record(s) exist "
                "in the dataset, but none satisfy your selected filters."
            ),
            "suggestions": suggestions
        }

    # Case 2: Company numbers must be exact; never propose a guessed CIN.
    if engine.is_number_query(query):
        return {
            "reason": "company_number_not_found",
            "message": "No exact company number was found in this dataset.",
            "suggestions": [
                {"action": "check_identifier",
                 "label": "Verify the full company number and try again."},
                {"action": "search_by_name",
                 "label": "Search by the company's current or former name."}
            ]
        }

    key = normalize(query)

    # Case 3: Empty/invalid query or empty dataset.
    if not key:
        return {
            "reason": "invalid_query" if query else "empty_dataset",
            "message": ("Enter a company name or company number."
                        if query else "No company records are available."),
            "suggestions": (
                [{"action": "browse_all", "label": "Browse all companies",
                  "query": "", "state": None, "status": None}]
                if query else []
            )
        }

    # Case 4: No name matched. Offer explicitly labeled weaker candidates.
    suggestions = []
    seen = set()
    lower_threshold = max(60, engine.fuzzy_threshold - 10)

    if len(key.replace(" ", "")) >= 3 and lower_threshold < engine.fuzzy_threshold:
        for name, score in fuzzy_search(key, engine.names, threshold=lower_threshold):
            matches = apply_filters(engine.store.search_exact(name), state, status)

            if not matches:
                continue

            first = matches[0]
            record = first["record"]
            display = (record["name"] if "current_name" in first["match_types"]
                       else record["old_name"])

            suggestions.append({
                "action": "try_query",
                "label": f"Possible name: {display}",
                "query": display,
                "score": score,
                "match_count": len(matches),
                "confidence": "low"
            })
            seen.add(name)

            if len(suggestions) >= 3:
                break

    # Try a shorter distinctive prefix only if actual matching records exist.
    words = core_name(query).split()
    if len(words) > 1 and len(words[0]) >= 3:
        prefix = words[0]
        prefix_matches = engine.trie.search_prefix(prefix)
        ids = {
            match["company_number"] for match in prefix_matches
            if apply_filters(
                [{"record": engine.store.get_by_number(match["company_number"])}],
                state, status
            )
        }
        if ids and prefix not in seen:
            suggestions.append({
                "action": "try_query",
                "label": f"Try a shorter name: {prefix}",
                "query": prefix,
                "match_count": len(ids)
            })

    suggestions.extend([
        {"action": "check_spelling",
         "label": "Check the spelling or try fewer keywords."},
        {"action": "search_by_name",
         "label": "Try the former name, if recorded, or the company number."}
    ])

    if state or status:
        suggestions.append({
            "action": "clear_filters",
            "label": "Clear filters before trying a different query.",
            "state": None, "status": None
        })

    return {
        "reason": "name_not_found",
        "message": (
            "No company names matched in the loaded dataset. "
            "This does not establish that the company does not exist."
        ),
        "suggestions": suggestions
    }


def search_with_recovery(engine, query, state=None, status=None):
    """Orchestrate search, filters and recovery for a future API endpoint."""
    unfiltered = engine.search(query)
    filtered = apply_filters(unfiltered, state=state, status=status)

    return {
        "results": filtered,
        "total": len(filtered),
        "total_unfiltered": len(unfiltered),
        "recovery": build_recovery(
            engine, query, unfiltered, filtered, state, status
        )
    }
