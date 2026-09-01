"use strict";


// ============================================================
// State
// ============================================================

let currentJobId = null;
let currentFilename = "transcription";
let currentSegments = [];
let currentSpeakers = [];

let pollingTimer = null;


// ============================================================
// DOM
// ============================================================

const form =
    document.getElementById(
        "transcriptionForm"
    );

const fileInput =
    document.getElementById(
        "file"
    );

const fileInfo =
    document.getElementById(
        "fileInfo"
    );

const startButton =
    document.getElementById(
        "startButton"
    );

const language =
    document.getElementById(
        "language"
    );

const diarization =
    document.getElementById(
        "diarization"
    );

const expectedSpeakers =
    document.getElementById(
        "expectedSpeakers"
    );

const diarizationEngine =
    document.getElementById(
        "diarizationEngine"
    );

const parallelDiarization =
    document.getElementById(
        "parallelDiarization"
    );

const wordTimestamps =
    document.getElementById(
        "wordTimestamps"
    );

const progressSection =
    document.getElementById(
        "progressSection"
    );

const resultSection =
    document.getElementById(
        "resultSection"
    );

const errorSection =
    document.getElementById(
        "errorSection"
    );

const statusText =
    document.getElementById(
        "statusText"
    );

const progressBar =
    document.getElementById(
        "progressBar"
    );

const jobInfo =
    document.getElementById(
        "jobInfo"
    );

const transcriptionText =
    document.getElementById(
        "transcriptionText"
    );

const speakerInfo =
    document.getElementById(
        "speakerInfo"
    );

const segmentsContainer =
    document.getElementById(
        "segmentsContainer"
    );

const errorText =
    document.getElementById(
        "errorText"
    );


// ============================================================
// Utility
// ============================================================

function show(element) {

    if (element) {
        element.classList.remove(
            "hidden"
        );
    }
}


function hide(element) {

    if (element) {
        element.classList.add(
            "hidden"
        );
    }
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
                Math.pow(
                    1024,
                    index
                )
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

    if (progressBar) {

        progressBar.style.width =
            percent + "%";
    }
}


function escapeHtml(value) {

    const div =
        document.createElement(
            "div"
        );

    div.textContent =
        value == null
            ? ""
            : String(value);

    return div.innerHTML;
}


function formatTime(seconds) {

    let total =
        Number(seconds);

    if (
        !Number.isFinite(total)
        || total < 0
    ) {
        total = 0;
    }

    const hours =
        Math.floor(
            total / 3600
        );

    const minutes =
        Math.floor(
            (total % 3600) / 60
        );

    const secs =
        Math.floor(
            total % 60
        );

    const milliseconds =
        Math.floor(
            (total % 1) * 1000
        );

    return (
        String(hours).padStart(2, "0")
        + ":"
        + String(minutes).padStart(2, "0")
        + ":"
        + String(secs).padStart(2, "0")
        + "."
        + String(milliseconds).padStart(3, "0")
    );
}


// ============================================================
// Diarization controls
// ============================================================

function updateDiarizationControls() {

    const enabled =
        diarization &&
        diarization.checked;


    if (expectedSpeakers) {

        expectedSpeakers.disabled =
            !enabled;
    }


    if (diarizationEngine) {

        diarizationEngine.disabled =
            !enabled;
    }


    if (parallelDiarization) {

        parallelDiarization.disabled =
            !enabled;
    }
}


if (diarization) {

    diarization.addEventListener(
        "change",
        updateDiarizationControls
    );
}


updateDiarizationControls();


// ============================================================
// File selection
// ============================================================

if (fileInput) {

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
                `${file.name} — `
                + `${formatBytes(file.size)}`;
        }
    );
}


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


        currentSegments = [];
        currentSpeakers = [];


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


        // ----------------------------------------------------
        // Diarization
        // ----------------------------------------------------

        if (
            diarization &&
            diarization.checked
        ) {

            formData.append(
                "diarization",
                "true"
            );


            if (
                expectedSpeakers &&
                expectedSpeakers.value
            ) {

                formData.append(
                    "expected_speakers",
                    expectedSpeakers.value
                );
            }


            if (
                diarizationEngine &&
                diarizationEngine.value
            ) {

                formData.append(
                    "diarization_engine",
                    diarizationEngine.value
                );
            }


            if (
                parallelDiarization
                && parallelDiarization.value
            ) {

                formData.append(
                    "parallel_diarization",
                    parallelDiarization.value
                );
            }
        }


        // ----------------------------------------------------
        // Word timestamps
        // ----------------------------------------------------

        if (
            wordTimestamps &&
            wordTimestamps.checked
        ) {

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
                    payload.error
                    || payload.details
                    || "No se pudo iniciar la transcripción."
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
                payload.error
                || "Error consultando el trabajo."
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
                diarization &&
                diarization.checked
                    ? "Transcribiendo y detectando hablantes..."
                    : "Transcribiendo...";


            const current =
                parseFloat(
                    progressBar.style.width
                ) || 10;


            const next =
                Math.min(
                    current + 2,
                    90
                );


            setProgress(
                next
            );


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


            showError(
                message
            );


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

            setProgress(
                100
            );


            statusText.textContent =
                "Transcripción completada.";


            transcriptionText.value =
                payload.text || "";


            currentSegments =
                Array.isArray(
                    payload.segments
                )
                    ? payload.segments
                    : [];


            currentSpeakers =
                Array.isArray(
                    payload.speakers
                )
                    ? payload.speakers
                    : [];


            renderSpeakerInfo(
                payload
            );


            renderSegments(
                currentSegments
            );


            show(
                resultSection
            );


            resetButton();


            return;
        }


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
// Speaker information
// ============================================================

