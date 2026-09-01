import os
import time
import uuid
import logging
from pathlib import Path
import urllib3

from dotenv import load_dotenv

import requests

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_file,
)
from werkzeug.utils import secure_filename


# ============================================================
# Configuration
# ============================================================

APP_DIR = Path("/opt/transcription-web")
UPLOAD_DIR = APP_DIR / "uploads"
DOWNLOAD_DIR = APP_DIR / "downloads"

# Cargar las variables del archivo .env
load_dotenv()

TRANSCRIPTIONSUITE_URL = os.environ.get(
    "TRANSCRIPTIONSUITE_URL",
    "https://192.168.20.20:9786",
).rstrip("/")

print(TRANSCRIPTIONSUITE_URL)

TRANSCRIPTIONSUITE_TOKEN = os.environ.get(
    "TRANSCRIPTIONSUITE_TOKEN",
    "")

TRANSCRIPTIONSUITE_VERIFY_SSL = os.environ.get(
    "TRANSCRIPTIONSUITE_VERIFY_SSL",
    "false"
).lower() == "true"


if not TRANSCRIPTIONSUITE_VERIFY_SSL:
    urllib3.disable_warnings(
        urllib3.exceptions.InsecureRequestWarning
    )


MAX_UPLOAD_SIZE = int(
    os.environ.get(
        "MAX_UPLOAD_SIZE",
        str(2 * 1024 * 1024 * 1024),
    )
)

POLL_INTERVAL = float(
    os.environ.get("POLL_INTERVAL", "2")
)

ALLOWED_EXTENSIONS = {
    "wav",
    "mp3",
    "m4a",
    "flac",
    "ogg",
    "opus",
    "aac",
    "webm",
    "mp4",
    "mkv",
    "avi",
    "mov",
}

# ============================================================
# Flask
# ============================================================

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE
app.config["JSON_AS_ASCII"] = False

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# Logging
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger("transcription-web")


# ============================================================
# Helpers
# ============================================================

def ts_headers():
    if not TRANSCRIPTIONSUITE_TOKEN:
        raise RuntimeError(
            "TRANSCRIPTIONSUITE_TOKEN no está configurado"
        )

    return {
        "Authorization": f"Bearer {TRANSCRIPTIONSUITE_TOKEN}"
    }


def ts_get(path, **kwargs):
    return requests.get(
        f"{TRANSCRIPTIONSUITE_URL}{path}",
        headers=ts_headers(),
        verify=TRANSCRIPTIONSUITE_VERIFY_SSL,
        **kwargs
    )


def ts_post(path, **kwargs):
    return requests.post(
        f"{TRANSCRIPTIONSUITE_URL}{path}",
        headers=ts_headers(),
        verify=TRANSCRIPTIONSUITE_VERIFY_SSL,
        **kwargs
    )

def allowed_file(filename):
    if not filename or "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_EXTENSIONS


def transcription_url(path):
    return f"{TRANSCRIPTIONSUITE_URL}{path}"


def extract_text(result):
    """
    Extract the transcription text from the result returned
    by TranscriptionSuite.

    The API normally returns:

        {
            "status": "completed",
            "result": {
                ...
            }
        }

    Depending on the TranscriptionSuite version, the actual
    transcription may be in result["text"] or
    result["transcription"]["text"].
    """

    if not isinstance(result, dict):
        return ""

    # Direct result.text
    text = result.get("text")

    if isinstance(text, str) and text.strip():
        return text

    # result.transcription.text
    transcription = result.get("transcription")

    if isinstance(transcription, dict):
        text = transcription.get("text")

        if isinstance(text, str):
            return text

    # Nested result
    nested = result.get("result")

    if isinstance(nested, dict):
        return extract_text(nested)

    return ""


def extract_segments(result):
    """
    Try to obtain segment information for SRT/VTT generation.
    """

    if not isinstance(result, dict):
        return []

    candidates = [
        result.get("segments"),
        result.get("transcription", {}).get("segments")
        if isinstance(result.get("transcription"), dict)
        else None,
    ]

    for segments in candidates:
        if isinstance(segments, list):
            return segments

    nested = result.get("result")

    if isinstance(nested, dict):
        return extract_segments(nested)

    return []


def format_timestamp(seconds, vtt=False):
    """
    Convert seconds to:

        SRT: HH:MM:SS,mmm
        VTT: HH:MM:SS.mmm
    """

    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        seconds = 0.0

    milliseconds = int(round((seconds % 1) * 1000))

    total_seconds = int(seconds)

    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60

    separator = "." if vtt else ","

    return (
        f"{hours:02d}:{minutes:02d}:{secs:02d}"
        f"{separator}{milliseconds:03d}"
    )


