# Standard and purchased components

Use an **S item** for a standard or purchased component shared across projects.
Library readers can select it. Curators and administrators can register or edit
it through **ForgePDM → Catalog and materials → Register Standard / Purchased
Part…**. Assemblies pin a specific S revision.

- For native Fasteners, insert the hardware first and confirm its catalog
  association during publication.
- For a supplier model, [upload and link the native CAD](#purchased-cad-models).
- For a catalog entry without geometry, check in and release its metadata.
  CAD-to-BOM extraction still needs a supported associated occurrence.

## Fasteners

Keep using native Fasteners Workbench insertion tools. ForgePDM discovers the
supported shared `FSScrewObject` parameter contract and associates occurrences
with S catalog records. During Upload/Check In preparation it reuses valid exact
associations, groups unresolved fasteners and offers matching records or
registration. Cancellation stops snapshot preparation. Already confirmed catalog
registrations remain available for reuse.

Fasteners 0.6.03 adds chamfer angle, thread pitch, number of starts, pin surface and tolerance. These
fields participate in catalog identity and saved native evidence when present.
Fit-letter case is retained (`h6` and `H6` remain distinct). Existing ordinary
bolt/nut/washer specifications and exact associations remain compatible. If an
upgrade adds a purchasing-relevant field to an older object, review its association
explicitly. Old records are not silently merged or changed. Unknown future fields
block only objects that actually expose them, with a named compatibility error.
New parameters require a backend advertising them through standard-part capabilities.

Register a fastener with its geometry, material, mechanical class and finish.
Geometry alone cannot establish a purchasing specification. Common/Extended
choices distinguish Unknown, Not applicable and Plain/uncoated. The catalog name
is generated from the selected specification. Unverified combinations are not a
claim of conformity. See the [controlled vocabulary research](../development/references/fastener-options.md)
for sources and applicability limits.

Changing purchasing attributes requires explicit reassociation using **Change
Standard Part Association…** in the ForgePDM Components menu or tree context menu.
Geometry changes invalidate incompatible associations. Copied occurrences receive fresh identities. Existing specifications
and historical assemblies are not merged or remapped automatically.

## Purchased CAD models

1. Register the S item and upload its model through the
   [managed CAD workflow](freecad.md#create-edit-and-publish-cad).
2. Open the S model in the ForgePDM browser.
3. Use FreeCAD's native assembly tools to create a whole-object link.
   The browser's **Insert into Assembly** action accepts P and A items only.

Each occurrence records its revision, dataset and file. Projects can reuse the
same S item.

## Supported boundary

Normal document-root fasteners and direct members of one supported native
Assembly are engineering occurrences. Nested local groups, arrays and arbitrary
FeaturePython proxies are not general supported insertion layouts. Narrowly
qualified Fasteners BaseObject attachments are reconstructed only with the exact
managed target file/object/subelement evidence. This does not add general
subelement-link support. Missing or incompatible dependencies reject retrieval.

Supplier mass, CAD estimates and manual mass are optional enrichment described
in [materials and mass](materials.md). Missing mass does not block registration.
No supplier equivalence, stock, purchasing, costing or ERP synchronization is
inferred from catalog registration.
