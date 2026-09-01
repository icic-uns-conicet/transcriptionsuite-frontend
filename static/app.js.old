"use strict";


// ============================================================
// State
// ============================================================

let currentJobId = null;
let currentFilename = "transcription";
let currentSegments = [];

let pollingTimer = null;


// ============================================================
// DOM
// ============================================================

const form =
    document.getElementById("transcriptionForm");

const fileInput =
    document.getElementById("file");

const fileInfo =
    document.getElementById("fileInfo");

const startButton =
    document.getElementById("startButton");

const language =
    document.getElementById("language");

const diarization =
    document.getElementById("diarization");

const wordTimestamps =
    document.getElementById("wordTimestamps");

const progressSection =
    document.getElementById("progressSection");

const resultSection =
    document.getElementById("resultSection");

const errorSection =
    document.getElementById("errorSection");

const statusText =
    document.getElementById("statusText");

const progressBar =
    document.getElementById("progressBar");

const jobInfo =
    document.getElementById("jobInfo");

const transcriptionText =
    document.getElementById(
        "transcriptionText"
    );

const errorText =
    document.getElementById("errorText");


// ============================================================
// Utility
// ============================================================

function show(element) {
    element.classList.remove("hidden");
}


function hide(element) {
    element.classList.add("hidden");
}


function formatBytes(bytes) {

    if (bytes === 0) {
        return "0 bytes";
    }

    const units = [
        "bytes",
        "KB",
        "MB",
        "GB",
        "TB"
    ];

    const index =
        Math.floor(
            Math.log(bytes) /
            Math.log(1024)
        );

    return (
        parseFloat(
            (
                bytes /
                Math.pow(1024, index)
            ).toFixed(2)
        )
        + " "
        + units[index]
    );
}


function setProgress(percent) {

    percent =
        Math.max(
            0,
            Math.min(
                100,
                percent
            )
        );

    progressBar.style.width =
        percent + "%";
}


// ============================================================
// File selection
// ============================================================

fileInput.addEventListener(
    "change",
    function () {

        const file =
            fileInput.files[0];

        if (!file) {

            fileInfo.textContent =
                "";

            return;
        }

        fileInfo.textContent =
            `${file.name} — ${formatBytes(file.size)}`;

    }
);


// ============================================================
// Form submission
// ============================================================

form.addEventListener(
    "submit",
    async function (event) {

        event.preventDefault();

        hide(errorSection);
        hide(resultSection);

        const file =
            fileInput.files[0];

        if (!file) {

            showError(
                "Debe seleccionar un archivo."
            );

            return;
        }

        currentFilename =
            file.name.replace(
                /\.[^/.]+$/,
                ""
            );

        startButton.disabled =
            true;

        show(progressSection);

        setProgress(5);

        statusText.textContent =
            "Subiendo archivo...";

        jobInfo.textContent =
            "";

        const formData =
            new FormData();

        formData.append(
            "file",
            file
        );

        formData.append(
            "language",
            language.value
        );

        if (diarization.checked) {

            formData.append(
                "diarization",
                "true"
            );
        }

        if (wordTimestamps.checked) {

            formData.append(
                "word_timestamps",
                "true"
            );
        }


        try {

            const response =
                await fetch(
                    "/api/transcribe",
                    {
                        method: "POST",
                        body: formData
                    }
                );

            const payload =
                await response.json();

            if (!response.ok) {

                throw new Error(
                    payload.error ||
                    "No se pudo iniciar la transcripción."
                );
            }

            currentJobId =
                payload.job_id;

            jobInfo.textContent =
                "Trabajo: "
                + currentJobId;

            setProgress(10);

            statusText.textContent =
                "Archivo recibido. Procesando...";

            pollJob();

        }
        catch (error) {

            showError(
                error.message
            );

            resetButton();

        }

    }
);


// ============================================================
// Polling
// ============================================================

