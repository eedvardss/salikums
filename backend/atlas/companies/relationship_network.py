"""Bounded relationship traversal using corporate IDs and existing person resolution."""

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import clean, person_node_id
from ..core.publication import person_publication_enabled, require_publication
from ..persons.presentation import display_name, person_reference
from .profile import CompanyNotFound

MAX_DEPTH = 4
MAX_NODES = 120
MAX_EDGES = 400
LABELS = {
    "officers": "Amatpersona",
    "members": "Dalībnieks",
    "stockholders": "Akcionārs",
    "beneficial_owners": "Patiesais labuma guvējs",
}
NOTES = [
    (
        "Personu lomas apvienotas pēc avota identifikācijas pierādījumiem; vienāds vārds vien nav pietiekams. "
        "Katras lomas avota ieraksts saglabāts."
    ),
    (
        "Katrs līmenis pievieno vēl vienu saistību soli. Saites attiecas uz importēto kopiju, "
        "nevis pilnīgu vēsturisko īpašumtiesību ķēdi."
    ),
    (
        "Ārvalstu sabiedrības bez kopīgas reģistra identitātes netiek automātiski apvienotas. "
        "Kopīpašuma un depozitāriju ieraksti nav atsevišķas personas."
    ),
]


def relation(row, persons=True):
    table, reg, record = row["table_name"], row["company_number"], row["data"]
    entity = record.get("entity_type")
    if entity in ("JOINT_OWNERS", "JOINT_OWNERSHIP", "DEPOSITORY"):
        return None
    company = {
        "id": "company:" + reg,
        "label": row["company_name"],
        "type": "company",
        "registration_number": reg,
        "person_ref": None,
    }
    corporate = (
        clean(record.get("legal_entity_registration_number"))
        if table != "beneficial_owners"
        else None
    )
    reference = person_reference(table, reg, record)
    resolved = row.get("resolved_ref")
    if corporate and entity == "LEGAL_ENTITY":
        peer = {
            "id": "company:" + corporate,
            "type": "company",
            "registration_number": corporate,
            "person_ref": None,
        }
    elif entity in ("LEGAL_ENTITY", "FOREIGN_ENTITY"):
        peer = {
            "id": f"entity:{table}:{reg}:{record['id']}",
            "type": "company",
            "registration_number": None,
            "person_ref": None,
        }
    elif not persons:
        return None
    else:
        peer = {
            "id": "person:" + resolved if resolved else person_node_id(table, reg, record),
            "type": "person",
            "registration_number": None,
            "person_ref": resolved or reference,
        }
    peer["label"] = row.get("display_name") or display_name(record, {})
    edge = {
        "id": f"{table}:{reg}:{record['id']}",
        "source": peer["id"],
        "target": company["id"],
        "label": LABELS[table],
        "since": record.get("date_from") or record.get("registered_on"),
    }
    return [company, peer], edge


class GraphSource:
    def __init__(self, conn, persons=True):
        self.conn = conn
        # Company-only mode: person nodes (and the edges to them) are left out.
        self.persons = persons

    def neighbors(self, nodes):
        companies = [n["registration_number"] for n in nodes if n.get("registration_number")]
        people = [n["person_ref"] for n in nodes if n.get("person_ref")]
        # Separate indexed paths avoid a broad OR scan across all source data.
        select = """SELECT s.company_number,s.table_name,s.source_id,s.data,c.name AS company_name,
            e.resolved_ref,e.display_name FROM source_records s
            JOIN companies c ON c.registration_number=s.company_number
            LEFT JOIN atlas_private.person_evidence e ON e.company_number=s.company_number
                AND e.table_name=s.table_name AND e.source_id=s.source_id
            WHERE s.table_name IN ('officers','members','stockholders','beneficial_owners') AND """
        predicates = []
        if companies:
            # Companies' own roles, then reverse corporate ownership (partial expression index).
            predicates.append("s.company_number=ANY(:companies)")
            predicates.append("""s.table_name IN ('members','stockholders') AND s.data->>'entity_type'='LEGAL_ENTITY'
                AND s.data->>'legal_entity_registration_number'=ANY(:companies)""")
        if people and self.persons:
            predicates.append("e.resolved_ref=ANY(:people)")
        results, clipped = {}, False
        for predicate in predicates:
            rows = (
                self.conn.execute(
                    text(
                        select
                        + "("
                        + predicate
                        + ") ORDER BY s.company_number,s.table_name,s.source_id LIMIT :limit"
                    ),
                    {"companies": companies, "people": people, "limit": MAX_EDGES + 1},
                )
                .mappings()
                .all()
            )
            clipped |= len(rows) > MAX_EDGES
            for row in rows[:MAX_EDGES]:
                item = relation(row, self.persons)
                if item:
                    results[item[1]["id"]] = item
        return list(results.values()), clipped


def expand_network(root, neighbors, depth, max_nodes=MAX_NODES, max_edges=MAX_EDGES, notes=NOTES):
    depth = max(1, min(int(depth), MAX_DEPTH))
    nodes, edges = {root["id"]: root}, {}
    frontier = [root]
    truncated = False
    reached_depth = 1
    for level in range(1, depth + 1):
        if not frontier:
            break
        reached_depth = level
        batch, clipped = neighbors(frontier)
        truncated |= clipped
        added = {}
        for endpoints, edge in batch:
            if edge["id"] in edges:
                continue
            missing = {n["id"]: n for n in endpoints if n["id"] not in nodes}
            if len(nodes) + len(missing) > max_nodes or len(edges) >= max_edges:
                truncated = True
                continue
            nodes.update(missing)
            added.update(missing)
            edges[edge["id"]] = edge
        frontier = list(added.values())
        if truncated:
            break
    can_expand = False
    if frontier and not truncated and depth < MAX_DEPTH:
        # Probe one further layer to disable +1 honestly when no new edges exist.
        extra, clipped = neighbors(frontier)
        can_expand = clipped or any(edge["id"] not in edges for _, edge in extra)
    return {
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "notes": notes,
        "depth": reached_depth,
        "max_depth": MAX_DEPTH,
        "can_expand": can_expand,
        "truncated": truncated,
    }


def get_relationships(registration_number, depth=1):
    require_publication()
    persons = person_publication_enabled()
    with engine().connect() as conn:
        name = conn.execute(
            text("SELECT name FROM companies WHERE registration_number=:reg"),
            {"reg": registration_number},
        ).scalar_one_or_none()
        if name is None:
            raise CompanyNotFound(registration_number)
        root = {
            "id": f"company:{registration_number}",
            "label": name,
            "type": "company",
            "registration_number": registration_number,
            "person_ref": None,
        }
        # The first note describes person matching, which company-only mode omits.
        return expand_network(
            root, GraphSource(conn, persons).neighbors, depth, notes=NOTES if persons else NOTES[1:]
        )
