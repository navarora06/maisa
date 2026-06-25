"""
Azure Speech transcription and Translator — adapted from WP3 tasks/azure_agent.py.
"""

import logging
import os
import subprocess
import tempfile
import threading
import time

import requests

from app.config import Config

log = logging.getLogger(__name__)
cfg = Config()


def _ensure_wav(audio_path: str) -> str:
    ext = os.path.splitext(audio_path)[1].lower()
    if ext == ".wav":
        return audio_path

    wav_path = tempfile.mktemp(suffix=".wav")
    log.info("Converting %s to WAV (16kHz mono): %s", ext, wav_path)
    subprocess.run(
        ["ffmpeg", "-y", "-i", audio_path, "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", wav_path],
        check=True,
        capture_output=True,
    )
    return wav_path


def _get_audio_duration(wav_path: str) -> float | None:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", wav_path],
            capture_output=True, text=True, check=True,
        )
        return float(result.stdout.strip())
    except Exception:
        return None


def _speaker_label(raw_id: str | None, mapping: dict) -> str:
    if not raw_id:
        return "Speaker"
    if raw_id not in mapping:
        mapping[raw_id] = chr(ord("A") + len(mapping))
    return f"Speaker {mapping[raw_id]}"


def _fmt_ts(seconds: float) -> str:
    mm = int(seconds // 60)
    ss = int(seconds % 60)
    return f"{mm:02d}:{ss:02d}"


def transcribe_audio(audio_path: str, language: str = "fi-FI") -> list[dict]:
    """Transcribe audio with speaker diarization using ConversationTranscriber."""
    import azure.cognitiveservices.speech as speechsdk

    wav_path = _ensure_wav(audio_path)

    try:
        total_duration = _get_audio_duration(wav_path)
        if total_duration:
            log.info("Audio duration: %.1f seconds", total_duration)

        speech_config = speechsdk.SpeechConfig(
            subscription=cfg.AZURE_SPEECH_KEY,
            region=cfg.AZURE_SPEECH_REGION,
        )
        speech_config.speech_recognition_language = language

        audio_config = speechsdk.AudioConfig(filename=wav_path)
        transcriber = speechsdk.transcription.ConversationTranscriber(
            speech_config=speech_config,
            audio_config=audio_config,
        )

        done = threading.Event()
        results: list[dict] = []
        errors: list[str] = []
        last_progress_pct = [0]

        def on_transcribed(evt):
            if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech:
                offset_s = evt.result.offset / 10_000_000
                duration_s = evt.result.duration / 10_000_000
                results.append({
                    "text": evt.result.text,
                    "offset_s": offset_s,
                    "duration_s": duration_s,
                    "speaker_id": evt.result.speaker_id,
                })

                if total_duration and total_duration > 0:
                    pct = min(int((offset_s + duration_s) / total_duration * 100), 99)
                    if pct >= last_progress_pct[0] + 5:
                        last_progress_pct[0] = pct
                        log.info("Transcription progress: %d%%", pct)

        def on_canceled(evt):
            if evt.cancellation_details.reason == speechsdk.CancellationReason.Error:
                errors.append(evt.cancellation_details.error_details)
            done.set()

        def on_stopped(_evt):
            done.set()

        transcriber.transcribed.connect(on_transcribed)
        transcriber.canceled.connect(on_canceled)
        transcriber.session_stopped.connect(on_stopped)

        log.info("Starting Azure ConversationTranscriber (language=%s)...", language)
        transcriber.start_transcribing_async().get()
        done.wait()
        transcriber.stop_transcribing_async().get()

        if errors:
            raise RuntimeError(f"Azure Speech error: {errors[0]}")

        speaker_map: dict[str, str] = {}
        segments = []
        for r in results:
            label = _speaker_label(r.get("speaker_id"), speaker_map)
            segments.append({
                "start": r["offset_s"],
                "end": r["offset_s"] + r["duration_s"],
                "speaker": label,
                "text": r["text"],
            })

        log.info("Transcription complete: %d segments", len(segments))
        return segments

    finally:
        if wav_path != audio_path and os.path.exists(wav_path):
            os.remove(wav_path)


def _translator_headers():
    return {
        "Ocp-Apim-Subscription-Key": cfg.AZURE_TRANSLATOR_KEY,
        "Ocp-Apim-Subscription-Region": cfg.AZURE_TRANSLATOR_REGION,
        "Content-Type": "application/json",
    }


def _translator_url():
    return f"{cfg.AZURE_TRANSLATOR_ENDPOINT.rstrip('/')}/translate"


def _source_lang_code(language: str) -> str:
    """fi-FI -> fi"""
    return language.split("-")[0].lower()


def _translate_batch(texts: list[str], from_lang: str) -> list[str]:
    url = _translator_url()
    params = {"api-version": "3.0", "from": from_lang, "to": "en"}
    headers = _translator_headers()
    body = [{"text": t} for t in texts]

    for attempt in range(8):
        resp = requests.post(url, params=params, headers=headers, json=body, timeout=60)
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            wait = int(retry_after) if retry_after else min(10 * (2 ** attempt), 120)
            log.warning("Translator 429 (attempt %d/8), retrying in %ds", attempt + 1, wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return [item["translations"][0]["text"] for item in resp.json()]

    resp.raise_for_status()
    return []


def translate_segments_to_en(segments: list[dict], source_language: str) -> list[dict]:
    """Translate segments in context groups for better quality."""
    if not segments:
        return segments

    from_lang = _source_lang_code(source_language)
    if from_lang == "en":
        return segments

    GROUP_SIZE = 5
    SEPARATOR = " ||| "
    INTER_BATCH_DELAY = 1.0
    translated = [""] * len(segments)
    total_groups = (len(segments) + GROUP_SIZE - 1) // GROUP_SIZE
    last_progress_pct = 0

    log.info("Translation: %d segments in %d groups", len(segments), total_groups)

    for start in range(0, len(segments), GROUP_SIZE):
        group = segments[start:start + GROUP_SIZE]
        group_texts = [s["text"] for s in group]
        group_num = (start // GROUP_SIZE) + 1

        joined = SEPARATOR.join(group_texts)
        result = _translate_batch([joined], from_lang)

        if result:
            parts = result[0].split("|||")
            for j, part in enumerate(parts):
                idx = start + j
                if idx < len(segments):
                    translated[idx] = part.strip()

            if len(parts) < len(group):
                for j in range(len(parts), len(group)):
                    idx = start + j
                    individual = _translate_batch([group_texts[j]], from_lang)
                    translated[idx] = individual[0] if individual else group_texts[j]
                    time.sleep(INTER_BATCH_DELAY)
        else:
            for j, s in enumerate(group):
                idx = start + j
                individual = _translate_batch([s["text"]], from_lang)
                translated[idx] = individual[0] if individual else s["text"]
                time.sleep(INTER_BATCH_DELAY)

        pct = int(group_num / total_groups * 100)
        if pct >= last_progress_pct + 10:
            last_progress_pct = pct
            log.info("Translation progress: %d%%", pct)

        if start + GROUP_SIZE < len(segments):
            time.sleep(INTER_BATCH_DELAY)

    return [{**s, "text": translated[i]} for i, s in enumerate(segments)]
