"""Temporary files of one employer-link run: the ad texts read from CSP and the cached query results.

The ad text is read transiently and never stored in the database; ``cleanup`` deletes the copies under
``.runtime/csp-employer-links`` after the run.
"""

import json
import shutil

from ..core.paths import RUNTIME

RUNTIME_DIR = RUNTIME / "csp-employer-links"
TEXT_CHARS = 8000
TEXT_PAGE = 300
# Image ads (cv.lv) carry a stub description; their text is CSP's OCR of the image in ``img_txt``.
_TEXT_FIELD = (
    "concat_ws(' ', coalesce(a.ad->>'positionContent', a.ad->>'description', a.ad->>'darba_apraksts'), "
    "a.ad->>'img_txt')"
)


def text_query(ids):
    """The start of the ad text of the given CSP ids. Transient: only for agency ads and the evaluation sample."""
    listed = ", ".join(str(int(i)) for i in ids)
    return (
        f"SELECT vru.id, a.src, left({_TEXT_FIELD}, {TEXT_CHARS}) AS body FROM hc.vacancies_raw_unique vru "
        f"JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id WHERE vru.id IN ({listed})"
    )


def chunks(items, size):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start : start + size]


def cleanup():
    """Delete the temporary copies of ad text."""
    shutil.rmtree(RUNTIME_DIR, ignore_errors=True)


def save_json(name, value):
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    (RUNTIME_DIR / name).write_text(json.dumps(value, ensure_ascii=False))


def load_json(name, default=None):
    path = RUNTIME_DIR / name
    return json.loads(path.read_text()) if path.exists() else default


def load_texts():
    texts = {}
    path = RUNTIME_DIR / "text.jsonl"
    if path.exists():
        for line in path.open():
            row = json.loads(line)
            texts[row["id"]] = row["body"]
    return texts


def ensure_texts(client, ids, texts, progress=None):
    """Fetch the texts that are missing and append them to the temporary store."""
    todo = [i for i in dict.fromkeys(ids) if i not in texts]
    if not todo:
        return texts
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with (RUNTIME_DIR / "text.jsonl").open("a") as store:
        for batch in chunks(todo, TEXT_PAGE):
            for row in client.sql(text_query(batch)):
                texts[int(row["id"])] = row["body"] or ""
                store.write(
                    json.dumps(
                        {"id": int(row["id"]), "body": row["body"] or ""},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            for missing in batch:  # no row came back: remember, so the page is not asked for again
                texts.setdefault(missing, "")
            if progress:
                progress({"requests": client.requests, "texts": len(texts)})
    return texts
