"""What the "Optimize video" workflow on GitHub calls. See jupira/optimize.py."""
from flask import abort, jsonify, request

from .. import optimize
from ..extensions import csrf, db, limiter
from ..models import MediaFile, VideoJob
from ..storage import UploadError
from . import bp


@bp.post("/video-jobs/<int:job_id>/<any(start, links, finish, fail):step>")
@csrf.exempt
@limiter.limit("120 per hour")
def video_job(job_id, step):
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if not optimize.enabled() or scheme != "Bearer" or not optimize.from_worker(token):
        abort(404)
    job = db.session.get(VideoJob, job_id)
    if job is None or db.session.get(MediaFile, job.media_id) is None:
        return jsonify(ok=False, gone=True, error="The film was deleted."), 410
    if job.state == "done":
        return jsonify(ok=True, done=True)
    data = request.get_json(silent=True) or {}
    try:
        if step == "start":
            return jsonify(ok=True, **optimize.begin(job))
        if step == "links":
            return jsonify(ok=True, links=optimize.links(job, data.get("sizes")))
        if step == "finish":
            seconds = data.get("seconds")
            optimize.finish(job, seconds if type(seconds) is int and 0 < seconds < 10 ** 6 else None)
        else:
            optimize.fail(job, str(data.get("why") or "Something went wrong."))
    except (optimize.JobError, UploadError) as e:
        db.session.rollback()
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True)
