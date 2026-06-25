import os

from dotenv import load_dotenv
from celery import Celery

load_dotenv()

celery_app = Celery(
    "maisa",
    broker=os.environ["REDIS_URL"],
    backend=os.environ["REDIS_URL"],
    include=["tasks.process_audio"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)
