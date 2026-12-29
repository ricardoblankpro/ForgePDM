# Materials and component mass

Use **ForgePDM → Catalog and materials** to set descriptions and link physical
materials. A description alone is enough for registration. A manufactured part
needs a linked density and valid solid geometry for a calculated mass.

## Descriptions and physical materials

| Item | Description |
|---|---|
| M · raw material | A shared library entry, for example `STEEL PLATE S235, 6 MM`. Readers can select one. Curators and administrators can create and edit entries. |
| P · manufactured part | Enter free text or select an exact M revision to copy its description and physical properties. Clearing the assignment clears the description and restores manual entry. |
| A · assembly | Enter free text, for example `General mounting`. |
| S · purchased part | Enter a purchasing description. For structured Fasteners, ForgePDM generates it from the specification. |

**Create an M entry.** Use the web **Register raw material** form for a
description-only entry. In FreeCAD, **Register Raw Material…** requires a native
material with a valid density. To start from another entry, choose **Use existing
material as reference…**, search by number or text and select it. Edit the copied
original description and physical snapshot before confirming. Supply a physical
material if the reference lacks one. Cancelling the search preserves the draft.
The new item uses your [description language](localization.md#create-and-display)
and has its own identity. The reference needs no checkout.

**Link an existing M entry.** Choose **Link Physical Material…**. For a released
entry, confirm creation of the next revision. Cancelling leaves the revision and
checkout untouched. Description-only M entries can also be released.

**Edit a part or assembly.** Check out the Working revision, choose **Assign
Material / Set Description…**, then Upload or Check In. The web **Description**
tab also supports part assignment under checkout. Resolve conflicts between CAD
and web edits before publishing.

New revisions copy existing descriptions and pins. To adopt a later M change,
select the intended M revision again on the part.

## Manufactured part mass

A linked material supplies a frozen UUID/name/density/attribution snapshot.
FreeCAD measures final solid volume. The backend validates
`mass_kg = volume_mm3 × density_kg_m3 / 1,000,000,000`. Intermediate construction
features are excluded. Invalid/overlapping final solids leave mass unavailable.

Read-only metadata properties `PDMPartMassKg` and `PDMPartMassStatus` update during
normal recomputation in an owned working copy. Published mass is tied to the
exact uploaded dataset/file hash. A changed engineering assignment invalidates
published mass until reconciled CAD is uploaded. Clearing the material makes mass unavailable. A default FreeCAD material does
not establish a link.

Retrieval rebuilds immutable density snapshot cards in the active FreeCAD User
material library's `ForgePDM` directory. Original cards are preserved. The
snapshot supports density/mass, not general FEM/thermal/appearance synchronization.

## Standard/purchased part mass

S mass is per piece on an exact S revision. Its Description tab identifies the
source. ForgePDM uses this priority order.

1. An existing supplier reference is retained. A fallback cannot overwrite it.
2. An explicit manual value stays in place. Automatic estimation does not replace it.
3. With no higher-priority saved value, a supported single-solid Fasteners object
   can use a frozen reference-density estimate. Invalid solids or unknown
   materials remain unavailable.

Optional **Enter mass manually** accepts grams per piece and a note during
registration, or in the web Description tab on a checked-out Working revision.
**Find reference mass** can adopt an exact CSV/supplier match or enrich an owned
estimate. No match/network failure preserves ordinary registration and existing
values. Released mass is immutable; create another revision for changes. New
S revisions copy mass evidence, without changing consuming assemblies' pins.

CAD estimates record volume, BRep hash, generator/thread mode and density source.
Reference cards cover steel,
carbon/alloy steel, stainless A2/A4, aluminium and copper. Unknown materials have
no default density. They do not require assigning an M item to the S fastener.

## Supplier lookup and CSV

Live Fabory lookup is bounded to explicit families: ISO 4017/DIN 933 steel 8.8
zinc variants, ISO 4032 steel class 8 plain/zinc, ISO 4762/DIN 912 steel 10.9 plain
or stainless A2/A2-70 plain, and ISO 7089/DIN 125-1A steel 200 HV zinc. Integer
metric dimensions are supported. Exact returned attributes must match. Generic
or incomplete descriptions do not establish equivalence. It is not an official
supplier API. Set `FORGEPDM_SUPPLIER_LOOKUP=0` on the backend to disable live
requests while retaining CSV/manual/CAD sources. Failed attempts have a one-hour
per-revision cooldown. Availability depends on supplier responses and access policy.

Administrators import CSV through an S revision's Description tab. Required
columns, in any order:

```text
specification_json,supplier,source_article,source_url,mass,unit,quantity
```

Use exact geometry/material/class/finish JSON, normal CSV quoting, HTTPS source
URLs, `g` or `kg`, and integer quantity 1–1,000,000. Mass describes that many
pieces. For example, 1.6 kg for 100 pieces is 0.016 kg per piece. The limit is 1 MiB and 5,000
unique specifications. Invalid/duplicate rows reject the import. Imported matches
have priority over live lookup. Importing does not rewrite saved revision masses.
See the [example feed](examples/supplier-reference-mass.csv).

Both P published mass and S saved mass feed [assembly reports](bom.md). Advanced
material-input/requirements records remain supported by compatibility APIs; the
normal UI does not expose that earlier workflow or infer stock consumption.
