"""Conservative resolution of written company names against the register.

Only a unique exact (accent/case/punctuation-folded) name is resolved. Ambiguous names
are never picked automatically: the entry keeps its candidates and stays unresolved.
"""

from collections import defaultdict

from sqlalchemy import text

from ..core.domain import escape_like, public_name_sql
from .written_names import LEGAL_FORMS, QUOTED_PATTERN, QUOTES, SEPARATOR_PATTERN

CANDIDATE_LIMIT = 5


def full_name_variants(entry):
    """Unquoted register names this entry would equal: itself, or its core with a written form.

    "Testa Avio Corporation" matches the register name "Testa Avio Corporation AS".
    """
    core, types = entry["core"], entry["types"]
    forms = [form for form, codes in LEGAL_FORMS.items() if not types or codes == types]
    return [
        entry["full"],
        *(f"{core} {form}" for form in forms),
        *(f"{form} {core}" for form in forms),
    ]


def like_pattern(core):
    """Index-assisted LIKE prefilter: the core tokens in order, anything between them."""
    return "%" + "%".join(escape_like(token) for token in core.split()) + "%"


NORMALIZED = "translate(c.search_name, :quotes, :plain_quotes)"
CORE_KEY = (
    f"btrim(regexp_replace(coalesce(substring({NORMALIZED} from :quoted), {NORMALIZED}), "
    f":separators, ' ', 'g'))"
)
FULL_KEY = f"btrim(regexp_replace({NORMALIZED}, :separators, ' ', 'g'))"
CANDIDATE_COLUMNS = f"""c.registration_number, {public_name_sql("c")} AS name, c.name AS legal_name,
    c.data->>'type_text' AS legal_form, c.status, c.address, c.registered_on"""

# Exact name matches per entry, a written legal form first; the window counts see all matches.
MATCHES_SQL = f"""SELECT p.position, m.*
    FROM unnest(CAST(:patterns AS text[]), CAST(:cores AS text[]), CAST(:fulls AS text[]),
        CAST(:types AS text[]), CAST(:variants AS text[]))
        WITH ORDINALITY AS p(pattern, core, full_key, types, variants, position)
    CROSS JOIN LATERAL (
        SELECT *, count(*) OVER () AS total, count(*) FILTER (WHERE form_match) OVER () AS form_total,
            count(*) FILTER (WHERE full_match) OVER () AS full_total
        FROM (SELECT {CANDIDATE_COLUMNS},
                (p.types = '' OR c.data->>'type' = ANY(string_to_array(p.types, ','))
                    OR {CORE_KEY} = p.full_key) AS form_match,
                {FULL_KEY} = p.full_key AS full_match
            FROM companies c
            WHERE c.search_name LIKE p.pattern ESCAPE '\\'
                AND ({CORE_KEY} IN (p.core, p.full_key)
                    OR {FULL_KEY} = ANY(string_to_array(p.variants, '|')))) matched
        ORDER BY full_match DESC, form_match DESC, status = 'active' DESC, length(name), registration_number
        LIMIT {CANDIDATE_LIMIT + 1}) m"""

# Containing-name suggestions for entries without an exact match; never selected automatically.
# Names containing the entry as whole words rank before names that merely contain its letters.
SUGGESTIONS_SQL = f"""SELECT p.position, s.*
    FROM unnest(CAST(:patterns AS text[]), CAST(:words AS text[])) WITH ORDINALITY AS p(pattern, words, position)
    CROSS JOIN LATERAL (SELECT {CANDIDATE_COLUMNS} FROM companies c
        WHERE c.search_name LIKE p.pattern ESCAPE '\\'
        ORDER BY c.status = 'active' DESC,
            ' ' || {FULL_KEY} || ' ' LIKE p.words ESCAPE '\\' DESC,
            length(c.search_name), c.registration_number
        LIMIT {CANDIDATE_LIMIT}) s"""


def _key_params():
    return {
        "quotes": QUOTES,
        "plain_quotes": '"' * len(QUOTES),
        "quoted": QUOTED_PATTERN,
        "separators": SEPARATOR_PATTERN,
    }


