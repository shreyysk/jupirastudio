"""What the "Import films" workflow on GitHub calls. See jupira/film_imports.py."""
from flask import abort, jsonify, request

from .. import film_imports, optimize
from ..deploy import start_site_update
from ..extensions import csrf, db, limiter
from ..storage import UploadError
from . import bp


@bp.post("/film-imports/<any(links, finish, publish):step>")
@csrf.exempt
@limiter.limit("120 per hour")
def film_import(step):
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if not optimize.enabled() or scheme != "Bearer" or not optimize.from_worker(token, film_imports.WORKFLOW):
        abort(404)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    try:
        if step == "links":
            return jsonify(ok=True, **film_imports.links(data.get("sizes")))
        if step == "finish":
            return jsonify(ok=True, id=film_imports.finish(data.get("ticket"), data.get("title"), data.get("category"),
                                                           data.get("seconds")))
        film_imports.publish_works(data.get("ids"), data.get("hide"))
        started, _why = start_site_update()
        return jsonify(ok=True, site_update=started)
    except (optimize.JobError, UploadError) as e:
        db.session.rollback()
        return jsonify(ok=False, error=str(e)), 400
