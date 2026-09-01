import os
import time
import uuid
import logging
from pathlib import Path

import urllib3
import requests

from dotenv import load_dotenv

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

load_dotenv()


# ------------------------------------------------------------
# TranscriptionSuite
# ------------------------------------------------------------

TRANSCRIPTIONSUITE_URL = os.environ.get(
    "TRANSCRIPTIONSUITE_URL",
    "https://192.168.20.20:9786",
).rstrip("/")


TRANSCRIPTIONSUITE_TOKEN = os.environ.get(
    "TRANSCRIPTIONSUITE_TOKEN",
    "",
).strip()


TRANSCRIPTIONSUITE_VERIFY_SSL = (
    os.environ.get(
        "TRANSCRIPTIONSUITE_VERIFY_SSL",
        "false",
    ).lower()
    == "true"
)


# Disable warnings when using the self-signed certificate.
if not TRANSCRIPTIONSUITE_VERIFY_SSL:
    urllib3.disable_warnings(
        urllib3.exceptions.InsecureRequestWarning
    )


# ------------------------------------------------------------
# Application
# ------------------------------------------------------------

MAX_UPLOAD_SIZE = int(
    os.environ.get(
        "MAX_UPLOAD_SIZE",
        str(2 * 1024 * 1024 * 1024),
    )
)

POLL_INTERVAL = float(
    os.environ.get(
        "POLL_INTERVAL",
        "2",
    )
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

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

DOWNLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# ============================================================
# Logging
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(
    "transcription-web"
)


# ============================================================
# TranscriptionSuite HTTP helpers
# ============================================================

def ts_headers():
    """
    HTTP headers used when communicating with
    TranscriptionSuite.

    TranscriptionSuite requires a Bearer token when
    TLS mode/authentication is enabled.
    """

    if not TRANSCRIPTIONSUITE_TOKEN:
        raise RuntimeError(
            "TRANSCRIPTIONSUITE_TOKEN no está configurado."
        )

    return {
        "Authorization": (
            f"Bearer {TRANSCRIPTIONSUITE_TOKEN}"
        )
    }


def ts_get(path, **kwargs):
    """
    GET request to TranscriptionSuite.
    """

    return requests.get(
        f"{TRANSCRIPTIONSUITE_URL}{path}",
        headers=ts_headers(),
        verify=TRANSCRIPTIONSUITE_VERIFY_SSL,
        **kwargs,
    )


def ts_post(path, **kwargs):
    """
    POST request to TranscriptionSuite.
    """

    return requests.post(
        f"{TRANSCRIPTIONSUITE_URL}{path}",
        headers=ts_headers(),
        verify=TRANSCRIPTIONSUITE_VERIFY_SSL,
        **kwargs,
    )


# ============================================================
# Utility functions
# ============================================================

def allowed_file(filename):
    """
    Check whether an uploaded file has an allowed extension.
    """

    if not filename or "." not in filename:
        return False

    extension = filename.rsplit(
        ".",
        1,
    )[1].lower()

    return extension in ALLOWED_EXTENSIONS


def format_timestamp(seconds, vtt=False):
    """
    Convert seconds to:

        SRT: HH:MM:SS,mmm
        VTT: HH:MM:SS.mmm
    """

    try:
        seconds = float(seconds)
    except (
        TypeError,
        ValueError,
    ):
        seconds = 0.0

    milliseconds = int(
        round(
            (seconds % 1) * 1000
        )
    )

    # Handle rounding to exactly 1000 ms.
    if milliseconds >= 1000:
        milliseconds = 0
        seconds += 1

    total_seconds = int(seconds)

    hours = total_seconds // 3600

    minutes = (
        total_seconds % 3600
    ) // 60

    secs = total_seconds % 60

    separator = "." if vtt else ","

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{secs:02d}"
        f"{separator}"
        f"{milliseconds:03d}"
    )


# ============================================================
# Result extraction
# ============================================================

def extract_text(result):
    """
    Extract transcription text from a TranscriptionSuite result.

    Depending on the server version, the actual result can be
    located at:

        result["text"]

    or:

        result["transcription"]["text"]

    or recursively under result["result"].
    """

    if not isinstance(
        result,
        dict,
    ):
        return ""


    # Direct result.text
    text = result.get(
        "text"
    )

    if (
        isinstance(text, str)
        and text.strip()
    ):
        return text


    # result.transcription.text
    transcription = result.get(
        "transcription"
    )

    if isinstance(
        transcription,
        dict,
    ):
        text = transcription.get(
            "text"
        )

        if isinstance(
            text,
            str,
        ):
            return text


    # Nested result
    nested = result.get(
        "result"
    )

    if isinstance(
        nested,
        dict,
    ):
        return extract_text(
            nested
        )


    return ""


