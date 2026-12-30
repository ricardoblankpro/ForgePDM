"""Authorized catalog queries for thin clients; no CAD dependencies."""

from forgepdm.application.authorization import AuthorizationService
from forgepdm.application.descriptions import DescriptionService
from forgepdm.domain.entities import LifecycleState, NotFound, User
from forgepdm.infrastructure.database import Database

# Share the visibility predicate between results and suggestions. A material
# can be readable in the shared library even when searching one design project.
_CATALOG = """
WITH readable AS (
    SELECT i.* FROM items i
    WHERE :role='admin' OR EXISTS (
        SELECT 1 FROM project_items pi
        JOIN project_memberships pm ON pm.project_id=pi.project_id
        WHERE pi.item_id=i.id AND pm.user_id=:actor
    )
), current_items AS (
    SELECT i.*, r.label AS revision_label, r.lifecycle_state,
           trim(coalesce(json_extract(d.specification_json, '$.classification'), '')) AS classification,
           d.specification_json
    FROM readable i
    JOIN item_revisions r ON r.id=i.current_revision_id
    LEFT JOIN revision_material_data d ON d.revision_id=r.id
    WHERE :project IS NULL OR EXISTS (
        SELECT 1 FROM project_items scope JOIN projects p ON p.id=scope.project_id
        WHERE scope.item_id=i.id AND scope.project_id=:project AND p.archived=0
          AND (:role='admin' OR EXISTS (
              SELECT 1 FROM project_memberships member
              WHERE member.project_id=p.id AND member.user_id=:actor
          ))
    )
)
"""

_SEARCH = (
    _CATALOG
    + """
, records AS (
    SELECT i.*, rd.description AS revision_description,
           CASE WHEN i.number_series='M' THEN i.number ELSE coalesce(m.number,'') END AS material_number,
           CASE WHEN i.number_series='S' THEN coalesce(json_extract(s.specification_json,'$.material'),'')
                WHEN i.number_series='M' OR m.id IS NOT NULL THEN coalesce(rd.description,'')
                ELSE '' END AS material_description,
           CASE WHEN rd.material_revision_id IS NOT NULL AND m.id IS NULL THEN ''
                ELSE coalesce(json_extract(coalesce(pa.snapshot_json, ml.snapshot_json),'$.name'),'')
                END AS physical_material_name
    FROM current_items i
    LEFT JOIN revision_descriptions rd ON rd.revision_id=i.current_revision_id
    LEFT JOIN item_revisions mr ON mr.id=rd.material_revision_id
    LEFT JOIN readable m ON m.id=mr.item_id AND m.number_series='M'
    LEFT JOIN standard_specifications s ON s.item_id=i.id
    LEFT JOIN part_physical_assignments pa ON pa.revision_id=i.current_revision_id
    LEFT JOIN material_physical_links ml ON ml.revision_id=i.current_revision_id
)
SELECT i.id, i.number, i.number_series, i.kind,
       coalesce(i.revision_description,i.name) AS name,
       coalesce(i.revision_description,i.description) AS description,
       i.current_revision_id, i.revision_label, i.lifecycle_state, i.revision_description,
       i.classification, i.material_number, i.material_description, i.physical_material_name
FROM records i
WHERE (:series IS NULL OR i.number_series=:series)
  AND (:state IS NULL OR i.lifecycle_state=:state)
  AND (:label='' OR i.revision_label=:label COLLATE NOCASE)
  AND (:class='' OR forge_search(i.classification)=forge_search(:class))
  AND (:material='' OR instr(forge_search(i.material_number),forge_search(:material))>0
       OR instr(forge_search(i.material_description),forge_search(:material))>0
       OR instr(forge_search(i.physical_material_name),forge_search(:material))>0)
  AND ((:key='' AND :value='') OR EXISTS (
      SELECT 1 FROM json_each(i.specification_json, '$.attributes') a
      WHERE (:key='' OR forge_search(CAST(a.key AS TEXT))=forge_search(:key))
        AND (:value='' OR instr(forge_search(CASE WHEN a.type IN ('true','false')
             THEN a.type ELSE CAST(a.value AS TEXT) END),forge_search(:value))>0)
  ))
  AND (:q='' OR instr(forge_search(i.number),forge_search(:q))>0
       OR instr(forge_search(i.name),forge_search(:q))>0
       OR instr(forge_search(i.description),forge_search(:q))>0
       OR instr(forge_search(i.revision_description),forge_search(:q))>0
       OR EXISTS (
           SELECT 1 FROM localized_translation_versions lt
           JOIN localized_text_sources ls ON ls.id=lt.source_id
           WHERE ls.item_id=i.id AND (ls.revision_id IS NULL OR ls.revision_id=i.current_revision_id)
             AND lt.source_version=ls.current_version AND lt.state='approved'
             AND lt.superseded_at IS NULL AND instr(forge_search(lt.text),forge_search(:q))>0
       ))
ORDER BY i.number, i.id LIMIT :limit OFFSET :offset
"""
)


