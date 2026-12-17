"""Category defaults and validation shared by case file endpoints."""

CATEGORIES = {
    "home": ("Wohnen & Immobilien", "mdi-home-outline", "#267B76"),
    "vehicle": ("Fahrzeuge", "mdi-car-outline", "#4176BB"),
    "purchase": ("Anschaffungen", "mdi-package-variant", "#AF652C"),
    "contract": ("Verträge", "mdi-file-document-outline", "#6252BC"),
    "insurance": ("Versicherungen", "mdi-shield-outline", "#357391"),
    "legal": ("Rechtsangelegenheiten", "mdi-scale-balance", "#885C46"),
    "health": ("Gesundheit", "mdi-heart-outline", "#BA486B"),
    "work": ("Beruf & Beschäftigung", "mdi-briefcase-outline", "#47629A"),
    "education": ("Bildung & Qualifikation", "mdi-school-outline", "#8657B5"),
    "finance": ("Finanzen", "mdi-bank-outline", "#258060"),
    "tax": ("Steuern", "mdi-calculator-variant-outline", "#477359"),
    "authority": ("Behörden", "mdi-domain", "#627286"),
    "travel": ("Reisen", "mdi-airplane", "#247EA6"),
    "project": ("Projekte", "mdi-hammer-wrench", "#B66933"),
    "personal": ("Persönliches", "mdi-account-outline", "#A74F85"),
    "general": ("Allgemein", "mdi-folder-outline", "#5B6E9A"),
}


def categories():
    return [dict(value=key, title=name, icon=icon, color=color)
            for key, (name, icon, color) in CATEGORIES.items()]


def valid_parent(parents, file_id, parent_id):
    visited = {file_id}
    while parent_id is not None:
        if parent_id in visited or parent_id not in parents:
            return False
        visited.add(parent_id)
        parent_id = parents[parent_id]
    return True


VIEWS = ("overview", "timeline", "docs", "people", "notes")

# Document counts, participants and the derived period come from
# case_file_rules.attach_statistics, because automatic rules are compiled per file.
SUMMARY = """
SELECT f.*, e.event_count, e.first_date AS event_first, e.last_date AS event_last
FROM case_files f
CROSS JOIN LATERAL (
    SELECT count(*) AS event_count, min(occurred_on) AS first_date, max(occurred_on) AS last_date
    FROM case_file_events WHERE file_id=f.id AND owner_id=f.owner_id
) e
WHERE f.owner_id=:owner
"""
