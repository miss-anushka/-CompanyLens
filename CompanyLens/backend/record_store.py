"""In-memory exact company record lookup for CompanyLens."""

# Reuse the same full-name normalization as the fuzzy module.
# Do not use core_name here: legal suffixes matter in exact-name matches.
if __package__:
    from .fuzzy_search import normalize
else:
    from fuzzy_search import normalize


class RecordStore:
    def __init__(self, companies):
        # Unique company number -> complete company record
        self._records = {}

        # Normalized name -> all matching company numbers
        self._name_index = {}
        self._old_name_index = {}

        for company in companies:
            record = company.copy()
            number = record["company_number"].strip().upper()

            if not number:
                raise ValueError("Company number cannot be empty.")

            if number in self._records:
                raise ValueError(f"Duplicate company number: {number}")

            record["company_number"] = number
            self._records[number] = record

            # Index the current legal name.
            name = normalize(record["name"])
            if not name:
                raise ValueError(f"Company {number} has an empty name key.")

            self._name_index.setdefault(name, []).append(number)

            # Index historical names separately, when available.
            old_name = normalize(record.get("old_name") or "")
            if old_name:
                self._old_name_index.setdefault(old_name, []).append(number)

    def get_by_number(self, company_number):
        """Return one exact company record, or None if not found."""
        key = company_number.strip().upper()
        record = self._records.get(key)
        return record.copy() if record is not None else None

    def get_by_name(self, company_name):
        """Return every exact normalized current-name match."""
        key = normalize(company_name)
        ids = self._name_index.get(key, [])
        return [self._records[number].copy() for number in ids]

    def get_by_old_name(self, company_name):
        """Return every exact normalized historical-name match."""
        key = normalize(company_name)
        ids = self._old_name_index.get(key, [])
        return [self._records[number].copy() for number in ids]

    def search_exact(self, company_name, include_old_names=True):
        """Return deduplicated matching records with match explanations."""
        key = normalize(company_name)
        current_ids = self._name_index.get(key, [])
        old_ids = self._old_name_index.get(key, []) if include_old_names else []

        current_set = set(current_ids)
        old_set = set(old_ids)
        # Ordered deduplication; current-name matches appear first.
        ids = dict.fromkeys([*current_ids, *old_ids])

        matches = []
        for number in ids:
            match_types = []
            if number in current_set:
                match_types.append("current_name")
            if number in old_set:
                match_types.append("old_name")
            matches.append({
                "record": self._records[number].copy(),
                "match_types": match_types
            })
        return matches

    def all_records(self):
        """Return all validated records for browsing or indexing."""
        return [record.copy() for record in self._records.values()]

    def all_names(self):
        """Return unique full normalized current and historical name keys."""
        return list(dict.fromkeys([
            *self._name_index, *self._old_name_index
        ]))

    def __len__(self):
        return len(self._records)