def _text(value, maximum=200):
    if len(value) > maximum:
        raise ValueError(f"search text must contain at most {maximum} characters")
    return value.strip()


class CatalogService:
    def __init__(self, database: Database, authorization: AuthorizationService):
        self.database = database
        self.authorization = authorization

    @staticmethod
    def _bounds(limit, offset):
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("limit must be 1 to 100 and offset must be non-negative")

    @staticmethod
    def _page(rows, limit, offset):
        return {
            "items": [dict(row) for row in rows[:limit]],
            "limit": limit,
            "offset": offset,
            "has_more": len(rows) > limit,
        }

    def projects(self, user: User, *, editable=False, limit=50, offset=0):
        self._bounds(limit, offset)
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT p.id, p.project_number, p.name, p.is_standard_library, "
                "CASE WHEN ? = 'admin' THEN 1 WHEN pm.role IN ('owner','editor') "
                "THEN 1 ELSE 0 END AS can_edit FROM projects p "
                "LEFT JOIN project_memberships pm ON pm.project_id=p.id AND pm.user_id=? "
                "WHERE p.archived=0 AND (?='admin' OR pm.user_id IS NOT NULL) "
                "AND (?=0 OR ?='admin' OR pm.role IN ('owner','editor')) "
                "AND (?=0 OR p.is_standard_library=0) "
                "ORDER BY p.project_number, p.id LIMIT ? OFFSET ?",
                (
                    user.role,
                    user.id,
                    user.role,
                    int(editable),
                    user.role,
                    int(editable),
                    limit + 1,
                    offset,
                ),
            ).fetchall()
        result = self._page(rows, limit, offset)
        for project in result["items"]:
            project["can_edit"] = bool(project["can_edit"])
            project["is_standard_library"] = bool(project["is_standard_library"])
        return result

    def classifications(self, user: User, *, query="", project_id=None, limit=50, offset=0):
        self._bounds(limit, offset)
        with self.database.connection() as connection:
            rows = connection.execute(
                _CATALOG
                + """
                SELECT min(classification) AS classification FROM current_items
                WHERE classification<>'' AND instr(forge_search(classification),forge_search(:q))>0
                GROUP BY forge_search(classification)
                ORDER BY forge_search(classification) LIMIT :limit OFFSET :offset
                """,
                {
                    "role": user.role,
                    "actor": user.id,
                    "project": project_id,
                    "q": _text(query),
                    "limit": limit + 1,
                    "offset": offset,
                },
            ).fetchall()
        return self._page(rows, limit, offset)

    def search_items(
        self,
        user: User,
        *,
        query="",
        project_id=None,
        number_series=None,
        classification="",
        material="",
        lifecycle_state=None,
        revision_label="",
        property_name="",
        property_value="",
        limit=50,
        offset=0,
        language=None,
    ):
        self._bounds(limit, offset)
        if number_series not in (None, "P", "A", "S", "M"):
            raise ValueError("invalid numbering series")
        params = {
            "role": user.role,
            "actor": user.id,
            "project": project_id,
            "series": number_series,
            "q": _text(query),
            "class": _text(classification, 32000),
            "material": _text(material),
            "state": LifecycleState(lifecycle_state) if lifecycle_state is not None else None,
            "label": _text(revision_label, 50),
            "key": _text(property_name),
            "value": _text(property_value),
            "limit": limit + 1,
            "offset": offset,
        }
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            rows = connection.execute(_SEARCH, params).fetchall()
            page = self._page(rows, limit, offset)
            if language is not None:
                from forgepdm.application.localization import localize_catalog_page

                localize_catalog_page(connection, page, language)
            return page

    def revisions(self, user: User, item_id: str, *, limit=50, offset=0):
        self._bounds(limit, offset)
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            item = connection.execute(
                "SELECT current_revision_id FROM items WHERE id=?", (item_id,)
            ).fetchone()
            if item is None:
                raise NotFound("item not found")
            self.authorization.require_read_revision(user, item["current_revision_id"], connection)
            rows = connection.execute(
                "SELECT id, item_id, label, sequence, lifecycle_state, change_note, created_at "
                "FROM item_revisions WHERE item_id=? ORDER BY sequence DESC LIMIT ? OFFSET ?",
                (item_id, limit + 1, offset),
            ).fetchall()
        return self._page(rows, limit, offset)

    def revision(self, user: User, revision_id: str):
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            self.authorization.require_read_revision(user, revision_id, connection)
            row = connection.execute(
                "SELECT r.id, r.item_id, r.label, r.sequence, r.lifecycle_state, r.change_note, "
                "r.created_at, i.number AS item_number, COALESCE((SELECT description FROM revision_descriptions WHERE revision_id=r.id),i.name) AS item_name, i.kind AS item_kind "
                "FROM item_revisions r JOIN items i ON i.id=r.item_id WHERE r.id=?",
                (revision_id,),
            ).fetchone()
            description_record = DescriptionService.read_in(connection, revision_id)
        return {**dict(row), "description_record": description_record}