function renderSpeakerInfo(payload) {

    if (!speakerInfo) {
        return;
    }


    speakerInfo.innerHTML =
        "";


    const speakers =
        Array.isArray(
            payload.speakers
        )
            ? payload.speakers
            : [];


    const count =
        Number(
            payload.num_speakers || 0
        );


    if (
        speakers.length === 0
        && count === 0
    ) {

        speakerInfo.innerHTML =
            "<strong>Hablantes:</strong> "
            + "No se detectaron etiquetas de hablante.";

        return;
    }


    let html =
        "<strong>Hablantes detectados:</strong> "
        + escapeHtml(
            count || speakers.length
        );


    if (speakers.length > 0) {

        html +=
            '<div class="speaker-list">';


        for (
            const speaker
            of speakers
        ) {

            html +=
                '<span class="speaker-badge">'
                + escapeHtml(
                    speaker
                )
                + "</span>";
        }


        html +=
            "</div>";
    }


    speakerInfo.innerHTML =
        html;
}


// ============================================================
// Render diarized transcript
// ============================================================

function renderSegments(segments) {

    if (!segmentsContainer) {
        return;
    }


    segmentsContainer.innerHTML =
        "";


    if (
        !Array.isArray(segments)
        || segments.length === 0
    ) {

        return;
    }


    const hasSpeakers =
        segments.some(
            segment =>
                getSpeaker(
                    segment
                ) !== null
        );


    if (!hasSpeakers) {

        return;
    }


    for (
        const segment
        of segments
    ) {

        if (
            !segment
            || typeof segment !==
                "object"
        ) {

            continue;
        }


        const text =
            (
                segment.text
                || segment.transcript
                || ""
            ).trim();


        if (!text) {
            continue;
        }


        const speaker =
            getSpeaker(
                segment
            );


        const start =
            formatTime(
                segment.start
            );


        const end =
            formatTime(
                segment.end
            );


        const row =
            document.createElement(
                "div"
            );


        row.className =
            "transcript-segment";


        row.innerHTML =
            '<div class="segment-meta">'
            + `<span>${escapeHtml(start)}</span>`
            + " — "
            + `<span>${escapeHtml(end)}</span>`
            + "</div>"
            + (
                speaker
                    ? `<div class="segment-speaker">${escapeHtml(speaker)}</div>`
                    : ""
            )
            + `<div class="segment-text">${escapeHtml(text)}</div>`;


        segmentsContainer.appendChild(
            row
        );
    }
}


function getSpeaker(segment) {

    if (
        !segment
        || typeof segment !==
            "object"
    ) {

        return null;
    }


    const keys = [
        "speaker",
        "speaker_id",
        "speaker_label"
    ];


    for (
        const key
        of keys
    ) {

        if (
            typeof segment[key]
            === "string"
            &&
            segment[key].trim()
        ) {

            return segment[key].trim();
        }
    }


    return null;
}


// ============================================================
// Export
// ============================================================

async function downloadResult(
    format
) {

    const text =
        transcriptionText.value;


    if (
        !text
        && currentSegments.length === 0
    ) {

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

                    body:
                        JSON.stringify(
                            {
                                format:
                                    format,

                                text:
                                    text,

                                segments:
                                    currentSegments,

                                filename:
                                    currentFilename,

                                include_speaker:
                                    true
                            }
                        )
                }
            );


        if (!response.ok) {

            const payload =
                await response
                    .json()
                    .catch(
                        () => ({})
                    );


            throw new Error(
                payload.error
                || "No se pudo generar el archivo."
            );
        }


        const blob =
            await response.blob();


        const url =
            window.URL.createObjectURL(
                blob
            );


        const link =
            document.createElement(
                "a"
            );


        link.href =
            url;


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

    if (errorText) {

        errorText.textContent =
            message;
    }


    show(
        errorSection
    );
}


// ============================================================
// Reset
// ============================================================

function resetButton() {

    if (startButton) {

        startButton.disabled =
            false;
    }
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
                "TranscriptionSuite no responde.",
                payload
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