function pollJob() {

    if (pollingTimer) {

        clearTimeout(
            pollingTimer
        );
    }

    checkJob();

}


async function checkJob() {

    if (!currentJobId) {
        return;
    }

    try {

        const response =
            await fetch(
                `/api/job/${encodeURIComponent(currentJobId)}`
            );

        const payload =
            await response.json();

        if (!response.ok) {

            throw new Error(
                payload.error ||
                "Error consultando el trabajo."
            );
        }


        // ----------------------------------------------------
        // Processing
        // ----------------------------------------------------

        if (
            payload.status ===
            "processing"
        ) {

            statusText.textContent =
                "Transcribiendo...";

            /*
             * The import endpoint currently exposes the
             * completion state through /result/{job_id}.
             *
             * Until TranscriptionSuite exposes a numeric
             * percentage through this endpoint, use an
             * indeterminate-looking progression.
             */

            const current =
                parseFloat(
                    progressBar.style.width
                ) || 10;

            const next =
                Math.min(
                    current + 2,
                    90
                );

            setProgress(next);

            pollingTimer =
                setTimeout(
                    checkJob,
                    2000
                );

            return;
        }


        // ----------------------------------------------------
        // Failed
        // ----------------------------------------------------

        if (
            payload.status ===
            "failed"
        ) {

            let message =
                "La transcripción falló.";

            if (
                payload.result &&
                payload.result.error
            ) {

                message =
                    payload.result.error;
            }

            showError(message);

            resetButton();

            return;
        }


        // ----------------------------------------------------
        // Completed
        // ----------------------------------------------------

        if (
            payload.status ===
            "completed"
        ) {

            setProgress(100);

            statusText.textContent =
                "Transcripción completada.";

            transcriptionText.value =
                payload.text || "";

            currentSegments =
                payload.segments || [];

            show(resultSection);

            resetButton();

            return;
        }


        // ----------------------------------------------------
        // Unknown status
        // ----------------------------------------------------

        throw new Error(
            "Estado desconocido devuelto por el servidor."
        );

    }
    catch (error) {

        showError(
            error.message
        );

        resetButton();

    }
}


// ============================================================
// Export
// ============================================================

async function downloadResult(format) {

    const text =
        transcriptionText.value;

    if (!text) {

        showError(
            "No hay ninguna transcripción."
        );

        return;
    }

    try {

        const response =
            await fetch(
                "/api/export",
                {
                    method: "POST",
                    headers: {
                        "Content-Type":
                            "application/json"
                    },
                    body: JSON.stringify(
                        {
                            format: format,
                            text: text,
                            segments:
                                currentSegments,
                            filename:
                                currentFilename
                        }
                    )
                }
            );

        if (!response.ok) {

            const payload =
                await response.json()
                    .catch(
                        () => ({})
                    );

            throw new Error(
                payload.error ||
                "No se pudo generar el archivo."
            );
        }

        const blob =
            await response.blob();

        const url =
            window.URL.createObjectURL(
                blob
            );

        const link =
            document.createElement("a");

        link.href = url;

        link.download =
            `${currentFilename}.${format}`;

        document.body.appendChild(
            link
        );

        link.click();

        link.remove();

        window.URL.revokeObjectURL(
            url
        );

    }
    catch (error) {

        showError(
            error.message
        );

    }
}


// ============================================================
// Errors
// ============================================================

function showError(message) {

    errorText.textContent =
        message;

    show(errorSection);
}


// ============================================================
// Reset
// ============================================================

function resetButton() {

    startButton.disabled =
        false;
}


// ============================================================
// Initial health check
// ============================================================

async function checkHealth() {

    try {

        const response =
            await fetch(
                "/api/health"
            );

        const payload =
            await response.json();

        if (!payload.ok) {

            console.warn(
                "TranscriptionSuite no responde."
            );
        }

    }
    catch (error) {

        console.warn(
            "Health check failed:",
            error
        );

    }
}


checkHealth();
