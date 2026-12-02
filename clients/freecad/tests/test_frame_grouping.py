"""Grouping policy independent of the native geometric solver."""

from copy import deepcopy
from uuid import UUID

import pytest
from freecad.forgepdm import frame_geometry as geo, frame_grouping as grouping


def uid(number):
    return str(UUID(int=number))


@pytest.fixture
def proposals(monkeypatch):
    class Shape:
        Solids = [1]
        Volume = 1000

        def isNull(self):
            return False

        def isValid(self):
            return True

    monkeypatch.setattr(geo, "local_shape", lambda doc, row: Shape())
    monkeypatch.setattr(geo, "signature", lambda s: {})
    monkeypatch.setattr(geo, "topology", lambda s: [1, 1, 6, 6, 12, 8])
    proof = dict(
        algorithm=geo.ALGORITHM,
        tolerance_mm=geo.TOLERANCE_MM,
        topology=[1, 1, 6, 6, 12, 8],
        difference_volumes_mm3=[0, 0],
        volume_tolerance_mm3=1e-6,
        boundary_verified=True,
    )
    monkeypatch.setattr(geo, "align", lambda a, b: (geo.IDENTITY, deepcopy(proof)))

    def build(count=3, previous=None, decisions=None):
        rows = [
            dict(
                object_name="Beam" + str(i),
                feature_name="Beam" + str(i),
                label="Beam",
                family="Tube",
                size="40",
                finished_length_mm=500.0,
                finished_volume_mm3=1000.0,
                geometry_hash=str(i) * 64,
                placement=geo.IDENTITY[:],
            )
            for i in range(count)
        ]
        identities = {
            r["object_name"]: dict(member_id=uid(i + 1), occurrence_id=uid(i + 101))
            for i, r in enumerate(rows)
        }
        p = grouping.Proposals(
            None,
            dict(members=rows),
            identities,
            previous or {},
            {k: Shape() for k in (previous or {})},
            decisions,
        )
        return p

    return build


def old_for(p, index=0, mid=None):
    atom = p.atoms[index]
    mid = mid or atom["member_id"]
    return dict(
        member_id=mid,
        item_number="P" + str(index),
        fabrication=atom["row"],
        material_revision_id=None,
        physical_material=None,
        grouping=dict(mode="automatic"),
        occurrences=[dict(occurrence_id=atom["occurrence_id"])],
    )


def test_new_members_group_before_numbering_and_representative_is_persistent(proposals):
    p = proposals()
    groups, unresolved = p.build()
    assert not unresolved and len(groups) == 1 and len(groups[0]["occurrences"]) == 3
    assert groups[0]["grouping"]["representative_occurrence_id"] == uid(101)
    assert p.atoms[1]["member_id"] != groups[0]["member_id"]  # Planning never mutates identities.
    for occurrence in groups[0]["occurrences"]:
        assert (
            occurrence["fabrication"]["geometry_hash"] == occurrence["comparison"]["candidate_hash"]
        )
        assert occurrence["part_transform"] == geo.IDENTITY


def test_material_revision_and_full_physical_snapshot_are_grouping_boundaries(proposals):
    p = proposals()
    p.materials[uid(101)] = dict(material_revision_id="M1", physical_material=dict(density="7800"))
    p.materials[uid(102)] = dict(material_revision_id="M1", physical_material=dict(density="7900"))
    groups, _ = p.build()
    assert len(groups) == 3


def test_keep_separate_survives_roundtrip_decisions(proposals):
    p = proposals()
    groups, _ = p.build()
    p.keep_separate(groups[0])
    groups, _ = p.build()
    assert len(groups) == 3
    assert all(g["grouping"]["mode"] == "keep_separate" for g in groups)
    import json

    restored = proposals(decisions=json.loads(p.serialize_decisions()))
    assert len(restored.build()[0]) == 3


def test_every_candidate_compares_directly_to_representative(proposals, monkeypatch):
    p = proposals()

    def match(row, shape, atom):
        a = int(row["geometry_hash"][0])
        b = int(atom["row"]["geometry_hash"][0])
        return (geo.IDENTITY, {}) if abs(a - b) <= 1 else None

    monkeypatch.setattr(p, "_match", match)
    groups, _ = p.build()
    assert [len(g["occurrences"]) for g in groups] == [2, 1]


def test_existing_numbers_never_merge_and_multiple_matches_need_choice(proposals):
    p = proposals()
    old = {a["member_id"]: old_for(p, i) for i, a in enumerate(p.atoms[:2])}
    p = proposals(previous=old)
    groups, _ = p.build()
    assert len(groups) == 3
    new = next(g for g in groups if g["member_id"] == uid(3))
    assert {m["member_id"] for m in new["matching_targets"]} == {uid(1), uid(2)}
    p.targets[uid(103)] = uid(2)
    groups, _ = p.build()
    assert len(groups) == 2
    assert len(next(g for g in groups if g["member_id"] == uid(2))["occurrences"]) == 2


def test_new_members_can_join_one_published_mapping(proposals):
    p = proposals()
    old = {uid(1): old_for(p)}
    p = proposals(previous=old)
    groups, _ = p.build()
    assert len(groups) == 1
    assert groups[0]["member_id"] == uid(1) and groups[0]["published_equivalent"]


def test_divergence_keeps_unchanged_subset_and_splits_others(proposals):
    p = proposals()
    old = old_for(p)
    p = proposals(previous={uid(1): old})
    for atom in p.atoms:
        atom["member_id"] = uid(1)
    # Length is a filter only: two changed members form a new subset.
    for atom in p.atoms[1:]:
        atom["row"]["finished_length_mm"] = 700
    groups, unresolved = p.build()
    assert not unresolved and len(groups) == 2
    assert next(g for g in groups if g["member_id"] == uid(1))["published_equivalent"]
    assert len(next(g for g in groups if g["member_id"] != uid(1))["occurrences"]) == 2


def test_all_subsets_changed_requires_identity_choice(proposals):
    p = proposals()
    old = deepcopy(old_for(p))
    p = proposals(previous={uid(1): old})
    for atom in p.atoms:
        atom["member_id"] = uid(1)
    for i, atom in enumerate(p.atoms):
        atom["row"]["finished_length_mm"] = 700 + i * 100
    groups, unresolved = p.build()
    assert len(unresolved) == 1
    p.retain[uid(1)] = uid(102)
    groups, unresolved = p.build()
    assert not unresolved
    keeper = next(g for g in groups if g["member_id"] == uid(1))
    assert keeper["occurrences"][0]["occurrence_id"] == uid(102)


def test_equal_lengths_do_not_establish_equivalence(proposals, monkeypatch):
    p = proposals()
    monkeypatch.setattr(geo, "align", lambda a, b: None)
    assert len(p.build()[0]) == 3


def test_new_members_can_reuse_mapping_after_original_occurrence_removed(proposals):
    p = proposals()
    old = old_for(p)
    p = proposals(previous={uid(1): old})
    p.atoms = p.atoms[1:]
    groups, unresolved = p.build()
    assert not unresolved and len(groups) == 1 and groups[0]["member_id"] == uid(1)
    assert len(groups[0]["occurrences"]) == 2