def extract_segments(result):
    """
    Extract transcription segments.

    Speaker information is normally stored directly in each
    segment, for example:

        {
            "start": 0.0,
            "end": 3.2,
            "text": "...",
            "speaker": "SPEAKER_00"
        }
    """

    if not isinstance(
        result,
        dict,
    ):
        return []


    candidates = [
        result.get(
            "segments"
        ),

        (
            result.get(
                "transcription",
                {},
            ).get(
                "segments"
            )
            if isinstance(
                result.get(
                    "transcription"
                ),
                dict,
            )
            else None
        ),
    ]


    for segments in candidates:

        if isinstance(
            segments,
            list,
        ):
            return segments


    nested = result.get(
        "result"
    )

    if isinstance(
        nested,
        dict,
    ):
        return extract_segments(
            nested
        )


    return []


def extract_num_speakers(result):
    """
    Extract the number of detected speakers.
    """

    if not isinstance(
        result,
        dict,
    ):
        return 0


    value = result.get(
        "num_speakers",
        0,
    )

    try:
        return int(value or 0)
    except (
        TypeError,
        ValueError,
    ):
        pass


    transcription = result.get(
        "transcription"
    )

    if isinstance(
        transcription,
        dict,
    ):
        value = transcription.get(
            "num_speakers",
            0,
        )

        try:
            return int(value or 0)
        except (
            TypeError,
            ValueError,
        ):
            pass


    nested = result.get(
        "result"
    )

    if isinstance(
        nested,
        dict,
    ):
        return extract_num_speakers(
            nested
        )


    return 0


# ============================================================
# Speaker utilities
# ============================================================

def get_segment_speaker(segment):
    """
    Obtain speaker label from a segment.

    TranscriptionSuite normally uses "speaker", but accepting
    a couple of alternative keys makes the web interface more
    tolerant of result format changes.
    """

    if not isinstance(
        segment,
        dict,
    ):
        return None


    for key in (
        "speaker",
        "speaker_id",
        "speaker_label",
    ):

        value = segment.get(
            key
        )

        if (
            isinstance(value, str)
            and value.strip()
        ):
            return value.strip()


    return None


# ============================================================
# Export
# ============================================================

def generate_srt(
    segments,
    include_speaker=True,
):
    """
    Generate SRT subtitles.

    When diarization is available, the speaker label is added
    before the text.
    """

    lines = []

    subtitle_index = 1

    for segment in segments:

        if not isinstance(
            segment,
            dict,
        ):
            continue


        start = segment.get(
            "start",
            0,
        )

        end = segment.get(
            "end",
            start,
        )


        text = (
            segment.get("text")
            or segment.get("transcript")
            or ""
        ).strip()


        if not text:
            continue


        speaker = get_segment_speaker(
            segment
        )


        if (
            include_speaker
            and speaker
        ):
            text = (
                f"{speaker}: {text}"
            )


        lines.append(
            str(subtitle_index)
        )

        lines.append(
            f"{format_timestamp(start)} "
            f"--> "
            f"{format_timestamp(end)}"
        )

        lines.append(
            text
        )

        lines.append("")

        subtitle_index += 1


    return "\n".join(lines)


def generate_vtt(
    segments,
    include_speaker=True,
):
    """
    Generate WebVTT subtitles.
    """

    lines = [
        "WEBVTT",
        "",
    ]


    for segment in segments:

        if not isinstance(
            segment,
            dict,
        ):
            continue


        start = segment.get(
            "start",
            0,
        )

        end = segment.get(
            "end",
            start,
        )


        text = (
            segment.get("text")
            or segment.get("transcript")
            or ""
        ).strip()


        if not text:
            continue


        speaker = get_segment_speaker(
            segment
        )


        if (
            include_speaker
            and speaker
        ):
            text = (
                f"{speaker}: {text}"
            )


        lines.append(
            f"{format_timestamp(start, vtt=True)} "
            f"--> "
            f"{format_timestamp(end, vtt=True)}"
        )

        lines.append(
            text
        )

        lines.append("")


    return "\n".join(lines)


# ============================================================
# Routes
# ============================================================

@app.get("/")
def index():
    return render_template(
        "index.html"
    )


# ------------------------------------------------------------
# Health
# ------------------------------------------------------------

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
                "transcriptionsuite_status": (
                    response.status_code
                ),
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


    except RuntimeError as exc:

        return jsonify(
            {
                "ok": False,
                "error": str(exc),
            }
        ), 503


# ------------------------------------------------------------
# Start transcription
# ------------------------------------------------------------

