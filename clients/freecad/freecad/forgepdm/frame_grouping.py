"""Occurrence-aware grouping proposals; no document or server mutation."""

from copy import deepcopy
import json
from uuid import UUID, uuid5

from . import frame_geometry as geometry


class Proposals:
    def __init__(self, document, report, identities, previous, published, decisions=None):
        self.previous, self.published = previous, published
        self.atoms, self.cache = [], {}
        self.shapes = {}
        self.decisions = deepcopy(decisions or {})
        self.separate = {oid for oid, value in self.decisions.items() if value.get("keep_separate")}
        self.materials, self.targets, self.retain = {}, {}, {}
        self.comparisons = 0
        for row in report["members"]:
            identity = identities[row["object_name"]]
            atom = dict(identity, row=row)
            oid = identity["occurrence_id"]
            old = previous.get(identity["member_id"])
            self.materials[oid] = dict(
                material_revision_id=old.get("material_revision_id") if old else None,
                physical_material=old.get("physical_material") if old else None,
            )
            if row["feature_name"] not in self.shapes:
                shape = geometry.local_shape(document, row)
                self.shapes[row["feature_name"]] = shape
            self.atoms.append(atom)
        self.atoms.sort(key=lambda a: a["occurrence_id"])

    def _key(self, atom):
        return geometry.bucket(atom["row"], self.materials[atom["occurrence_id"]])

    def _match(self, row, shape, atom):
        if not geometry.equivalent_rows(row, atom["row"]):
            return None
        key = row["geometry_hash"], atom["row"]["geometry_hash"]
        if key not in self.cache:
            self.comparisons += 1
            candidate = self.shapes[atom["row"]["feature_name"]]
            if key[0] == key[1] and not shape.isNull() and shape.isValid() and shape.Solids:
                result = (
                    list(geometry.IDENTITY),
                    dict(
                        algorithm=geometry.ALGORITHM,
                        tolerance_mm=geometry.TOLERANCE_MM,
                        topology=geometry.topology(shape),
                        difference_volumes_mm3=[0.0, 0.0],
                        volume_tolerance_mm3=geometry.volume_tolerance(shape),
                        boundary_verified=True,
                    ),
                )
            else:
                result = geometry.align(shape, candidate)
            if result:
                matrix, proof = result
                proof.update(reference_hash=key[0], candidate_hash=key[1])
                result = matrix, proof
            self.cache[key] = result
        return self.cache[key]

    def _partitions(self, atoms):
        result, bins = [], {}
        for atom in atoms:
            oid = atom["occurrence_id"]
            # Keep separate prevents independent features sharing a number;
            # repeated links to the same feature remain explicit occurrences.
            key = self._key(atom)
            if oid in self.separate:
                key += (atom["member_id"], atom["row"]["feature_name"])
            possible = bins.setdefault(key, [])
            for partition in possible:
                representative = partition[0]
                if self._match(
                    representative["row"], self.shapes[representative["row"]["feature_name"]], atom
                ):
                    partition.append(atom)
                    break
            else:
                partition = [atom]
                possible.append(partition)
                result.append(partition)
        return result

    def build(self):
        groups, fresh, unresolved = [], [], []
        by_mid = {}
        for atom in self.atoms:
            by_mid.setdefault(atom["member_id"], []).append(atom)
        for mid, atoms in by_mid.items():
            old = self.previous.get(mid)
            if not old:
                fresh.extend(atoms)
                continue
            partitions = self._partitions(atoms)
            # Legacy explicit groups keep their established reconciliation path.
            automatic = old.get("grouping", {}).get("mode") == "automatic"
            if not automatic and len(partitions) > 1:
                from .workspace import WorkspaceError

                raise WorkspaceError(
                    "Manually grouped FrameForge members diverged; select changed members and explicitly reconcile identities"
                )
            shape = self.published.get(mid)
            unchanged = [
                p
                for p in partitions
                if shape is not None
                and self._material(p[0]) == self._old_material(old)
                and self._match(old["fabrication"], shape, p[0])
            ]
            keeper = unchanged[0][0]["occurrence_id"] if unchanged else self.retain.get(mid)
            if not keeper and len(partitions) > 1:
                unresolved.append((mid, partitions))
                continue
            if keeper is None:
                keeper = partitions[0][0]["occurrence_id"]
            for partition in partitions:
                keeps = any(a["occurrence_id"] == keeper for a in partition)
                new_mid = (
                    mid
                    if keeps
                    else str(uuid5(UUID(mid), "split:" + partition[0]["occurrence_id"]))
                )
                is_unchanged = keeps and partition in unchanged
                group = self._group(
                    partition, new_mid, old if keeps else None, shape if is_unchanged else None
                )
                group["split"] = len(partitions) > 1
                groups.append(group)
        for partition in self._partitions(fresh):
            atom = partition[0]
            matches = []
            if not any(a["occurrence_id"] in self.separate for a in partition):
                current = {g["member_id"]: g for g in groups}
                for mid, old in self.previous.items():
                    group = current.get(mid)
                    if group is None and mid not in by_mid and mid in self.published:
                        group = dict(
                            member_id=mid,
                            atoms=[],
                            reference_row=old["fabrication"],
                            reference_shape=self.published[mid],
                            published_equivalent=True,
                            grouping=dict(mode=old.get("grouping", {}).get("mode", "manual")),
                        )
                    if (
                        group
                        and group["published_equivalent"]
                        and self._material(atom) == self._old_material(old)
                        and self._match(
                            old["fabrication"], self.published[group["member_id"]], atom
                        )
                    ):
                        matches.append(group)
            selected = self.targets.get(atom["occurrence_id"])
            needs_choice = len(matches) > 1 or any(
                g["grouping"]["mode"] == "keep_separate" for g in matches
            )
            if (len(matches) == 1 and not needs_choice) or selected in {
                g["member_id"] for g in matches
            }:
                target = (
                    matches[0]
                    if len(matches) == 1
                    else next(g for g in matches if g["member_id"] == selected)
                )
                # Direct comparison of EVERY member to the published representative.
                if all(
                    self._match(target["reference_row"], target["reference_shape"], a)
                    for a in partition
                ):
                    if not target["atoms"]:
                        target = self._group(
                            partition,
                            target["member_id"],
                            self.previous[target["member_id"]],
                            target["reference_shape"],
                        )
                        groups.append(target)
                        # _group already included these occurrences.
                        partition = []
                    if selected:
                        for a in target["atoms"] + partition:
                            self.separate.discard(a["occurrence_id"])
                            self.decisions.pop(a["occurrence_id"], None)
                        target["grouping"].update(
                            mode="manual",
                            reason="Explicit target choice after verified finished-solid comparison",
                        )
                    target["atoms"].extend(partition)
                    self._occurrences(target)
                    continue
            group = self._group(partition, atom["member_id"], None, None)
            group["matching_targets"] = [
                dict(
                    member_id=g["member_id"],
                    item_number=self.previous[g["member_id"]]["item_number"],
                )
                for g in matches
            ]
            group["requires_target_choice"] = needs_choice
            groups.append(group)
        groups.sort(key=lambda g: min(a["occurrence_id"] for a in g["atoms"]))
        return groups, unresolved

    def _material(self, atom):
        return self.materials[atom["occurrence_id"]]

    @staticmethod
    def _old_material(old):
        return dict(
            material_revision_id=old.get("material_revision_id"),
            physical_material=old.get("physical_material"),
        )

    def _group(self, atoms, mid, old, published):
        atom = atoms[0]
        mode = (
            "keep_separate"
            if any(a["occurrence_id"] in self.separate for a in atoms)
            else old.get("grouping", {}).get("mode", "manual")
            if old
            else "automatic"
        )
        group = dict(
            member_id=mid,
            row=atom["row"],
            atoms=atoms,
            reference_row=old["fabrication"] if published is not None else atom["row"],
            reference_shape=published
            if published is not None
            else self.shapes[atom["row"]["feature_name"]],
            published_equivalent=published is not None,
            grouping=dict(
                mode=mode,
                representative_occurrence_id=atom["occurrence_id"],
                reason="Verified finished solids under proper rotation and translation; section and material snapshots match"
                if mode != "keep_separate"
                else "Explicit Keep separate override",
            ),
        )
        self._occurrences(group)
        return group

    def _occurrences(self, group):
        group["atoms"].sort(key=lambda a: a["occurrence_id"])
        group["grouping"]["representative_occurrence_id"] = group["atoms"][0]["occurrence_id"]
        group["occurrences"] = []
        for atom in group["atoms"]:
            row = atom["row"]
            match = self._match(group["reference_row"], group["reference_shape"], atom)
            if match is None:
                # An unsupported singleton may still publish a separate part;
                # it must never acquire a false geometric equivalence proof.
                from .workspace import WorkspaceError

                raise WorkspaceError(
                    "Finished member geometry cannot be verified for publication: "
                    + row["object_name"]
                )
            matrix, proof = match
            group["occurrences"].append(
                dict(
                    occurrence_id=atom["occurrence_id"],
                    object_name=row["object_name"],
                    feature_name=row["feature_name"],
                    placement=row["placement"],
                    fabrication=deepcopy(row),
                    alignment=matrix,
                    part_transform=geometry.compose(row["placement"], matrix),
                    comparison=proof,
                    **self._material(atom),
                )
            )

    def keep_separate(self, group):
        for atom in group["atoms"]:
            oid = atom["occurrence_id"]
            self.separate.add(oid)
            self.decisions[oid] = dict(keep_separate=True)

    def serialize_decisions(self):
        return json.dumps(self.decisions, sort_keys=True)
