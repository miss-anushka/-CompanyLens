"""Typo-tolerant candidate ranking for CompanyLens."""
import re


def normalize(text):
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\bpvt\b", "private", text)
    text = re.sub(r"\bltd\b", "limited", text)
    return " ".join(text.split())


def core_name(text):
    text = normalize(text)
    return re.sub(r"\b(private limited|limited|llp)$", "", text).strip()


def damerau_levenshtein(s1, s2):
    """Restricted Damerau-Levenshtein / Optimal String Alignment distance."""
    m, n = len(s1), len(s2)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if s1[i - 1] == s2[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )
            if (i > 1 and j > 1 and s1[i - 1] == s2[j - 2]
                    and s1[i - 2] == s2[j - 1]):
                dp[i][j] = min(dp[i][j], dp[i - 2][j - 2] + 1)
    return dp[m][n]


def similarity(s1, s2):
    max_length = max(len(s1), len(s2))
    if max_length == 0:
        return 100.0
    distance = damerau_levenshtein(s1, s2)
    return round((1 - distance / max_length) * 100, 2)


def fuzzy_score(query, candidate):
    q = core_name(query)
    c = core_name(candidate)
    if not q or not c:
        return 0.0

    full_score = similarity(q.replace(" ", ""), c.replace(" ", ""))
    query_words = q.split()
    candidate_words = c.split()
    scores = [
        max(similarity(word, token) for token in candidate_words)
        for word in query_words
    ]

    # Allow near-identical compact names (e.g. extra/missing spaces).
    if full_score >= 90:
        return full_score

    # Do not let a shared generic word conceal an unrelated word.
    if any(score < (100 if len(word) <= 3 else 60)
           for word, score in zip(query_words, scores)):
        return 0.0

    # Give the first word more weight for this particular dataset.
    weights = [1.5] + [1.0] * (len(scores) - 1)
    token_score = sum(s * w for s, w in zip(scores, weights)) / sum(weights)
    return round(max(full_score, token_score), 2)


def fuzzy_search(query, names, threshold=75):
    """Return (candidate name, heuristic score), ranked best first."""
    matches = []
    for name in names:
        if not name:
            continue
        score = fuzzy_score(query, name)
        if score >= threshold:
            matches.append((name, score))
    return sorted(matches, key=lambda item: (-item[1], item[0]))
