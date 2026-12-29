"""Prefix search and autocomplete for CompanyLens."""

if __package__:
    from .fuzzy_search import normalize
else:
    from fuzzy_search import normalize


class TrieNode:
    def __init__(self):
        # Character -> child node
        self.children = {}

        # (company number, match type) -> original company name
        self.entries = {}

    @property
    def is_end(self):
        return bool(self.entries)


class Trie:
    def __init__(self, companies=()):
        self.root = TrieNode()

        for company in companies:
            number = company["company_number"]

            self.insert(company["name"], number, "current_name")

            if company.get("old_name"):
                self.insert(company["old_name"], number, "old_name")

    def insert(self, name, company_number, match_type="current_name"):
        """Insert a name alias and retain its company number and match type."""
        key = normalize(name)
        if not key:
            return

        number = company_number.strip().upper()
        if not number:
            raise ValueError("Company number cannot be empty.")
        if match_type not in ("current_name", "old_name"):
            raise ValueError("Invalid match type.")

        node = self.root

        for char in key:
            if char not in node.children:
                node.children[char] = TrieNode()
            node = node.children[char]

        # Identical names may reference many companies.
        # Re-inserting the same reference does not duplicate it.
        node.entries[(number, match_type)] = name

    def _find_node(self, key):
        """Traverse an already-normalized key."""
        if not key:
            return None

        node = self.root

        for char in key:
            if char not in node.children:
                return None
            node = node.children[char]

        return node

    def starts_with(self, prefix):
        """Check whether a non-empty prefix exists in the Trie."""
        return self._find_node(normalize(prefix)) is not None

    def _terminal_nodes(self, node, key):
        """Iteratively visit complete aliases below the prefix."""
        stack = [(node, key)]

        while stack:
            current, full_key = stack.pop()

            if current.is_end:
                yield current, full_key

            # Reverse the push order so names are visited alphabetically.
            for char in sorted(current.children, reverse=True):
                stack.append((current.children[char], full_key + char))

    def search_prefix(self, prefix):
        """Return all alias references matching a non-empty name prefix."""
        key = normalize(prefix)
        node = self._find_node(key)

        if node is None:
            return []

        results = []

        for terminal, full_key in self._terminal_nodes(node, key):
            for (number, match_type), name in terminal.entries.items():
                results.append({
                    "company_number": number,
                    "name": name,
                    "normalized_name": full_key,
                    "match_type": match_type
                })

        return results

    def autocomplete(self, prefix, limit=6):
        """Return at most limit distinct normalized name suggestions."""
        if limit <= 0:
            return []

        key = normalize(prefix)
        node = self._find_node(key)

        if node is None:
            return []

        suggestions = []

        for terminal, full_key in self._terminal_nodes(node, key):
            # Prefer a current legal name for display when available.
            display_name = next(
                (name for (_, kind), name in terminal.entries.items()
                 if kind == "current_name"),
                next(iter(terminal.entries.values()))
            )

            ids = list(dict.fromkeys(
                number for number, _ in terminal.entries
            ))

            suggestions.append({
                "name": display_name,
                "normalized_name": full_key,
                "company_count": len(ids),
                "company_numbers": ids,
                "match_types": sorted({kind for _, kind in terminal.entries})
            })

            if len(suggestions) >= limit:
                break

        return suggestions