def generate_srt(segments):
    lines = []

    for index, segment in enumerate(segments, start=1):
        start = segment.get("start", 0)
        end = segment.get("end", start)

        text = (
            segment.get("text")
            or segment.get("transcript")
            or ""
        ).strip()

        if not text:
            continue

        lines.append(str(index))
        lines.append(
            f"{format_timestamp(start)} --> "
            f"{format_timestamp(end)}"
        )
        lines.append(text)
        lines.append("")

    return "\n".join(lines)


def generate_vtt(segments):
    lines = ["WEBVTT", ""]

    for segment in segments:
        start = segment.get("start", 0)
        end = segment.get("end", start)

        text = (
            segment.get("text")
            or segment.get("transcript")
            or ""
        ).strip()

        if not text:
            continue

        lines.append(
            f"{format_timestamp(start, vtt=True)} --> "
            f"{format_timestamp(end, vtt=True)}"
        )
        lines.append(text)
        lines.append("")

    return "\n".join(lines)


# ============================================================
# Routes
# ============================================================

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    """
    Check whether TranscriptionSuite is reachable.
    """

    try:
        response = ts_get(
            "/api/status",
            timeout=5,
        )

        return jsonify(
            {
                "ok": response.ok,
                "transcriptionsuite_status": response.status_code,
            }
        )

    except requests.RequestException as exc:

        logger.warning(
            "TranscriptionSuite health check failed: %s",
            exc,
        )

        return jsonify(
            {
                "ok": False,
                "error": str(exc),
            }
        ), 503


@app.post("/api/transcribe")
def transcribe():

    if "file" not in request.files:
        return jsonify(
            {
                "error": "No se recibió ningún archivo."
            }
        ), 400

    uploaded_file = request.files["file"]

    if not uploaded_file.filename:
        return jsonify(
            {
                "error": "No se seleccionó ningún archivo."
            }
        ), 400

    if not allowed_file(uploaded_file.filename):
        return jsonify(
            {
                "error": (
                    "Tipo de archivo no permitido. "
                    "Formatos permitidos: "
                    + ", ".join(sorted(ALLOWED_EXTENSIONS))
                )
            }
        ), 400

    original_filename = uploaded_file.filename

    safe_filename = secure_filename(original_filename)

    if not safe_filename:
        return jsonify(
            {
                "error": "Nombre de archivo no válido."
            }
        ), 400

    # Unique filename prevents collisions.
    unique_name = (
        f"{uuid.uuid4().hex}_{safe_filename}"
    )

    upload_path = UPLOAD_DIR / unique_name

    try:

        uploaded_file.save(upload_path)

        logger.info(
            "Received file: %s",
            original_filename,
        )

        # ----------------------------------------------------
        # Send file to TranscriptionSuite
        # ----------------------------------------------------

        language = request.form.get(
            "language",
            "",
        ).strip()

        enable_diarization = (
            request.form.get("diarization")
            == "true"
        )

        enable_word_timestamps = (
            request.form.get("word_timestamps")
            == "true"
        )

        data = {}

        if language:
            data["language"] = language

        if enable_diarization:
            data["enable_diarization"] = "true"

        if enable_word_timestamps:
            data["enable_word_timestamps"] = "true"

        with open(upload_path, "rb") as audio_file:

            files = {
                "file": (
                    safe_filename,
                    audio_file,
                    request.content_type,
                )
            }

            response = ts_post(                
                    "/api/transcribe/import"                ,
                files=files,
                data=data,
                timeout=120,

            )

        if not response.ok:

            logger.error(
                "TranscriptionSuite returned HTTP %s: %s",
                response.status_code,
                response.text[:1000],
            )

            return jsonify(
                {
                    "error": (
                        "TranscriptionSuite rechazó "
                        "el archivo."
                    ),
                    "details": response.text,
                }
            ), 502

        try:
            ts_result = response.json()

        except ValueError:

            return jsonify(
                {
                    "error": (
                        "TranscriptionSuite devolvió "
                        "una respuesta no válida."
                    )
                }
            ), 502

        job_id = ts_result.get("job_id")

        if not job_id:

            return jsonify(
                {
                    "error": (
                        "TranscriptionSuite no devolvió "
                        "un job_id."
                    ),
                    "response": ts_result,
                }
            ), 502

        logger.info(
            "TranscriptionSuite job started: %s",
            job_id,
        )

        return jsonify(
            {
                "job_id": job_id,
                "filename": original_filename,
            }
        )

    except requests.RequestException as exc:

        logger.exception(
            "Error communicating with TranscriptionSuite"
        )

        return jsonify(
            {
                "error": (
                    "No se pudo conectar con "
                    "TranscriptionSuite."
                ),
                "details": str(exc),
            }
        ), 502

    finally:

        # The file is no longer needed after the import
        # request has been accepted by TranscriptionSuite.
        try:
            upload_path.unlink(
                missing_ok=True
            )
        except Exception:
            logger.warning(
                "Could not remove temporary file: %s",
                upload_path,
            )


