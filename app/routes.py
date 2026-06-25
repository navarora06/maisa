import json
import os
from io import BytesIO

from flask import Blueprint, abort, flash, redirect, render_template, send_file, url_for
from sqlalchemy import desc, select
from werkzeug.utils import secure_filename

from app.forms import UploadAudioForm
from app.models import AudioJob, AudioResult, Status
from app.util import db_session, fmt_ts, safe_filename, text_to_pdf_bytes

bp = Blueprint("main", __name__)

SPEAKER_COLORS = ["primary", "success", "info", "warning", "danger", "secondary", "dark"]


@bp.get("/")
def index():
    with db_session() as db:
        jobs = db.execute(
            select(AudioJob).order_by(desc(AudioJob.created_at))
        ).scalars().all()

    return render_template(
        "index.html",
        form=UploadAudioForm(),
        jobs=jobs,
    )


@bp.post("/upload")
def upload_audio():
    from tasks.process_audio import process_audio_task

    form = UploadAudioForm()
    if not form.validate_on_submit():
        for field, errs in form.errors.items():
            for e in errs:
                flash(f"{field}: {e}", "danger")
        return redirect(url_for("main.index"))

    from flask import current_app

    fs = form.audio.data
    safe = secure_filename(fs.filename or "audio.bin")

    with db_session() as db:
        job = AudioJob(
            title=form.title.data,
            source_language=form.source_language.data,
            translate_to_english=bool(form.translate_to_english.data),
            status=Status.UPLOADED,
            audio_storage_key="__pending__",
        )
        db.add(job)
        db.flush()

        key = f"uploads/audio/{job.id}/original_{safe}"
        current_app.storage.save_upload(key, fs)
        job.audio_storage_key = key
        job_id = job.id

    process_audio_task.delay(job_id)
    flash("Audio uploaded. Processing started.", "success")
    return redirect(url_for("main.detail", job_id=job_id))


@bp.get("/job/<int:job_id>")
def detail(job_id: int):
    with db_session() as db:
        job = db.get(AudioJob, job_id)
        if not job:
            abort(404)
        result = job.result

    transcript_segments = []
    translation_segments = []
    if result and result.segments_json:
        data = json.loads(result.segments_json)
        transcript_segments = data.get("transcript_segments", [])
        translation_segments = data.get("translation_segments", [])

    def _build_segments(raw_segments):
        speakers = list(dict.fromkeys(s.get("speaker", "Speaker") for s in raw_segments))
        color_map = {sp: SPEAKER_COLORS[i % len(SPEAKER_COLORS)] for i, sp in enumerate(speakers)}
        return [
            {
                "timestamp": fmt_ts(s.get("start", 0)),
                "speaker": s.get("speaker", "Speaker"),
                "text": s.get("text", ""),
                "color": color_map.get(s.get("speaker", "Speaker"), "secondary"),
            }
            for s in raw_segments
        ]

    return render_template(
        "detail.html",
        job=job,
        result=result,
        transcript_segments=_build_segments(transcript_segments),
        translation_segments=_build_segments(translation_segments) if translation_segments else [],
    )


@bp.post("/delete/<int:job_id>")
def delete_job(job_id: int):
    from flask import current_app

    with db_session() as db:
        job = db.get(AudioJob, job_id)
        if not job:
            abort(404)

        try:
            if job.audio_storage_key:
                path = current_app.storage.resolve_path(job.audio_storage_key)
                if os.path.exists(path):
                    os.remove(path)
        except Exception:
            pass

        db.delete(job)

    flash("Job deleted.", "success")
    return redirect(url_for("main.index"))


@bp.get("/download/<int:job_id>/<content_type>")
def download(job_id: int, content_type: str):
    if content_type not in ("transcript", "translation"):
        abort(404)

    with db_session() as db:
        job = db.get(AudioJob, job_id)
        if not job or not job.result:
            abort(404)

        if content_type == "transcript":
            text = job.result.transcript or ""
            label = "Transcript"
        else:
            text = job.result.translation or ""
            if not text:
                abort(404)
            label = "Translation (EN)"

        title = job.title

    pdf_bytes = text_to_pdf_bytes(f"{title} - {label}", text)
    bio = BytesIO(pdf_bytes)
    bio.seek(0)
    filename = safe_filename(title) + f"_{content_type}.pdf"
    return send_file(bio, as_attachment=True, download_name=filename, mimetype="application/pdf")


@bp.get("/download/<int:job_id>/<content_type>/txt")
def download_txt(job_id: int, content_type: str):
    if content_type not in ("transcript", "translation"):
        abort(404)

    with db_session() as db:
        job = db.get(AudioJob, job_id)
        if not job or not job.result:
            abort(404)

        if content_type == "transcript":
            text = job.result.transcript or ""
        else:
            text = job.result.translation or ""
            if not text:
                abort(404)

        title = job.title

    bio = BytesIO(text.encode("utf-8"))
    bio.seek(0)
    filename = safe_filename(title) + f"_{content_type}.txt"
    return send_file(bio, as_attachment=True, download_name=filename, mimetype="text/plain")
