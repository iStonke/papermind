"""Local dossier suggestions. No document text is sent to an external service."""
import re

TOPICS = {
    "home": "wohnung miete mietvertrag vermieter nebenkosten immobilie hausverwaltung grundsteuer stromvertrag",
    "vehicle": "auto fahrzeug werkstatt inspektion kfz reifen abgas hauptuntersuchung zulassung tüv",
    "health": "arzt ärzt praxis klinik labor befund medizin kranken heilmittel rezept therapie gesundheit",
    "contract": "vertrag vertrags kündigung laufzeit",
    "purchase": "kaufbeleg garantie bestellung lieferschein kaufvertrag",
    "insurance": "versicherung police schaden beitragsrechnung",
    "legal": "anwalt gericht rechtsstreit kanzlei",
    "work": "arbeit gehalt lohn beschäftigung arbeitgeber",
    "education": "schule hochschule studium zeugnis zertifikat ausbildung",
    "finance": "bank konto depot darlehen kredit zinsen",
    "tax": "steuer finanzamt elster",
    "authority": "behörde bescheid meldebescheinigung amt rathaus",
    "travel": "reise hotel flug buchung bahn urlaub",
}
IGNORE = set("der die das ein eine mit von und für oder vom zum zur mein meine meiner alle über dossier dokument dokumente pdf".split())


def terms(text):
    return set(re.findall(r"[^\W_]{3,}", (text or "").casefold())) - IGNORE


def rank(file, rows, kind="document"):
    title = terms(file["title"])
    description = terms(file["description"]) - title
    topic = terms(TOPICS.get(file["category"], ""))
    ranked = []
    for row in rows:
        words = terms(" ".join(filter(None, (row["title"], row.get("sender"), row.get("document_type"), row.get("tags"), row.get("context")))))
        # German compounds such as Werkstattrechnung or Zahnarzt.
        def matches(keys):
            return any(key == word or (len(key) >= 4 and key in word) for key in keys for word in words)

        signals = [
            (9, matches(title), "Passend zum Titel"),
            (7, row.get("participant"), "Gleicher Beteiligter"),
            (5, row.get("shared_tag"), "Gemeinsames Schlagwort"),
            (5, matches(topic), "Passend zur Kategorie"),
            (4, matches(description), "Passend zur Beschreibung"),
            (4, (row.get("similarity") or 0) >= .86, "Ähnlicher Inhalt"),
        ]
        hits = [(weight, label) for weight, match, label in signals if match]
        if hits:
            fields = {
                "document": ("document_id", "title", "sender", "document_date"),
                "correspondent": ("correspondent_id", "title", "subtitle"),
                "note": ("note_id", "title", "note_created", "snippet"),
            }
            item = {key: row[key] for key in fields[kind]}
            item["reason"] = hits[0][1]
            score = sum(weight for weight, _ in hits) + (row.get("similarity") or 0)
            ranked.append((score, item))
    # Stable ties preserve newest-first order.
    return [item for _, item in sorted(ranked, key=lambda pair: -pair[0])[:6]]


CANDIDATES = """
WITH linked AS (
    -- :docs holds the file's effective documents (manual links and rule matches).
    SELECT d.id, d.correspondent_id AS sender
    FROM documents d WHERE d.owner_id=:owner AND d.id = ANY(CAST(:docs AS uuid[]))
    UNION ALL
    SELECT NULL, l.correspondent_id FROM case_file_links l
    WHERE l.owner_id=:owner AND l.file_id=:id AND l.correspondent_id IS NOT NULL
), centers AS (
    SELECT e.model, avg(e.embedding) AS center
    FROM linked l JOIN doc_chunks ch ON ch.doc_id=l.id AND ch.chunk_index=0
    JOIN doc_embeddings e ON e.chunk_id=ch.id
    GROUP BY e.model
), linked_tags AS (
    SELECT dt.tag_id FROM linked l JOIN document_tags dt ON dt.document_id=l.id
)
SELECT d.id AS document_id, coalesce(nullif(d.display_name,''),d.original_filename) AS title,
       d.document_date, d.document_type, c.name AS sender,
       EXISTS (SELECT 1 FROM linked WHERE sender=c.id) AS participant,
       meta.tags, meta.shared_tag, 1 - (e.embedding <=> centers.center) AS similarity
FROM documents d
LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
LEFT JOIN doc_chunks ch ON ch.doc_id=d.id AND ch.chunk_index=0
LEFT JOIN doc_embeddings e ON e.chunk_id=ch.id
LEFT JOIN centers ON centers.model=e.model
LEFT JOIN LATERAL (
    SELECT string_agg(t.name,' ') AS tags, bool_or(t.id IN (SELECT tag_id FROM linked_tags)) AS shared_tag
    FROM document_tags dt JOIN tags t ON t.id=dt.tag_id AND t.owner_id=:owner
    WHERE dt.document_id=d.id
) meta ON true
WHERE d.owner_id=:owner AND NOT d.is_deleted AND NOT EXISTS (SELECT 1 FROM linked WHERE id=d.id)
  AND NOT EXISTS (SELECT 1 FROM case_file_exclusions x WHERE x.file_id=:id AND x.owner_id=:owner AND x.document_id=d.id)
ORDER BY d.document_date DESC NULLS LAST, d.id
"""

CONTACTS = """
SELECT c.id AS correspondent_id, c.name AS title, c.short_name AS subtitle,
       concat_ws(' ', c.short_name, string_agg(concat_ws(' ', d.display_name, d.document_type,
           d.original_filename), ' ')) AS context
FROM correspondents c
LEFT JOIN documents d ON d.correspondent_id=c.id AND d.owner_id=:owner AND NOT d.is_deleted
WHERE c.owner_id=:owner AND NOT EXISTS (
    SELECT 1 FROM case_file_links l WHERE l.file_id=:id AND l.owner_id=:owner AND l.correspondent_id=c.id
) AND NOT EXISTS (
    SELECT 1 FROM documents doc WHERE doc.owner_id=:owner AND doc.correspondent_id=c.id
      AND doc.id = ANY(CAST(:docs AS uuid[]))
)
GROUP BY c.id ORDER BY lower(c.name), c.id
"""

NOTES = """
SELECT n.id AS note_id, coalesce(nullif(n.title,''),'Ohne Titel') AS title,
       n.created_at AS note_created, left(n.body_text,160) AS snippet, left(n.body_text,1500) AS context
FROM note n
WHERE n.owner_id=:owner AND NOT n.is_deleted AND NOT n.is_template AND NOT EXISTS (
    SELECT 1 FROM case_file_links l WHERE l.file_id=:id AND l.owner_id=:owner AND l.note_id=n.id
)
ORDER BY n.created_at DESC, n.id
"""
