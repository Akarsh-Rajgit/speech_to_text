# Vaani (वाणी): Real-time Speech to Text
 
Vaani is a web application that transcribes speech in real time. You speak into your microphone in Hindi, English, or a mix of both, and the text appears on screen as you talk. Every recording is saved to a PostgreSQL database, and a history dashboard lets you view, search, edit, add, copy, and delete transcriptions.
 
**Live demo:** https://speech-to-text-pa2u.onrender.com/
 
---
 
## Important: performance of the live deployment
 
> **The deployed website is much slower than the same application running on localhost.**
>
> Vaani is hosted on the **free tier** of a web hosting service. Free instances are given only a small fraction of a CPU, and the service is deliberately cheap so that its computation cost stays minimal. That saving is paid for with speed. When using the live demo, expect the following:
>
> | Stage | Observed time on the free instance |
> |---|---|
> | Booting the site in the browser (cold start) | about 50 to 60 seconds |
> | Starting a recording for speech | about 2 to 3 minutes |
> | Receiving the transcribed output | more than 15 to 20 minutes |
>
> Because only a fraction of the free CPU is available to the service, the connection between the browser and the server may also **drop and reconnect** during use. The recording button can stay on "Saving…" for a long time when this happens.
>
> These delays come from the hosting plan, not from the application code. Run locally, or on a paid instance with dedicated CPU, Vaani responds at normal real-time speed.
 
---
 
## Table of contents
 
