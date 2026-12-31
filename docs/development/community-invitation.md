# Help test ForgePDM with a FreeCAD assembly

We’re looking for FreeCAD users, manufacturing reviewers and developers
to test a small engineering change in [ForgePDM](https://github.com/ricardoblankpro/ForgePDM).
A steel frame grows by 500 mm. Four rails need a new revision. Can a
second person tell exactly what changed and what to make?

Pick one check that fits your work.

- **[FreeCAD](https://github.com/ricardoblankpro/ForgePDM/issues/1)** — Install [Alpha 1](prerelease-rehearsal.md) in a fresh profile.
  Revise a component in the sample assembly, then reopen the original
  assembly. Tell us which geometry and component revision you see.
- **[Manufacturing](https://github.com/ricardoblankpro/ForgePDM/issues/4)** — Run the [frame demo on master](demo.md). Compare the
  drawings and the two bills of materials. Are the quantities, units and
  2 m increase in net stock clear? Which details would you still need
  before planning cuts?
- **[AI developers](https://github.com/ricardoblankpro/ForgePDM/issues/3)** — Use the [local MCP adapter](../operations/mcp.md) on
  the demo. Ask which component revisions changed. Compare its answer
  with the BOM line IDs and quantities. Can you reproduce a missed change
  or an unsupported claim?

We welcome reports even if everything worked. Include your tag or commit,
operating system, tools and the step you checked. Use synthetic data and
remove secrets, local paths and private records. [Find a matching issue](https://github.com/ricardoblankpro/ForgePDM/issues)
or [start a report](https://github.com/ricardoblankpro/ForgePDM/issues/new/choose).

To work on a fix or propose another use case, see the
[contributor guide](../../CONTRIBUTING.md) and [roadmap](roadmap.md).
