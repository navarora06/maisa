import json
import logging

from tasks.celery_app import celery_app
from app.config import Config
from app.extensions import init_db
from app.models import AudioJob, AudioResult, Status
from app.storage import StorageBackend
from app.util import db_session, format_transcript
from services.azure_speech import transcribe_audio, translate_segments_to_en

log = logging.getLogger(__name__)


def _init():
    cfg = Config()
    init_db(cfg.DATABASE_URL)
    storage = StorageBackend(cfg.STORAGE_ROOT)
    return cfg, storage


@celery_app.task
def process_audio_task(job_id: int):
    """Transcribe audio via Azure Speech; optionally translate to English."""
    cfg, storage = _init()

    with db_session() as db:
        job = db.get(AudioJob, job_id)
        if not job:
            return
        job.status = Status.PROCESSING
        source_language = job.source_language
        translate = job.translate_to_english
        audio_key = job.audio_storage_key

    audio_path = storage.resolve_path(audio_key)
    log.info("Processing job %s (%s)", job_id, audio_path)

    try:
        segments = transcribe_audio(audio_path, language=source_language)
        transcript = format_transcript(segments)
        translation = None
        translation_segments = None

        if translate:
            en_segments = translate_segments_to_en(segments, source_language)
            translation = format_transcript(en_segments)
            translation_segments = en_segments

        with db_session() as db:
            job = db.get(AudioJob, job_id)
            if not job:
                return
            db.add(AudioResult(
                job_id=job_id,
                transcript=transcript,
                translation=translation,
                segments_json=json.dumps({
                    "transcript_segments": segments,
                    "translation_segments": translation_segments,
                }),
            ))
            job.status = Status.READY
            job.error_message = None

        log.info("Job %s ready", job_id)

    except Exception as exc:
        log.exception("Failed to process job %s", job_id)
        with db_session() as db:
            job = db.get(AudioJob, job_id)
            if job:
                job.status = Status.FAILED
                job.error_message = str(exc)[:2000]