1. [Features](#features)
2. [Tech stack](#tech-stack)
3. [How it works](#how-it-works)
4. [Project structure](#project-structure)
5. [Getting started](#getting-started)
6. [Environment variables](#environment-variables)
7. [Using the application](#using-the-application)
8. [REST API reference](#rest-api-reference)
9. [Real-time (WebSocket) events](#real-time-websocket-events)
10. [Database schema](#database-schema)
11. [Deployment](#deployment)
12. [Known limitations](#known-limitations)
 
---
 
## Features
 
- **Live transcription:** words appear on screen within a couple of seconds of being spoken.
- **Multilingual speech:** handles Hindi, English, and mixed Hindi-English (Hinglish) sentences, with a language selector (Auto-detect, Hindi, English).
- **Saved history:** each recording is stored in PostgreSQL with its title, text, detected language, duration, and timestamps.
- **Full CRUD dashboard:**
  - **Create:** record live, or add a transcription manually.
  - **Read:** browse a paginated list and search titles and text.
  - **Update:** edit a title, language code, or the text itself.
  - **Delete:** remove a transcription with a confirmation prompt.
- **Copy to clipboard** for any saved transcription.
- **Devanagari-friendly design:** the interface uses the Hind typeface, which renders Hindi and English text consistently.
 
---
 
## Tech stack
 
| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Real-time transport | Flask-SocketIO (WebSocket) with `simple-websocket` |
| Speech recognition | Whisper `whisper-large-v3-turbo` through the Groq API |
| Database | PostgreSQL, accessed with Flask-SQLAlchemy and `psycopg2` |
| Production server | Gunicorn |
| Frontend | HTML, CSS, and vanilla JavaScript (Web Audio API with an AudioWorklet) |
| Hosting | Render (free web service) |
 
---
 
## How it works
 
### Speech recognition
 
Vaani sends audio to the **Groq API**, which runs OpenAI's Whisper large-v3-turbo model on its own hardware. The model runs in the cloud rather than inside the web service, which keeps the app light on memory and CPU and makes it practical to host on a small instance.
 
The `Transcriber` class in `app/transcriber.py`:
 
1. Creates a single shared Groq client, using the `GROQ_API_KEY` setting or environment variable.
2. Converts the incoming audio (a 16 kHz NumPy array) into an in-memory mono 16-bit WAV file.
3. Calls the transcription endpoint with `whisper-large-v3-turbo` and `verbose_json` as the response format.
4. Passes the selected language, if one was chosen, and an optional prompt (`WHISPER_PROMPT`) that guides the model toward mixed Hindi and English vocabulary.
5. Returns the transcribed text and the detected language.
 
### Streaming flow
 
```
Browser microphone
   -> AudioWorklet downsamples to 16 kHz, mono, 16-bit PCM
   -> chunks of about 0.2 s sent over Socket.IO ("audio")
   -> server appends the chunks to the session buffer
   -> every few seconds the buffer is sent to Groq
   -> the draft text is pushed back to the browser ("transcript")
   -> on "Stop and save", a final transcription is made and saved to PostgreSQL
   -> the browser receives the saved record ("final") and refreshes the history
```
 
Key behaviours:
 
- **Draft and committed text:** the latest transcription of the current buffer is shown as a lighter "draft". Once the buffer reaches `MAX_SEGMENT_SECONDS`, its text is locked in and the buffer is cleared, so audio sent for transcription never grows without limit.
- **One request at a time per session:** if a transcription is still running when the next interval arrives, that interval is skipped instead of queued.
- **Session state lives in memory:** each connected browser has its own recording session on the server, which is why the app should run as a single worker process.
 
---
 
## Project structure
 
```
speech-to-text/
├── app/
│   ├── __init__.py          Application factory: extensions, blueprints, table creation
│   ├── api.py               REST API for transcription CRUD
│   ├── extensions.py        SQLAlchemy and SocketIO instances
│   ├── models.py            Transcription database model
│   ├── sockets.py           Live recording sessions and Socket.IO event handlers
│   ├── transcriber.py       Groq Whisper client wrapper
│   ├── views.py             Home page and health check routes
│   ├── static/
│   │   ├── css/style.css    Dashboard styles
│   │   └── js/
│   │       ├── app.js           Frontend logic: recording, history list, edit dialog
│   │       └── pcm-worklet.js   AudioWorklet that converts mic audio to 16 kHz PCM
│   └── templates/
│       └── index.html       Single-page dashboard
├── config.py                Settings loaded from environment variables
├── docker-compose.yml       Optional local PostgreSQL container
├── requirements.txt         Python dependencies
├── run.py                   Development entry point
└── .env.example             Template for environment variables
```
 
---
 
## Getting started
 
### Prerequisites
 
- Python 3.10 or newer
- A PostgreSQL database, either local or cloud-hosted
- A free [Groq API key](https://console.groq.com/)
- A modern browser (Chrome, Edge, or Firefox) with a working microphone
 
### 1. Get the code and create a virtual environment
 
Windows (PowerShell):
 
```
python -m venv .venv
.venv\Scripts\Activate.ps1
```
 
macOS and Linux:
 
```
python3 -m venv .venv
source .venv/bin/activate
```
 
### 2. Install dependencies
 
```
pip install -r requirements.txt
```
 
### 3. Set up the database
 
Create an empty PostgreSQL database named `speech_to_text`. The application creates the `transcriptions` table automatically on startup, but it does not create the database itself.
 
For a quick local database with Docker (Docker Desktop must be running):
 
```
docker compose up -d
```
 
If another PostgreSQL server already uses port 5432 on your machine, change the port mapping in `docker-compose.yml` (for example to `5433:5432`) and use that port in `DATABASE_URL`.
 
### 4. Configure environment variables
 
Copy `.env.example` to `.env` and fill in your values:
 
```
SECRET_KEY=your-long-random-string
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/speech_to_text
GROQ_API_KEY=your-groq-api-key
PARTIAL_INTERVAL_SECONDS=2
MAX_SEGMENT_SECONDS=20
```
 
Generate a secret key with:
 
```
python -c "import secrets; print(secrets.token_hex(32))"
```
 
If your database password contains special characters such as `@`, `#`, or `/`, URL-encode them (for example, `@` becomes `%40`).
 
### 5. Run the application
 
```
python run.py
```
 
Open `http://localhost:5000` and allow microphone access when the browser asks. Microphone access works on `localhost` and on HTTPS sites only.
 
---
 
## Environment variables
 
| Variable | Required | Default | Description |
|---|---|---|---|
| `SECRET_KEY` | Yes (production) | `change-me` | Flask secret key. Always set your own value in production. |
| `DATABASE_URL` | Yes | Local PostgreSQL URL | SQLAlchemy connection string for PostgreSQL. |
| `GROQ_API_KEY` | Yes | None | API key used to call Groq's Whisper transcription. |
| `WHISPER_PROMPT` | No | Hindi-English hint text | Prompt sent with each request to guide mixed-language transcription. |
| `PARTIAL_INTERVAL_SECONDS` | No | `2` | How much new audio must arrive before the next live draft is requested. |
| `MAX_SEGMENT_SECONDS` | No | `20` | Buffer length at which the draft text is locked in and the buffer is reset. |
| `HOST` | No | `0.0.0.0` | Host used by `run.py`. |
| `PORT` | No | `5000` | Port used by `run.py`. |
 
Increasing `PARTIAL_INTERVAL_SECONDS` reduces the number of API calls and the server load, at the cost of slower-updating live text.
 
---
 
## Using the application
 
### Recording
 
1. Optionally type a **title** for the recording.
2. Choose a **language**:
   - **Auto-detect:** the model decides on its own.
   - **Hindi (Hinglish):** best for Hindi-led sentences with English words mixed in.
   - **English:** for English-only speech.
3. Click **Start recording** and speak. Draft text appears in the transcript box as you talk.
4. Click **Stop and save**. The final text is saved and appears at the top of the history.
 
If you leave the title empty, the recording is named with the current date and time.
 
### Managing history
 
- **Search:** type in the search box to filter by title or text.
- **Edit:** change the title, language code, or text, then save.
- **Copy text:** copies the transcription to the clipboard.
- **Delete:** removes the record after you confirm.
- **Add transcription:** creates a record manually without recording.
- **Pagination:** move between pages with Previous and Next.
 
---
 
## REST API reference
 
Base path: `/api/transcriptions`. All request and response bodies are JSON. Errors return `{"error": "message"}` with an appropriate status code.
 
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/transcriptions` | List transcriptions, newest first, with search and pagination. |
| `GET` | `/api/transcriptions/<id>` | Get one transcription. |
| `POST` | `/api/transcriptions` | Create a transcription. |
| `PUT` | `/api/transcriptions/<id>` | Replace a transcription's fields. Requires `title` and `content`. |
| `PATCH` | `/api/transcriptions/<id>` | Update only the fields you send. |
| `DELETE` | `/api/transcriptions/<id>` | Delete a transcription. Returns `204 No Content`. |
| `GET` | `/health` | Health check. Returns `{"status": "ok"}`. |
 
### List query parameters
 
| Parameter | Default | Description |
|---|---|---|
| `page` | `1` | Page number. |
| `per_page` | `8` | Items per page, from 1 to 100. |
| `q` | empty | Case-insensitive search across title and content. |
 
Example response:
 
```json
{
  "items": [
    {
      "id": 12,
      "title": "Team meeting",
      "content": "Kal ki meeting में हम project का deadline discuss करेंगे।",
      "language": "hi",
      "duration_seconds": 14.2,
      "created_at": "2026-12-09T00:17:21.000000+00:00",
      "updated_at": "2026-12-09T00:17:21.000000+00:00"
    }
  ],
  "page": 1,
  "pages": 1,
  "total": 1
}
```
 
### Create
 
```
POST /api/transcriptions
Content-Type: application/json
```
 
```json
{
  "title": "Voice note",
  "content": "Hello, नमस्ते",
  "language": "hi"
}
```
 
`title` is required (up to 200 characters). `content`, `language` (up to 16 characters), and `duration_seconds` are optional.
 
---
 
## Real-time (WebSocket) events
 
The browser and server communicate over Socket.IO.
 
**Client to server**
 
| Event | Payload | Purpose |
|---|---|---|
| `start` | `{ "language": "auto" \| "hi" \| "en", "title": "..." }` | Begin a recording session. |
| `audio` | Binary: 16 kHz, mono, 16-bit PCM | Stream a chunk of microphone audio. |
| `stop` | none | Finish the session, run the final transcription, and save the record. |
 
**Server to client**
 
| Event | Payload | Purpose |
|---|---|---|
| `started` | none | Confirms the session has begun. |
| `transcript` | `{ "committed": "...", "partial": "..." }` | Locked-in text plus the latest draft. |
| `final` | `{ "record": { ... } }` or `{ "record": null }` | The saved record, or `null` if no speech was detected. |
| `failure` | `{ "message": "..." }` | An error occurred during transcription. |
 
---
 
## Database schema
 
Table: `transcriptions`
 
| Column | Type | Notes |
|---|---|---|
| `id` | Integer | Primary key. |
| `title` | String(200) | Required. |
| `content` | Text | Required. The transcribed text. |
| `language` | String(16) | Language code such as `hi` or `en`. Optional. |
| `duration_seconds` | Float | Length of the recording. Defaults to `0`. |
| `created_at` | Timestamp with time zone | Set when the record is created. |
| `updated_at` | Timestamp with time zone | Refreshed on every update. |
 
Tables are created automatically on startup with `db.create_all()`. There is no migration tool yet, so changes to the model need manual database changes or a reset.
 
---
 
## Deployment
 
The live demo runs as a web service on Render's free plan, connected to a PostgreSQL database.
 
### Recommended settings
 
- **Start command:**
 
```
gunicorn -w 1 -k gthread --threads 100 run:app
```
 
- **Environment variables:** set `SECRET_KEY`, `DATABASE_URL`, and `GROQ_API_KEY` in the host's dashboard. Do not commit them.
- **Single worker:** keep `-w 1`. Live recording sessions are held in the memory of one process, so multiple workers would lose track of sessions.
- **HTTPS:** required for microphone access. Render provides it automatically.
- **Idle databases:** some cloud PostgreSQL providers pause idle databases, so the first query after a quiet period can fail. Adding `pool_pre_ping` and `pool_recycle` to the SQLAlchemy engine options makes the app recover cleanly.
 
### Free tier behaviour
 
On free plans, the service is typically suspended when idle and given a small share of CPU when running. This causes the long cold start, the slow start of recording, and the long wait for transcription results described at the top of this document. A paid instance with dedicated CPU removes most of these delays.
 
---
 
## Known limitations
 
- **Slow on the free hosting tier.** See the notice at the top of this document.
- **One worker only.** Sessions are stored in memory, so the app cannot scale across several worker processes without moving session state elsewhere.
- **API usage per draft.** Each live draft update is one request to the Groq API, so heavy use can reach Groq's rate limits.
- **Audio leaves your server.** Recorded speech is sent to a third-party API for transcription.
- **Mixed-language accuracy varies.** Whisper handles Hinglish well, but it can mislabel the language or mix scripts. Selecting "Hindi (Hinglish)" in the language dropdown usually helps.
- **No user accounts.** All saved transcriptions are visible to everyone who opens the site.
- **No database migrations.** The schema is created once and not versioned.
 
---
