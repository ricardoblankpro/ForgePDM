"""Review entry-point checks, called inside the isolated automatic-balloon fixture."""


def run(
    App,
    Gui,
    case,
    root,
    occurrences,
    view,
    page,
    table,
    balloon,
    manual,
    drive,
    run_fixture,
    checks,
):
    import hashlib
    import Part
    from freecad.forgepdm import (
        balloon_auto as auto,
        balloon_geometry as geometry,
        balloon_review_ui as review,
        cad,
        commands,
        drawing_balloons as links,
        drawing_bom,
    )
    from freecad.forgepdm.session import Session
    from freecad.forgepdm.ui import QtWidgets

    observer, previous_choice = auto._observer, auto.choose
    assert observer is not None and auto.can_refresh(root)
    previous_suspension = observer.suspended
    old_dock, dock = review._dock, None
    assert old_dock is None
    observer.suspended = True
    manual_before = links.review_state(manual)
    saved_hash = hashlib.sha256(case.joinpath("root.FCStd").read_bytes()).hexdigest()
    try:
        overlay = root.addObject("App::Link", "ReviewOverlay")
        overlay.setLink(occurrences[1].LinkedObject)
        overlay.Placement.Base = App.Vector(0, 0, 20)
        overlap_view = root.addObject("TechDraw::DrawViewPart", "ReviewOverlap")
        overlap_view.Source, overlap_view.Direction = [occurrences[0], overlay], (0, 0, 1)
        overlap_view.X, overlap_view.Y = 200, 140
        page.addView(overlap_view)
        group = root.addObject("TechDraw::DrawProjGroup", "ReviewProjections")
        group.Source = occurrences
        group.X, group.Y = 70, 150
        page.addView(group)
        projected = group.addProjection("Front")
        unique = root.addObject("TechDraw::DrawViewBalloon", "ReviewUnique")
        unique.SourceView, unique.X, unique.Y = projected, -20, 20
        page.addView(unique)
        ambiguous = root.addObject("TechDraw::DrawViewBalloon", "ReviewAmbiguous")
        ambiguous.SourceView, ambiguous.X, ambiguous.Y = overlap_view, 20, 20
        page.addView(ambiguous)
        root.recompute()
        cad.settle_techdraw(root)

        def point(obj, world):
            source = obj.SourceView
            p = source.projectPoint(world - source.getGeometricCenter())
            obj.OriginX, obj.OriginY = p.x, p.y

        point(balloon, App.Vector(30, 5, 5))
        point(unique, App.Vector(5, 5, 5))
        point(ambiguous, App.Vector(12, 5, 5))
        for obj in (balloon, unique, ambiguous):
            drive(auto.workflow(obj, interactive=False))
        point(ambiguous, App.Vector(5, 5, 5))
        occurrences[1].LinkedObject.Shape = Part.makeBox(16, 10, 10)
        root.recompute()
        cad.settle_techdraw(root)
        if root.HasPendingTransaction:
            root.commitTransaction()
        assert len(geometry.candidates(unique, drawing_bom.read_table(table))) == 1
        assert len(geometry.candidates(ambiguous, drawing_bom.read_table(table))) == 2
        assert links.issues(page)
        observer.pending.clear()
        auto.choose = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Unexpected chooser"))
        page.ViewObject.show()
        QtWidgets.QApplication.processEvents()
        run_fixture(commands.CheckBOMBalloonLinksCommand().action())
        dock = review._dock
        assert [row["balloon"].Name for row in dock.rows] == [ambiguous.Name]
        assert "Overlapping" in dock.rows[0]["reason"]
        assert [row["balloon"].Name for row in links.diagnostics(page)] == [ambiguous.Name]
        checks.append(
            "Opening Check BOM Balloons repairs unique ordinary/projection links before showing only ambiguous geometry"
        )

        occurrences[1].LinkedObject.Shape = Part.makeBox(18, 10, 10)
        root.recompute()
        cad.settle_techdraw(root)
        if root.HasPendingTransaction:
            root.commitTransaction()
        assert len(links.issues(page)) > 1
        dock.recheck.click()
        cad.settle_techdraw(root)
        dock.poll()
        assert [row["balloon"].Name for row in dock.rows] == [ambiguous.Name]
        assert [row["balloon"].Name for row in links.diagnostics(page)] == [ambiguous.Name]
        assert links.review_state(manual) == manual_before
        assert hashlib.sha256(case.joinpath("root.FCStd").read_bytes()).hexdigest() == saved_hash
        checks.append(
            "The actual Recheck button repairs stale unique links while retaining manual links, saved bytes and the ambiguous warning"
        )
        Gui.getMainWindow().grab().save(str(case / "review-only-ambiguity.png"))

        auto.choose = previous_choice
        drive(auto.workflow(ambiguous))
        assert not links.issues(page)
        checks.append(
            "An explicit part choice resolves the remaining ambiguous balloon without weakening PDF validation"
        )
    finally:
        auto.choose = previous_choice
        observer.suspended = previous_suspension
        if dock is not None:
            dock.hide()
            dock.deleteLater()
        review._dock = old_dock
        assert not Session.busy