def _candidate(row):
    return {
        key: row[key]
        for key in (
            "registration_number",
            "name",
            "legal_name",
            "legal_form",
            "status",
            "address",
            "registered_on",
        )
    }


def _exact_matches(conn, names):
    """MATCHES_SQL rows per name entry index."""
    params = {
        **_key_params(),
        "patterns": [like_pattern(entry["core"]) for entry in names],
        "cores": [entry["core"] for entry in names],
        "fulls": [entry["full"] for entry in names],
        "types": [",".join(entry["types"]) for entry in names],
        "variants": ["|".join(full_name_variants(entry)) for entry in names],
    }
    matches = defaultdict(list)
    for row in conn.execute(text(MATCHES_SQL), params).mappings():
        matches[row["position"] - 1].append(row)
    return matches


def _exact_count(entry, rows):
    """How many companies the entry names exactly (within its written legal form, if any)."""
    total = rows[0]["total"] if rows else 0
    form_total = rows[0]["form_total"] if rows else 0
    exact = form_total if entry["types"] else total
    if exact > 1 and not entry["types"] and rows[0]["full_total"] == 1:
        # The whole written register name (e.g. 'Paraugu rajona Testa pagasta zemnieku saimniecība "PARAUGKALNI"')
        # names one company although its quoted core is shared; that company is the exact match.
        return 1
    return exact


def _apply_matches(entry, rows):
    """Resolve the entry from its exact-match rows; returns 'unmatched' or 'inactive_exact' when undecided."""
    exact = _exact_count(entry, rows)
    if exact == 1 and rows[0]["status"] != "active":
        # A lone exact match to an inactive company is not auto-picked while
        # active companies carry a similar name; the user chooses.
        return "inactive_exact"
    if exact == 1:
        entry.update(resolution="name", number=rows[0]["registration_number"])
    elif rows:
        total = rows[0]["total"]
        entry.update(
            resolution="ambiguous",
            candidates=[_candidate(row) for row in rows[:CANDIDATE_LIMIT]],
            candidate_total=exact or total,
            form_mismatch=exact == 0,
        )
    else:
        return "unmatched"
    return None


def _suggestions(conn, lookups):
    """SUGGESTIONS_SQL candidates per lookup entry index."""
    rows = conn.execute(
        text(SUGGESTIONS_SQL),
        {
            **_key_params(),
            "patterns": [like_pattern(entry["core"]) for entry in lookups],
            "words": [f"% {escape_like(entry['core'])} %" for entry in lookups],
        },
    ).mappings()
    suggestions = defaultdict(list)
    for row in rows:
        suggestions[row["position"] - 1].append(_candidate(row))
    return suggestions


def _resolve_inactive_exact(entry, match, suggestions):
    """Pick the lone inactive exact match unless active similar names exist; then the user chooses."""
    exact = _candidate(match)
    active = [
        candidate
        for candidate in suggestions
        if candidate["status"] == "active"
        and candidate["registration_number"] != exact["registration_number"]
    ]
    if not active:
        entry.update(resolution="name", number=exact["registration_number"])
        return
    entry.update(
        resolution="ambiguous",
        candidates=[exact, *active][:CANDIDATE_LIMIT],
        candidate_total=1 + len(active),
        form_mismatch=False,
        inactive_exact=True,
    )


def resolve_names(conn, entries):
    """Exact-name matches for name entries, then suggestions where nothing matched exactly."""
    names = [entry for entry in entries if entry["kind"] == "name"]
    if not names:
        return
    matches = _exact_matches(conn, names)
    unmatched, inactive_exact = [], []
    for index, entry in enumerate(names):
        outcome = _apply_matches(entry, matches[index])
        if outcome == "unmatched":
            unmatched.append(entry)
        elif outcome == "inactive_exact":
            inactive_exact.append((entry, matches[index][0]))
    lookups = unmatched + [entry for entry, _ in inactive_exact]
    if not lookups:
        return
    suggestions = _suggestions(conn, lookups)
    for index, entry in enumerate(unmatched):
        entry.update(resolution="not_found", candidates=suggestions[index])
    for offset, (entry, match) in enumerate(inactive_exact, start=len(unmatched)):
        _resolve_inactive_exact(entry, match, suggestions[offset])
