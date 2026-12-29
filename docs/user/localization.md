# Item description languages

Choose English or Brazilian Portuguese for item descriptions. The interface
keeps its own language. Each engineering revision has one original description.
Approved translations appear when available. Otherwise you see the original.

## Create and display

| Where | What to choose |
|---|---|
| FreeCAD browser | **English descriptions**, **Descrições em português** or **Original descriptions** |
| FreeCAD preferences | **ForgePDM → Connection & account → Description language** changes the same setting per server and account |
| Web catalog | **Description language** changes the displayed text |
| Web raw material form | **Source language** sets the language of the new entry |

In FreeCAD your selection also sets the original language for new CAD items,
standard or purchased parts, Fasteners and materials. **Original descriptions**
and an unset preference default to English for new registrations. Existing
originals keep their language.

The selection applies to tree descriptions, new BOM reports and drawing tables.
Embedded Fasteners use their exact associated S revision. Hover to read full
text. Native `PDMDescription`, geometry and server BOM lines stay intact.

Search includes original and approved text in either language, ignores case and
accents and excludes drafts.

## Add and review translations

Open an item/revision and choose **Translations…** in the FreeCAD browser or the
**Translations** tab on the web. Each revision has one description to translate.
Historical item text remains read-only.

The web editor offers the other supported language independently of the catalog
display. If the original language is unknown, use **Translate into**.

1. Check the original text and its language. Legacy records use `und`
   (unconfirmed). The web tab shows a prompt and opens **Original language
   settings** under **Source details & translation history**. Choose the original
   language and **Confirm original language** before approval. For a known source,
   **Correct original language** is available in the same details. This labels the
   existing text. It does not translate it or promote a translation to the original.
2. Enter text and **Save draft**. **Unsaved changes** means the text is only in
   this browser session. **Draft saved** means it is stored for review. In the web
   tab, **Generate from specification** appears for a supported structured standard
   part. Generation uses local terminology, preserves standard identifiers,
   dimensions and grades, and shows warnings for unknown terms beside the draft.
   **Use material translation** appears for a P item only when its exact pinned M
   revision has a matching, accessible reviewed description in that language.
   Both assistance actions save a draft, which still needs review and approval.
   In FreeCAD the corresponding assistance action is named **Generate proposal**.
3. Review/edit the draft, save it, then **Approve translation** on the web
   (**Approve** in FreeCAD). Only saved, unchanged drafts can be approved.
   **Approved** text is available for display. Editors/owners and administrators
   may approve their own drafts. Viewers can inspect but cannot change translations.

The web editor retains unsaved text when navigating between tabs, items and
languages in the same session. **Discard changes** restores the last saved text.
Signing out clears unsaved buffers. Leaving or refreshing the page warns if text
is unsaved. A concurrent change keeps your text and offers **Reload latest state**.
Compare with the latest original, then explicitly save again. The item header and
catalog update after approval without leaving the web translation editor.

Translation approval works even on Released revisions, without checkout or a
new engineering revision. Editing the original still requires normal Working
revision and checkout permissions.

A draft keeps the previous approval visible. Changing the original text or
correcting its language marks active translations **needs_review** and restores
the original display. Save and approve a fresh draft against the corrected source.
Refresh other open views to see the result.

## Engineering snapshots

Material descriptions remain independent snapshots of an exact M revision.
Later M edits/translations never automatically rewrite P descriptions. Unchanged
text and its reviewed translations can be copied when explicitly creating the
next engineering revision; subsequent edits are independent.

TechDraw tables store their language, text and translation history at generation
time. [Update the table](drawings.md#insert-or-update-a-bom-table) in a Working
copy to use new text. Saved tables and published PDFs retain their contents when
you switch languages. See [saved formats](../development/api.md#drawing-table-formats).

Source languages and approvals require human review. Proposals run locally.

## Fasteners proposal coverage

The local pt-BR vocabulary covers every type/family in the shared standard map
and the current controlled material/finish choices. Family names remain general.
An autotravante nut does not imply a nylon insert, and a flange does not imply
serrations. Standard-specific details may need manual review. Engineering codes,
dimensions and mechanical classes keep their canonical values. Known material
identifiers such as PA66 and INCONEL 718 remain identifiers.

Unknown material/finish terms retain their original spelling with a warning in
the draft provenance. Missing purchasing properties are explicitly unspecified.
An unknown standard requires manual translation. Vocabulary updates affect new
proposals only. Existing approved text remains visible until another draft is
reviewed and explicitly approved.