@app.post("/api/transcribe")
def transcribe():

    if "file" not in request.files:

        return jsonify(
            {
                "error": (
                    "No se recibió ningún archivo."
                )
            }
        ), 400


    uploaded_file = request.files[
        "file"
    ]


    if not uploaded_file.filename:

        return jsonify(
            {
                "error": (
                    "No se seleccionó ningún archivo."
                )
            }
        ), 400


    if not allowed_file(
        uploaded_file.filename
    ):

        return jsonify(
            {
                "error": (
                    "Tipo de archivo no permitido. "
                    "Formatos permitidos: "
                    + ", ".join(
                        sorted(
                            ALLOWED_EXTENSIONS
                        )
                    )
                )
            }
        ), 400


    original_filename = (
        uploaded_file.filename
    )


    safe_filename = secure_filename(
        original_filename
    )


    if not safe_filename:

        return jsonify(
            {
                "error": (
                    "Nombre de archivo no válido."
                )
            }
        ), 400


    unique_name = (
        f"{uuid.uuid4().hex}_"
        f"{safe_filename}"
    )


    upload_path = (
        UPLOAD_DIR
        / unique_name
    )


    try:

        uploaded_file.save(
            upload_path
        )


        logger.info(
            "Received file: %s",
            original_filename,
        )


        # ----------------------------------------------------
        # Parameters
        # ----------------------------------------------------

        language = request.form.get(
            "language",
            "",
        ).strip()


        enable_diarization = (
            request.form.get(
                "diarization",
                "false",
            ).lower()
            == "true"
        )


        enable_word_timestamps = (
            request.form.get(
                "word_timestamps",
                "false",
            ).lower()
            == "true"
        )


        # Number of speakers.
        expected_speakers_raw = (
            request.form.get(
                "expected_speakers",
                "",
            ).strip()
        )


        expected_speakers = None


        if expected_speakers_raw:

            try:

                expected_speakers = int(
                    expected_speakers_raw
                )

            except ValueError:

                return jsonify(
                    {
                        "error": (
                            "La cantidad de "
                            "hablantes debe ser "
                            "un número entero."
                        )
                    }
                ), 400


            if not 1 <= expected_speakers <= 10:

                return jsonify(
                    {
                        "error": (
                            "La cantidad de "
                            "hablantes debe estar "
                            "entre 1 y 10."
                        )
                    }
                ), 400


        # ----------------------------------------------------
        # Optional diarization engine
        # ----------------------------------------------------

        diarization_engine = (
            request.form.get(
                "diarization_engine",
                "",
            ).strip()
        )


        # ----------------------------------------------------
        # Parallel diarization
        # ----------------------------------------------------

        parallel_diarization_raw = (
            request.form.get(
                "parallel_diarization",
                "",
            ).strip().lower()
        )


        parallel_diarization = None


        if parallel_diarization_raw in {
            "true",
            "false",
        }:

            parallel_diarization = (
                parallel_diarization_raw
                == "true"
            )


        # ----------------------------------------------------
        # Multitrack
        # ----------------------------------------------------

        multitrack = (
            request.form.get(
                "multitrack",
                "false",
            ).lower()
            == "true"
        )


        # ----------------------------------------------------
        # Build request to TranscriptionSuite
        # ----------------------------------------------------

        data = {}


        if language:
            data["language"] = language


        # IMPORTANT:
        #
        # TranscriptionSuite's /import endpoint uses
        # "diarization", not "enable_diarization".
        #
        # This is the key correction.
        if enable_diarization:

            data[
                "diarization"
            ] = "true"


        if enable_word_timestamps:

            data[
                "word_timestamps"
            ] = "true"


        if expected_speakers is not None:

            data[
                "expected_speakers"
            ] = str(
                expected_speakers
            )


        if parallel_diarization is not None:

            data[
                "parallel_diarization"
            ] = (
                "true"
                if parallel_diarization
                else "false"
            )


        if diarization_engine:

            data[
                "diarization_engine"
            ] = diarization_engine


        if multitrack:

            data[
                "multitrack"
            ] = "true"


        logger.info(
            "TranscriptionSuite request: "
            "diarization=%s, "
            "expected_speakers=%s, "
            "parallel_diarization=%s, "
            "diarization_engine=%s, "
            "word_timestamps=%s",
            enable_diarization,
            expected_speakers,
            parallel_diarization,
            diarization_engine or "(default)",
            enable_word_timestamps,
        )


        # ----------------------------------------------------
        # Upload to TranscriptionSuite
        # ----------------------------------------------------

        with open(
            upload_path,
            "rb",
        ) as audio_file:

            files = {
                "file": (
                    safe_filename,
                    audio_file,
                    uploaded_file.mimetype
                    or "application/octet-stream",
                )
            }


            response = ts_post(
                "/api/transcribe/import",
                files=files,
                data=data,
                timeout=120,
            )


        # ----------------------------------------------------
        # HTTP error
        # ----------------------------------------------------

        if not response.ok:

            logger.error(
                "TranscriptionSuite returned "
                "HTTP %s: %s",
                response.status_code,
                response.text[:2000],
            )


            return jsonify(
                {
                    "error": (
                        "TranscriptionSuite "
                        "rechazó el archivo."
                    ),
                    "details": response.text,
                }
            ), 502


        # ----------------------------------------------------
        # JSON response
        # ----------------------------------------------------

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


        job_id = ts_result.get(
            "job_id"
        )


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
                "diarization": (
                    enable_diarization
                ),
                "expected_speakers": (
                    expected_speakers
                ),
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


    except RuntimeError as exc:

        return jsonify(
            {
                "error": str(exc)
            }
        ), 500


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


