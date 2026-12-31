"""One authorized read snapshot with a reproducible content token."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import localcontext

from forgepdm.application import automatic_bom, comparison, preflight, requirements
from forgepdm.application.materials import MaterialService


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def observe(c, manifests, user, rid, require_pdf):
    check = preflight.evaluate_in(c, manifests, user, rid, require_pdf)
    revision = comparison._revision(c, rid)
    cad, documents = comparison._files(c, rid, None)
    with localcontext() as context:
        context.prec = 4096
        bom = comparison._direct_bom(c, manifests.database, manifests.authorization, user, revision)
    result = dict(
        revision=revision,
        engineering_properties=MaterialService._properties(c, rid),
        cad=cad,
        documents=documents,
        bom=bom,
        automatic_bom=automatic_bom.read(c, rid),
        requirements=requirements.report(c, rid)["requirements"],
        preflight=check,
    )
    return dict(**result, evidence_token=digest(result), observed_at=datetime.now(UTC).isoformat())
