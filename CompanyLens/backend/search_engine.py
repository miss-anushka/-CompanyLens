"""Integrate exact, prefix and fuzzy company search for CompanyLens."""

import re

if __package__:
    from .fuzzy_search import fuzzy_search, normalize
    from .record_store import RecordStore
    from .trie import Trie
else:
    from fuzzy_search import fuzzy_search, normalize
    from record_store import RecordStore
    from trie import Trie


class SearchEngine:
    # Match categories outrank raw similarity scores.
    METHOD_PRIORITY = {
        "exact_number": 4,
        "exact_name": 3,
        "prefix": 2,
        "fuzzy": 1,
        "browse": 0
    }

    def __init__(self, companies, fuzzy_threshold=75):
        if not 0 < fuzzy_threshold <= 100:
            raise ValueError("Fuzzy threshold must be between 0 and 100.")

        self.store = RecordStore(companies)
        self.trie = Trie(self.store.all_records())
        self.names = self.store.all_names()
        self.fuzzy_threshold = fuzzy_threshold

    @staticmethod
    def is_number_query(query):
        """Recognize CIN-like and numeric identifier queries."""
        value = re.sub(r"[\s-]", "", query.upper())
        return bool(re.match(r"^[LU]\d{4,}", value)
                    or re.fullmatch(r"\d{6,}", value))

    @staticmethod
    def _result(record, method, match_type, matched_name, score=None):
        """Produce one consistent, JSON-serializable search result."""
        return {
            "record": record,
            "method": method,
            "match_type": match_type,
            "matched_name": matched_name,
            "score": score
        }

    @classmethod
    def _rank(cls, match):
        """Priority, similarity, then preference for the current name."""
        return (
            cls.METHOD_PRIORITY[match["method"]],
            match["score"] if match["score"] is not None else 0,
            match["match_type"] == "current_name"
        )

    def _add_best(self, results, candidate):
        """Keep only the strongest match for each unique company number."""
        number = candidate["record"]["company_number"]
        previous = results.get(number)
        if previous is None or self._rank(candidate) > self._rank(previous):
            results[number] = candidate

    def search(self, query):
        """Return all relevant companies, ordered by match quality."""
        query = query.strip()

        # An empty search browses the entire directory.
        if not query:
            return [
                self._result(record, "browse", None, None)
                for record in self.store.all_records()
            ]

        # 1. Exact identifier lookup: do not guess a company number.
        identifier = re.sub(r"[\s-]", "", query.upper())
        record = self.store.get_by_number(identifier)
        if record is not None:
            return [self._result(record, "exact_number",
                                 "company_number", record["name"], 100)]
        if self.is_number_query(query):
            return []

        key = normalize(query)
        if not key:
            return []

        results = {}

        # 2. Exact normalized current or historical name lookup.
        for match in self.store.search_exact(key):
            record = match["record"]
            for kind in match["match_types"]:
                alias = record["name"] if kind == "current_name" else record["old_name"]
                self._add_best(results, self._result(
                    record, "exact_name", kind, alias, 100
                ))

        # 3. Prefix search through the Trie.
        for match in self.trie.search_prefix(key):
            record = self.store.get_by_number(match["company_number"])
            self._add_best(results, self._result(
                record, "prefix", match["match_type"], match["name"]
            ))

        # 4. Fuzzy search across ALL unique normalized names, independently
        # of the Trie. An error in the first character must not hide a match.
        # Short queries use exact/prefix search only.
        if len(key.replace(" ", "")) >= 3:
            for candidate_name, score in fuzzy_search(
                key, self.names, threshold=self.fuzzy_threshold
            ):
                for match in self.store.search_exact(candidate_name):
                    record = match["record"]
                    for kind in match["match_types"]:
                        alias = record["name"] if kind == "current_name" else record["old_name"]
                        self._add_best(results, self._result(
                            record, "fuzzy", kind, alias, score
                        ))

        # 5. Deterministic ordering; no company name is treated as a unique ID.
        return sorted(
            results.values(),
            key=lambda match: (
                *(-value for value in self._rank(match)),
                match["record"]["name"].casefold(),
                match["record"]["company_number"]
            )
        )

    def autocomplete(self, query, limit=6):
        """Prefix suggestions, with fuzzy suggestions if no prefix exists."""
        query = query.strip()
        key = normalize(query)
        if not key or limit <= 0:
            return []

        suggestions = self.trie.autocomplete(key, limit=limit)
        if suggestions:
            return [
                {**suggestion, "method": "prefix", "score": None}
                for suggestion in suggestions
            ]

        if self.is_number_query(query) or len(key.replace(" ", "")) < 3:
            return []

        suggestions = []
        for name, score in fuzzy_search(
            key, self.names, threshold=self.fuzzy_threshold
        )[:limit]:
            matches = self.store.search_exact(name)
            first = matches[0]
            record = first["record"]
            display = record["name"] if "current_name" in first["match_types"] else record["old_name"]
            suggestions.append({
                "name": display,
                "normalized_name": name,
                "company_count": len(matches),
                "company_numbers": [m["record"]["company_number"] for m in matches],
                "match_types": sorted({
                    kind for match in matches for kind in match["match_types"]
                }),
                "method": "fuzzy",
                "score": score
            })

        return suggestions