# ------------------------------------------------------------
# Job status/result
# ------------------------------------------------------------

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
            f"/api/transcribe/result/{job_id}",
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
        # Failed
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
            )


        # ----------------------------------------------------
        # Other HTTP errors
        # ----------------------------------------------------

        if not response.ok:

            return jsonify(
                {
                    "status": "error",
                    "job_id": job_id,
                    "http_status": (
                        response.status_code
                    ),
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


        text = extract_text(
            result
        )


        segments = extract_segments(
            result
        )


        num_speakers = (
            extract_num_speakers(
                result
            )
        )


        # Determine whether speaker labels are actually
        # present in the returned segments.
        speakers = sorted(
            {
                get_segment_speaker(
                    segment
                )
                for segment in segments
                if get_segment_speaker(
                    segment
                )
            }
        )


        if speakers:

            num_speakers = max(
                num_speakers,
                len(speakers),
            )


        return jsonify(
            {
                "status": "completed",
                "job_id": job_id,
                "text": text,
                "segments": segments,
                "num_speakers": num_speakers,
                "speakers": speakers,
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


    except RuntimeError as exc:

        return jsonify(
            {
                "status": "error",
                "job_id": job_id,
                "error": str(exc),
            }
        ), 500


# ============================================================
# Export
# ============================================================

@app.post("/api/export")
def export_result():

    payload = request.get_json(
        silent=True
    )


    if not payload:

        return jsonify(
            {
                "error": "JSON inválido."
            }
        ), 400


    format_name = payload.get(
        "format",
        "txt",
    )


    text = payload.get(
        "text",
        "",
    )


    segments = payload.get(
        "segments",
        [],
    )


    if format_name not in {
        "txt",
        "srt",
        "vtt",
    }:

        return jsonify(
            {
                "error": (
                    "Formato no permitido."
                )
            }
        ), 400


    include_speaker = payload.get(
        "include_speaker",
        True,
    )


    if format_name == "txt":

        # For TXT, if diarization is available, generate
        # speaker-labelled text from segments.
        if (
            include_speaker
            and any(
                get_segment_speaker(s)
                for s in segments
                if isinstance(s, dict)
            )
        ):

            lines = []

            for segment in segments:

                if not isinstance(
                    segment,
                    dict,
                ):
                    continue


                segment_text = (
                    segment.get("text")
                    or segment.get("transcript")
                    or ""
                ).strip()


                if not segment_text:
                    continue


                speaker = (
                    get_segment_speaker(
                        segment
                    )
                )


                if speaker:

                    lines.append(
                        f"{speaker}: "
                        f"{segment_text}"
                    )

                else:

                    lines.append(
                        segment_text
                    )


            content = "\n".join(
                lines
            )

        else:

            content = text


        mimetype = (
            "text/plain; charset=utf-8"
        )

        extension = "txt"


    elif format_name == "srt":

        content = generate_srt(
            segments,
            include_speaker=include_speaker,
        )

        mimetype = (
            "application/x-subrip"
        )

        extension = "srt"


    else:

        content = generate_vtt(
            segments,
            include_speaker=include_speaker,
        )

        mimetype = (
            "text/vtt"
        )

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
def request_entity_too_large(
    error,
):

    return jsonify(
        {
            "error": (
                "El archivo supera el "
                "tamaño máximo permitido."
            )
        }
    ), 413


@app.errorhandler(Exception)
def handle_exception(
    error,
):

    logger.exception(
        "Unhandled application exception"
    )


    return jsonify(
        {
            "error": (
                "Error interno del servidor."
            )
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
