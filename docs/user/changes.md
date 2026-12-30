# Engineering changes

Open **Engineering changes** in the web sidebar. Select a project to see
its policy and filter the register by engineer, state, number or title.
**My changes** shows open work you created or own. **My approvals** shows
the reviews currently waiting for your decision. The **Changes** tab on an
item starts from the selected revision and shows its history.

## Choose the project policy

Project owners and administrators can switch policies in the register.

- **Standard** is the default for existing and new projects. Ordinary
  revisions remain available. A solo engineer can select **Individual**
  on an order and approve their own work.
- **Controlled** requires an authorized engineering change order (ECO)
  to revise a Released item. An independent reviewer must approve it.
  Initial revision A can still be released normally unless included in an
  order. Obsolescence requires an order.

Sharing an item with a Controlled project applies the stricter rule.
Enabling control can send open orders back to Draft for authorization.
Switching to Standard keeps existing controlled orders under review rules.
Assign an owner, engineer and eligible reviewers before enabling control.

## Report a problem or go straight to an order

Use **New request** for an engineering change request (ECR). Record the
problem, proposed solution, origin, category, priority and due date.
Add affected revisions and supporting files. Submit the draft. An editor
or owner starts review and records a reason to accept, defer or reject.
Reopen a deferred request to reconsider it.

For a known fix, choose **New order** directly. You can also select
**Create order from request** on an accepted request and include other
accepted requests from that project. Linking records the reason for work.
Review and enter the order's scope separately. The same approval rules
apply to both routes.

## Plan and implement

1. Assign an engineer. Choose **Engineering** for one independent reviewer
   or **Engineering then manufacturing** for two distinct reviewers in
   that order. Reviewers need access to the affected records and dependencies.
   Order creators, assigned engineers and recorded result contributors
   cannot act as independent reviewers.
2. Record production cut-in, including an ISO date, serial or order number
   where applicable. Include manufacturing ownership and instructions.
3. Choose **Add revision**, find the item by number and pick the exact
   revision. Use **Revise** for a Released source and **Introduce** for a
   Working A. To associate an existing Working successor, edit the source
   row and choose the immediate result. **Replace** records a different
   Released replacement. **Remove** and **Unchanged** record decisions.
   Only **Obsolete** retires a revision. Record stock disposition for every
   row, including *Not applicable* where appropriate.
4. Review **Where used**. It follows stored BOM, CAD and material references
   through multiple levels. Record a decision for each affected parent.
   Resolve investigations before submission. An incomplete report blocks
   submission. Check access with an administrator. A drawing or BOM change
   must be made explicitly in the appropriate engineering tool.
5. **Authorize** the order. A controlled order needs an owner or administrator
   with owner rights across its controlled release scope. Use **Return to
   draft** with a reason to change authorized scope or workflow.
6. As the assigned engineer, open the Released source in FreeCAD and use
   **Create Next Revision**. Select the authorized order. Edit, publish and
   check in the results normally. If interrupted, repeat the command from
   the same source to recover the original intent. The active order appears
   in the refreshed PDM tooltip.

The FreeCAD **Engineering Changes** submenu opens the web workspace for
requests, orders, association and review. Sign in separately in the browser.
Confirm any action there. Opening a link never submits or releases work.

## Review and release

The engineer selects **Submit for review** after check-in. Inspect the
before and after links, compare revisions, check release preflight and
review production decisions. Preflight is advisory. Each assigned reviewer
selects **Approve** or **Request rework**. A new submission starts a new
round and keeps earlier decisions. If evidence changes, approval or release
can return the order to work. Check **History** for the reason.

Once approved, an editor or owner chooses **Release ECO** and confirms.
The entire set releases together. A failed component or assembly transition
rolls back the set. Prior revisions stay Released unless explicitly marked
obsolete. Linked requests become Implemented. Download the engineering
change notice (ECN) from the released order or **Notices**.

Cancellation preserves engineering revisions. Associate unfinished results
with another order before releasing them. Production cut-in and stock
decisions are records for downstream use. ForgePDM does not move stock,
schedule production or execute an ERP transaction.