@app.get("/api/job/<job_id>")
def job_status(job_id):

    if not job_id:
        return jsonify(
            {
                "error": "Job ID inválido."
            }
        ), 400

    try:

        response = ts_get(
                f"/api/transcribe/result/{job_id}"            ,
            timeout=15,
        )

        # ----------------------------------------------------
        # Processing
        # ----------------------------------------------------

        if response.status_code == 202:

            return jsonify(
                {
                    "status": "processing",
                    "job_id": job_id,
                }
            )

        # ----------------------------------------------------
        # Failed / unavailable
        # ----------------------------------------------------

        if response.status_code == 410:

            try:
                payload = response.json()
            except ValueError:
                payload = {
                    "error": response.text
                }

            return jsonify(
                {
                    "status": "failed",
                    "job_id": job_id,
                    "result": payload,
                }
            ), 200

        # ----------------------------------------------------
        # Other HTTP errors
        # ----------------------------------------------------

        if not response.ok:

            return jsonify(
                {
                    "status": "error",
                    "job_id": job_id,
                    "http_status": response.status_code,
                    "error": response.text,
                }
            ), 502

        # ----------------------------------------------------
        # Completed
        # ----------------------------------------------------

        try:
            payload = response.json()

        except ValueError:

            return jsonify(
                {
                    "status": "error",
                    "job_id": job_id,
                    "error": (
                        "Respuesta JSON inválida."
                    ),
                }
            ), 502

        result = payload.get(
            "result",
            payload,
        )

        text = extract_text(result)
        segments = extract_segments(result)

        return jsonify(
            {
                "status": "completed",
                "job_id": job_id,
                "text": text,
                "segments": segments,
                "raw": result,
            }
        )

    except requests.RequestException as exc:

        logger.exception(
            "Error querying TranscriptionSuite job %s",
            job_id,
        )

        return jsonify(
            {
                "status": "error",
                "job_id": job_id,
                "error": str(exc),
            }
        ), 502


@app.post("/api/export")
def export_result():

    payload = request.get_json(silent=True)

    if not payload:
        return jsonify(
            {
                "error": "JSON inválido."
            }
        ), 400

    format_name = payload.get("format", "txt")
    text = payload.get("text", "")
    segments = payload.get("segments", [])

    if format_name not in {
        "txt",
        "srt",
        "vtt",
    }:
        return jsonify(
            {
                "error": "Formato no permitido."
            }
        ), 400

    if format_name == "txt":

        content = text
        mimetype = "text/plain; charset=utf-8"
        extension = "txt"

    elif format_name == "srt":

        content = generate_srt(segments)
        mimetype = "application/x-subrip"
        extension = "srt"

    else:

        content = generate_vtt(segments)
        mimetype = "text/vtt"
        extension = "vtt"

    filename = secure_filename(
        payload.get(
            "filename",
            "transcription",
        )
    )

    if not filename:
        filename = "transcription"

    output_path = (
        DOWNLOAD_DIR
        / f"{filename}.{extension}"
    )

    output_path.write_text(
        content,
        encoding="utf-8",
    )

    return send_file(
        output_path,
        mimetype=mimetype,
        as_attachment=True,
        download_name=output_path.name,
    )


# ============================================================
# Error handlers
# ============================================================

@app.errorhandler(413)
def request_entity_too_large(error):

    return jsonify(
        {
            "error": (
                "El archivo supera el tamaño máximo "
                "permitido."
            )
        }
    ), 413


@app.errorhandler(Exception)
def handle_exception(error):

    logger.exception(
        "Unhandled application exception"
    )

    return jsonify(
        {
            "error": "Error interno del servidor."
        }
    ), 500


# ============================================================
# Main
# ============================================================

if __name__ == "__main__":

    app.run(
        host="192.168.20.20",
        port=8090,
        debug=False,
    )
