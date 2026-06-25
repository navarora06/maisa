# MAISA Audio Transcriber

Upload audio, transcribe with Azure Speech, optionally translate to English with Azure Translator.

---

## 1. Azure setup (Portal)

Create a **new resource group**. Use the **same region** for both services (e.g. West Europe).

### Create the resource group

1. Go to [https://portal.azure.com](https://portal.azure.com)
2. Search **Resource groups** → **Create**
3. Name: e.g. `rg-maisa-transcriber`
4. Region: pick one close to you (e.g. **West Europe**)
5. **Review + create**

### Create Speech service (transcription)

1. Open your new resource group → **Create**
2. Search **Speech service** → **Create**
3. Fill in:
   - **Resource group**: `rg-maisa-transcriber`
   - **Region**: same as above
   - **Name**: e.g. `maisa-speech`
   - **Pricing tier**: Standard S0
4. **Review + create** → wait until deployed
5. Open the resource → left menu **Keys and Endpoint**
6. Copy **Key 1** → this is `AZURE_SPEECH_KEY`
7. Copy **Location/Region** (e.g. `westeurope`) → this is `AZURE_SPEECH_REGION`

### Create Translator service (translation)

1. Back in your resource group → **Create**
2. Search **Translator** → **Create**
3. Fill in:
   - **Resource group**: `rg-maisa-transcriber`
   - **Region**: same as Speech
   - **Name**: e.g. `maisa-translator`
   - **Pricing tier**: Free F0 (or Standard S1 for production)
4. **Review + create** → wait until deployed
5. Open the resource → **Keys and Endpoint**
6. Copy **Key 1** → this is `AZURE_TRANSLATOR_KEY`
7. Copy **Location/Region** → this is `AZURE_TRANSLATOR_REGION`
8. Copy **Endpoint** (or use the default below) → this is `AZURE_TRANSLATOR_ENDPOINT`

   Default if not shown: `https://api.cognitive.microsofttranslator.com`

---

## 2. Configure `.env`

In the project folder:

```bash
cp .env.example .env
```

Open `.env` and fill in:

| Variable | Where to get it |
|----------|-----------------|
| `SECRET_KEY` | Any long random string (required — forms/CSRF break if empty) |
| `AZURE_SPEECH_KEY` | Speech resource → Keys and Endpoint → Key 1 |
| `AZURE_SPEECH_REGION` | Speech resource → Keys and Endpoint → Region |
| `AZURE_TRANSLATOR_KEY` | Translator resource → Keys and Endpoint → Key 1 |
| `AZURE_TRANSLATOR_REGION` | Translator resource → Keys and Endpoint → Region |
| `AZURE_TRANSLATOR_ENDPOINT` | Translator resource → Endpoint (or default in `.env.example`) |

Leave `DATABASE_URL`, `STORAGE_ROOT`, and `REDIS_URL` as they are for Docker.

---

## 3. Start the application

From the project folder:

```bash
docker compose up --build
```

Wait until you see the web and worker containers running (no crash loops).

Open in your browser: **http://localhost:8080**

The app runs on port **5000 inside Docker**; your machine maps it to **8080** via `WEB_PORT` in `.env`. Do not use port 5000 in the browser unless you changed `WEB_PORT=5000`.

(If 8080 is taken, set `WEB_PORT` in `.env` to another free port, e.g. `8081`, then restart.)

To stop: `Ctrl+C`, then optionally `docker compose down`.

---

## 4. Quick check

1. **Page loads** — you should see the upload form and an empty history table.
2. **Upload a short audio file** (30 seconds is enough for a smoke test):
   - Title: e.g. `Test upload`
   - Language: pick what is spoken in the file
   - Toggle translation on or off
   - Choose a file → **Upload & Process**
3. **Wait for READY** — the row in history should change from `PROCESSING` to `READY` (page auto-refreshes).
4. **Open the job** — click the title. You should see timestamped transcript segments with speaker labels.
5. **Download** — try **Download PDF** or **Download TXT**.

If status stays `FAILED`, check the error on the job page and confirm your Azure keys/regions in `.env` match the Portal values.

---

## Usage

- **Translate off** — transcription only, in the source language you selected.
- **Translate on** — transcription plus an English translation tab.
- Long files take longer; processing runs in the background worker.

---

## Environment variables

All config is in `.env`. See `.env.example` for the full list.

---

## Architecture

| Service | Role |
|---------|------|
| **web** | Flask UI — host port from `WEB_PORT` in `.env` (default **8080**) |
| **worker** | Celery — calls Azure Speech & Translator |
| **redis** | Task queue |
| **SQLite + volume** | Job metadata and results |

---

## Local development (without Docker)

Requires Python 3.11+, Redis, ffmpeg, and ffprobe installed locally.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in values

redis-server &
celery -A tasks.celery_app worker --loglevel=info &
python run.py
```

Open **http://localhost:8080** (or your `WEB_PORT`)
