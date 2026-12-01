# VidPlag: Research and Technical Project Handoff

**Document purpose:** Give a new collaborator enough technical and research context to understand VidPlag, reproduce its current workflow, and develop a defensible research paper.

**Project status:** Working prototype; research evaluation is still required.

**Prepared:** 1 December 2026

> **Academic integrity and interpretation.** This document describes the code currently present in VidPlag and its configured connection to ImagePlag. It does not claim that the system is accurate, novel compared with all prior work, or validated on a benchmark. The local mock analyzer is not an AI detector. Any paper must report measured experiments, verified citations, dataset licenses, and limitations; do not present example output as experimental evidence.

> **Current project status (1 December 2026):** Sections 1–18 describe the original standalone VidPlag prototype. The active combined image/video/audio app now runs from `ImagePlag/`; see Section 23 and `ImagePlag/README.md`. The original `vidplag/` source is retained. Paper Checker remains a separate app, linked from the combined frontend but not connected to its detection pipeline.

> **Companion project:** Paper Checker is documented in Sections 19–22 as a separate paper-integrity screening prototype. Its UI is linked from the combined media app at `http://localhost:5173`.

## 1. Executive summary

VidPlag is a lightweight video-screening application implemented with FastAPI. It accepts a video, checks its file extension, size, and duration, extracts a small number of representative frames using OpenCV, sends those frames to an image-analysis service, aggregates the frame labels using majority voting, and stores the video metadata and result in SQLite.

VidPlag is designed as a video layer beside ImagePlag rather than as a second implementation of ImagePlag's image models. When configured, VidPlag posts each extracted frame to ImagePlag's Python endpoint, `POST /analyze`. ImagePlag returns an `ai_detection` object; VidPlag maps its `artificial` and `human` labels into `AI-generated` and `Real`. If the service URL is empty, VidPlag uses a simple local mock to keep the application runnable.

The central research question is whether a small, explainable frame-sampling and voting pipeline can provide a useful video-level screening signal while reducing the computation required to analyze every frame. This question requires evaluation against labeled videos and suitable baselines. The current repository does not include that evaluation.

## 2. Problem, motivation, and scope

### 2.1 Problem

Video is a sequence of images. A video-level AI-authenticity decision can potentially be approximated by analyzing selected frames, but this creates a sampling problem: the system must choose representative frames and combine their predictions. Sparse sampling can miss brief manipulated segments; dense sampling increases computation and processing time.

### 2.2 Motivation

ImagePlag already exposes an image-analysis API. Reusing that service gives VidPlag a practical route to video analysis without embedding another image model stack in the video application. A modular boundary also lets the image analyzer be replaced by configuration rather than by a rewrite of the video routes.

### 2.3 Current scope

VidPlag currently:

- Accepts video extensions `.mp4`, `.mov`, `.avi`, `.mkv`, and `.webm`.
- Rejects files larger than 200 MB.
- Rejects videos longer than 300 seconds.
- Extracts up to ten frames, with sampling windows based on video duration.
- Classifies each extracted frame through ImagePlag or the local mock.
- Aggregates labels and confidence values.
- Stores video metadata and final results in SQLite.
- Serves a static browser client from the FastAPI application.

VidPlag does not currently analyze audio, run a temporal video neural network, inspect every video frame, search the internet, authenticate users, or use a background job queue.

## 3. System architecture

```text
Browser: VidPlag HTML client
       │ multipart upload / JSON requests
       ▼
VidPlag FastAPI :8001
       ├── video routes
       ├── OpenCV frame extraction
       ├── frame analysis + majority voting
       ├── SQLite metadata/results
       └── image-analysis wrapper
              ├── configured: HTTPX → ImagePlag FastAPI :8000/analyze
              │                       └── AI-image ensemble
              └── unconfigured: local Pillow-based mock
```

### 3.1 Responsibilities by layer

| Layer | Main responsibility | Main files |
|---|---|---|
| Browser | Upload a video, call APIs, show results | `client/index.html` |
| API/application | HTTP routing, validation, orchestration, static serving | `server/main.py`, `server/routes/` |
| Video services | Duration reading and frame extraction | `services/frame_extraction.py` |
| Analysis services | Image-service adapter, frame analysis, aggregation | `services/image_analysis.py`, `services/video_processing.py` |
| Persistence | SQLite schemas and queries | `database.py` |
| Configuration | Limits, paths, integration URL | `server/config.py`, `.env` |

### 3.2 ImagePlag integration and model location

VidPlag does not load Hugging Face or PyTorch models itself. In the connected configuration, it calls ImagePlag's Python service at:

```text
http://localhost:8000/analyze
```

ImagePlag runs its own image-analysis stack, including its AI-image classifier ensemble. VidPlag consumes the nested `ai_detection.label` and `ai_detection.confidence` fields. ImagePlag's pHash and CLIP embedding are primarily used by ImagePlag for image similarity; VidPlag's current video vote is based on the AI-detection label and confidence.

The VidPlag environment variable is `IMAGE_SERVICE_URL`. Empty means mock mode; a URL means remote-service mode. The local `.env` is machine-specific and must not be shared if it contains private values.

## 4. End-to-end workflow

### Step 1: User submits a video

The browser selects a file and places it in a `FormData` object under the field `file`. It sends a multipart request to `POST /api/video/upload`.

### Step 2: API validates and saves the file

`server/routes/video.py` checks that the filename exists, validates the extension, generates a UUID, and saves the upload to `uploads/videos/`. It then checks the saved file size against 200 MB.

### Step 3: OpenCV reads duration

`services/frame_extraction.py` opens the video with `cv2.VideoCapture`, reads frame count and frames per second, and calculates:

```text
duration_seconds = frame_count / frames_per_second
```

If OpenCV cannot open the video or cannot read usable duration metadata, the upload is rejected. Duration greater than 300 seconds is rejected. The metadata is inserted into SQLite, and the API returns the `video_id`.

### Step 4: Client requests processing

The browser posts to `POST /api/video/{video_id}/process`. The route looks up the video metadata and calls the frame extraction service.

### Step 5: OpenCV extracts representative frames

The extraction service divides the video into windows and saves JPEG frames to `uploads/frames/{video_id}/`. Each extracted frame has an index, interval, timestamp, and local path.

### Step 6: Every frame passes through the image wrapper

`services/video_processing.py` calls `analyze_image()` from `services/image_analysis.py` for each frame.

- If `IMAGE_SERVICE_URL` is configured, HTTPX posts the frame as multipart form data. The adapter parses ImagePlag's response and maps labels.
- If the URL is empty, Pillow opens the frame and the built-in mock returns a deterministic heuristic label.

### Step 7: Results are aggregated

The processing service counts each label. The label with the highest count wins. If labels tie on count, the tied label with the largest sum of confidence values wins. The final confidence is the average confidence among frames with the winning label.

### Step 8: Result is persisted and returned

The route writes the frame results, counts, majority label, decision text, and confidence to SQLite; marks the video `processed`; and returns a JSON result to the client.

## 5. Frame-sampling method as implemented

The settings specify a 300-second maximum, a 30-second frame window, and a target of ten frames.

The implementation calculates the target number of frames as:

```text
min(10, max(1, ceil(duration_seconds / 30)))
```

For videos shorter than 300 seconds, it divides the full duration evenly by the calculated number of frames. For a video of exactly 300 seconds, it uses ten 30-second windows. In the first window, it requests a frame at its start. For later windows, it randomly selects a timestamp between the window start and just before its end. If reading the selected frame fails, it retries at the window start. Frames that still cannot be read are skipped; if none can be extracted, processing fails.

Examples:

| Approximate duration | Target frame count | Window behavior |
|---:|---:|---|
| 20 seconds | 1 | One window covering the video |
| 60 seconds | 2 | Two evenly sized windows |
| 120 seconds | 4 | Four evenly sized windows |
| 300 seconds | 10 | Ten 30-second windows |

**Research precision note:** the five-minute case has the specified `0–30`, `30–60`, …, `270–300` intervals. Other durations use the code's calculated number of equal windows. Any paper should describe this implementation rather than imply that all videos are always divided into fixed 30-second intervals.

The later-window timestamp selection uses Python's unseeded `random.uniform`. Consequently, repeated analyses of the same video can choose different frames. Reproducible experiments should record selected timestamps and either control the random seed or make the sampling policy deterministic.

## 6. Classification and decision logic

### 6.1 Output labels

VidPlag standardizes image-service labels into:

- `AI-generated`
- `Real`
- `Unknown`

ImagePlag's `artificial` is mapped to `AI-generated`; `human` is mapped to `Real`. Unrecognized labels become `Unknown`. Confidence is converted to a number and clamped to the interval `[0, 1]`.

### 6.2 Majority voting

For the set of extracted frame results \(F\), let \(n_l\) be the number of frames with label \(l\), and let \(c_i\) be the confidence of frame \(i\). VidPlag selects the label with the largest count:

```text
majority_label = argmax_l n_l
```

If several labels share the largest count, the implementation selects the tied label with the largest confidence sum:

```text
tie_break_label = argmax_l Σ confidence_i, for frames i labeled l
```

The reported confidence score is:

```text
confidence_score =
  average confidence of frames whose label is the winning label
```

This is a simple aggregation rule, not a calibrated probability that the complete video is AI-generated. That distinction should be stated in academic writing.

### 6.3 Failure handling

When a remote image-service request fails, the adapter returns `Unknown`, confidence `0.0`, and an error string. Processing can continue with other frames. This preserves a result but can make a service outage look like an inconclusive video; a production system should clearly surface the number of failed frame analyses.

## 7. Data model and storage

VidPlag uses local SQLite (`vidplag.db`) and local disk storage.

### `videos` table

Stores:

- `video_id`: UUID key.
- `file_name`: original name.
- `file_path`: local saved path.
- `duration_seconds`: measured duration.
- `size_bytes`: uploaded size.
- `status`: initially `uploaded`, then `processed`.
- `created_at`: insertion timestamp.

### `results` table

Stores:

- `video_id`: associated video.
- `frames_analyzed`: number of usable analyzed frames.
- `frame_results`: JSON text containing frame labels and confidences.
- `label_counts`: JSON text containing label totals.
- `majority_label`: selected label.
- `final_decision`: human-readable decision.
- `confidence_score`: average confidence of winning-label frames.
- `created_at`: result timestamp.

Video files are saved in `uploads/videos/`; extracted frames are saved in `uploads/frames/{video_id}/`. SQLite is appropriate for a local prototype but does not provide multi-host storage, automatic file cleanup, or a production job queue.

## 8. API reference

| Method and path | Purpose |
|---|---|
| `POST /api/video/upload` | Validate, save, and register a video; returns its ID and metadata. |
| `GET /api/video/{video_id}` | Retrieve video metadata and status. |
| `POST /api/video/{video_id}/process` | Extract frames, analyze them, vote, save, and return a result. |
| `GET /api/video/{video_id}/result` | Retrieve the saved final result. |
| `GET /api/video/{video_id}/frames` | Retrieve frame labels and confidence values. |
| `POST /api/image/analyze` | Analyze one uploaded image through the configured wrapper. |
| `POST /api/image/bulk-analyze` | Analyze multiple image files through the wrapper. |
| `GET /docs` | Interactive FastAPI Swagger documentation. |

Example result:

```json
{
  "video_id": "abc123",
  "file_name": "sample.mp4",
  "duration_seconds": 300,
  "frames_analyzed": 10,
  "frame_results": [
    {
      "frame_index": 1,
      "time_range": "0-30s",
      "label": "AI-generated",
      "confidence": 0.91
    }
  ],
  "label_counts": {
    "AI-generated": 6,
    "Real": 4
  },
  "majority_label": "AI-generated",
  "final_decision": "AI-generated video detected",
  "confidence_score": 0.87
}
```

## 9. File-by-file guide

| File or directory | Role |
|---|---|
| `.env` | Local active settings, including the ImagePlag URL; private/local configuration, not for sharing. |
| `.env.example` | Safe template for environment settings. |
| `.gitignore` | Excludes virtual environments, database, uploads, environment file, and Python caches from Git. |
| `README.md` | User-facing setup, integration, endpoint, sampling, and storage instructions. |
| `requirements.txt` | Pinned Python runtime dependencies. |
| `start.sh` | Bash helper to prepare dependencies/config and launch Uvicorn on port 8001. |
| `database.py` | SQLite connection, schema initialization, and CRUD/upsert helpers. |
| `vidplag.db` | Runtime database containing local video/result records; not source code. |
| `server/__init__.py` | Marks `server` as a Python package. |
| `server/config.py` | Loads `.env`; defines duration, size, extensions, paths, sampling, and service settings. |
| `server/main.py` | Creates FastAPI app, enables CORS, adds HTML no-cache middleware, initializes storage, registers routes, and mounts the frontend. |
| `server/routes/__init__.py` | Marks the routes directory as a Python package. |
| `server/routes/video.py` | Video upload, metadata, processing, result, and frame HTTP endpoints. |
| `server/routes/image.py` | Single/bulk image API endpoints and temporary-upload cleanup. |
| `services/__init__.py` | Marks the services directory as a Python package. |
| `services/frame_extraction.py` | OpenCV duration reading, timestamp selection, frame extraction, and frame metadata. |
| `services/image_analysis.py` | Single integration boundary; calls ImagePlag or the local mock and normalizes results. |
| `services/video_processing.py` | Analyzes extracted frames and computes label counts, tie-breaks, decision text, and confidence. |
| `client/index.html` | Active static web interface: upload, API calls, progress, results, table, and 3D presentation. |
| `client/indexo.html` | Alternate/older HTML page; FastAPI mounts `index.html`, not this file. |
| `client/package-lock.json` | npm lockfile from frontend work; not needed by the current static HTML serving path. |
| `uploads/videos/` | Runtime directory for uploaded source videos. |
| `uploads/videos/.gitkeep` | Placeholder so Git retains the empty directory. |
| `uploads/frames/` | Runtime directory for extracted frames and temporary image uploads. |
| `uploads/frames/.gitkeep` | Placeholder so Git retains the empty directory. |
| `venv/` if present | Local Python virtual environment; generated, not application source. In this setup the intended shared environment is ImagePlag's `python-service/venv`. |
| `__pycache__/` if present | Generated Python bytecode cache; not source code. |

The actual `.env`, SQLite database, uploaded videos, extracted frames, virtual environment, and cache files are machine/runtime state. A research handoff should share the source and a sanitized configuration example, not personal data or private configuration.

## 10. Run and reproduce locally

The recommended demo is the combined ImagePlag project. Its complete
copy-paste Windows PowerShell commands, including optional Paper Checker
services, are in [`ImagePlag/RUN_COMBINED.txt`](../ImagePlag/RUN_COMBINED.txt).
That file is the canonical run guide; it includes first-time dependency
installation, startup ports, quick checks, and shutdown instructions.

### Combined app service layout

| Service | Port | Required for |
| --- | ---: | --- |
| ImagePlag FastAPI | 8000 | Image, video, and audio analysis |
| ImagePlag Express/MongoDB API | 5000 | Upload routing, image/audio registry, and persistence |
| Combined React/Vite frontend | 3000 | Image/video/audio interface |
| Paper Checker FastAPI | 8100 | Optional paper analysis |
| Paper Checker Express API | 5100 | Optional report persistence |
| Paper Checker React/Vite frontend | 5173 | Optional Paper Checker UI and main-page link |

MongoDB must be running, FFmpeg must be available on `PATH`, and the local
`.env` files must have valid connection settings. Both applications share
`ImagePlag/python-service/venv`; do not create another virtual environment.
Start only the first three services for media checks. Start the last three as
well when using Paper Checker.

### Legacy standalone VidPlag prototype

The old `vidplag/` service is retained for comparison and is not part of the
combined app. Do not start it for the college demo. If you specifically need
to reproduce that older prototype, its FastAPI app can be started from
`vidplag/` on port 8001 using the shared Python executable. Its mock/optional
ImagePlag analyzer configuration does not provide the combined audio
functionality.

## 11. Research framing

### 11.1 Candidate title

**VidPlag: A Modular Frame-Sampling Pipeline for Video AI-Generation Screening Using an Image-Analysis Service**

This title describes the system without claiming state-of-the-art accuracy.

### 11.2 Draft abstract

> This work presents VidPlag, a lightweight prototype for video-level AI-generation screening that reuses an image-analysis service. The system validates uploaded videos, extracts a bounded set of representative frames using OpenCV, obtains a label and confidence for each frame through a configurable image-analysis interface, and aggregates the frame results using majority voting with a confidence-based tie-break. Video metadata and results are stored in SQLite, and the service exposes a FastAPI interface and browser client. The design supports standalone execution through a mock analyzer and integration with an external image detector through configuration. The prototype is intended to study the trade-off between sparse temporal sampling, inference cost, and video-level classification quality. Its effectiveness is not established by implementation alone; evaluation on a documented, source-separated dataset and comparison with appropriate baselines are required. The mock analyzer is excluded from any model-performance claims.

### 11.3 Research questions to investigate

1. How does the number and placement of sampled frames affect video-level precision, recall, F1, and processing time?
2. How well does majority voting perform compared with max-risk voting, confidence-weighted voting, or a temporal model?
3. How often does sparse sampling miss short manipulated segments?
4. How do frame-analysis failures and `Unknown` predictions affect final coverage and accuracy?
5. Does reusing an image detector offer a practical latency/cost benefit, and what accuracy trade-off does it introduce?

### 11.4 Objectives

- Implement a modular video upload and analysis workflow.
- Enforce a five-minute duration ceiling and a bounded frame budget.
- Connect video frame processing to an image service through a stable interface.
- Provide interpretable frame-level outputs and a deterministic aggregation definition (sampling itself is currently random for later windows).
- Measure quality, runtime, and failure behavior against a documented test set.

### 11.5 Potential contribution and novelty

The individual components—OpenCV frame extraction, image classification, and majority voting—are established techniques. The defensible contribution is therefore likely an applied system/integration study: a configurable video-screening pipeline that delegates image inference to an existing service and exposes frame-level evidence while exploring sampling-budget trade-offs.

Do not claim that the architecture or voting method is scientifically novel without a literature review. A stronger research contribution could be produced by systematically comparing sampling strategies, vote rules, and runtime/accuracy trade-offs on a carefully designed dataset.

## 12. Evaluation plan for a research paper

The repository does not currently contain a benchmark dataset, labeled test protocol, statistical analysis, or validated performance results. These must be created before writing results.

### 12.1 Dataset design

Use legally obtained videos with documented provenance and licenses. Include real videos and AI-generated or manipulated videos. Record:

- Source and license
- Real/generated/manipulated label
- Generator or manipulation method, when known
- Video duration, resolution, codec, and frame rate
- Whether transformations such as compression or resizing were applied

Split by source video, creator, or generator—not by extracted frames—to avoid leakage between train/test-like partitions. If using a pretrained detector without fine-tuning, still keep evaluation videos independent of any calibration/tuning set.

### 12.2 Baselines and ablations

Compare at least:

- Current sampling and majority voting
- Different frame budgets (for example 1, 3, 5, and 10 frames)
- Deterministic uniform sampling versus current randomized sampling
- Majority vote versus confidence-weighted vote and max-risk vote
- Image-service-only per-frame score aggregation
- Full-frame or denser sampling on a manageable subset, as a reference baseline
- Mock analyzer only as a pipeline demonstration—not as a detection baseline

### 12.3 Metrics

Report video-level:

- Accuracy
- Precision
- Recall
- F1 score
- Confusion matrix
- ROC-AUC where meaningful confidence scores are available

Also report:

- Per-class results
- Results by generator/source
- Results by duration and compression level
- Number of videos with no usable frames
- Image-service failure rate
- Mean/median processing latency
- Frames analyzed per video
- Resource use, if measured

Provide confidence intervals or repeated-run variation where feasible. Because later frame selection is random, repeat runs or make the sampler deterministic before comparing results.

### 12.4 Experimental reproducibility

Record:

- Git commit or code version
- Python and dependency versions
- ImagePlag service version
- Model identifiers and model revisions
- Hardware and operating system
- Dataset manifest and split method
- Sampling timestamps
- Random seed or deterministic sampling policy
- API timeout and error handling

Do not report the example values in the README as measured results; they illustrate the response format only.

## 13. Limitations and threats to validity

### Sampling limitations

Only a few frames are analyzed. Short deepfake segments can occur between sampled timestamps and be missed. Sampling can also overrepresent static scenes or fail to capture temporal artifacts.

### Aggregation limitations

Majority voting treats frames as independent and equally important. A short but important manipulated segment may lose to many normal frames. The mean winning-label confidence is not a calibrated video probability.

### Model limitations

VidPlag inherits the strengths and weaknesses of its image analyzer. Image detectors can fail on unseen generators, compression, post-processing, or distribution shifts. The project does not independently validate the ImagePlag ensemble.

### Mock limitation

The mock uses image brightness and a path-derived hash. Its labels are not evidence of AI generation and must never be used in research performance claims.

### Operational limitations

Processing is synchronous; there is no queue, authentication, rate limiting, cloud object store, or automatic retention policy. Local disk and SQLite limit deployment scalability. OpenCV codec support varies by environment.

### Evaluation limitations

Without a source-separated benchmark and documented protocol, accuracy and generalization cannot be inferred. Dataset bias and overlap with pretrained model data are potential threats that should be discussed.

## 14. Security and privacy considerations

- Uploaded videos and extracted frames are stored on local disk.
- No authentication or per-user authorization is currently implemented.
- File-extension validation is not a complete content-security check.
- A production deployment should limit upload size at the web server and API layers, isolate processing, scan uploads, rate-limit requests, and define retention/deletion policies.
- The remote image service receives every extracted frame. Confirm permission, data handling, and privacy policy before using sensitive videos.
- Avoid sharing `.env`, real user uploads, database files, or model credentials with collaborators unless necessary and authorized.

## 15. File-by-file technical reference

### Root

- `README.md`: installation, run instructions, integration, API list, sampling and voting description.
- `requirements.txt`: pinned Python dependencies for FastAPI, OpenCV, Pillow, HTTPX, and dotenv.
- `.env.example`: safe template for `IMAGE_SERVICE_URL` and timeout.
- `.env`: active local service configuration; do not distribute unredacted.
- `.gitignore`: excludes local environment, database, uploads, and caches.
- `start.sh`: Bash-based dependency/environment setup and server launch helper.
- `database.py`: SQLite schema and persistence functions.
- `vidplag.db`: generated runtime database, not source.

### `server/`

- `server/__init__.py`: Python package marker.
- `server/config.py`: settings, environment loading, project-relative paths, file/duration/frame limits, service URL.
- `server/main.py`: FastAPI application, CORS, no-cache response middleware, startup initialization, router and static-client registration.
- `server/routes/__init__.py`: routes package marker.
- `server/routes/video.py`: video upload and video metadata/process/result/frame endpoints.
- `server/routes/image.py`: temporary image handling and single/bulk image-analysis endpoints.

### `services/`

- `services/__init__.py`: services package marker.
- `services/frame_extraction.py`: OpenCV duration reading and timestamp-based frame extraction.
- `services/image_analysis.py`: HTTPX client to ImagePlag, label/confidence normalization, error-to-Unknown behavior, local mock fallback.
- `services/video_processing.py`: per-frame analyzer calls, label counting, tie-breaking, decision text, and aggregate confidence.

### `client/`

- `client/index.html`: active single-page UI, upload/process calls, result rendering, and Three.js decorative background.
- `client/indexo.html`: older/alternate page; the FastAPI app mounts `index.html`.
- `client/package-lock.json`: npm dependency lockfile from frontend experimentation; not required by the current static page serving path.

### Runtime directories

- `uploads/videos/`: saved source videos; `.gitkeep` preserves the empty directory.
- `uploads/frames/`: extracted frames and temporary image uploads; `.gitkeep` preserves the empty directory.
- `venv/`: generated Python environment if present. In the current setup, VidPlag uses the shared `ImagePlag/python-service/venv` instead.
- `__pycache__/`: generated Python bytecode, not source.

## 16. Paper outline suggested for the collaborator

1. **Introduction:** deepfake video screening problem, motivation, scope, contributions.
2. **Related work:** image AI detection, deepfake video detection, temporal sampling, ensemble/voting, service-oriented media analysis.
3. **System design:** architecture and responsibility split between VidPlag and ImagePlag.
4. **Method:** upload checks, frame sampling, image service, label mapping, voting and confidence calculation.
5. **Implementation:** technologies, API, persistence, runtime and deployment configuration.
6. **Experimental methodology:** dataset, splits, baselines, metrics, hardware, model versions and reproducibility.
7. **Results:** measured metrics, uncertainty, latency, ablations and failure cases.
8. **Discussion:** what sparse sampling captures or misses, service reuse trade-offs, generalization.
9. **Limitations and ethics:** detector uncertainty, dataset bias, privacy, misuse and false accusations.
10. **Conclusion and future work:** findings supported by results and justified next steps.

## 17. Literature and citation guidance

Start with primary sources and verify bibliographic details, versions, and relevance before citing. Useful topics include:

- CLIP: Radford et al., “Learning Transferable Visual Models From Natural Language Supervision,” ICML 2021.
- FaceForensics++: Rössler et al., “FaceForensics++: Learning to Detect Manipulated Facial Images,” ICCV 2019.
- Perceptual hashing: cite the specific algorithm and library documentation or primary method used; distinguish pHash from cryptographic hashes.
- OpenCLIP: cite the model implementation and the pretrained checkpoint actually used by ImagePlag.
- Each AI detector: cite its model card, paper, dataset, and license; verify that the exact named model/version is what the running ImagePlag environment loads.
- Video deepfake detection and temporal sampling: search recent peer-reviewed work and compare the paper’s task, datasets, split protocol, and metrics.

Do not cite this handoff as scientific evidence. Treat it as a description of a software prototype. Verify all external references independently and follow the institution's required citation style.

## 18. Questions the collaborator should answer before drafting

1. Is the paper about VidPlag alone, or the combined ImagePlag–VidPlag system?
2. Which real, licensed dataset can be used, and how will leakage be prevented?
3. Is the research goal engineering integration, accuracy, efficiency, or explainability?
4. What baseline methods and frame budgets will be compared?
5. Will the sampler be made deterministic for reproducible experiments?
6. Can ImagePlag's actual model versions and inference environment be recorded?
7. What ethical review, consent, privacy, and data-retention requirements apply?
8. Which results are measured, and which are only illustrative examples?

**Bottom line:** VidPlag is the original integration prototype for sparse-frame video screening. The implementation establishes a runnable pipeline; a research paper still needs a verified literature review, a defensible dataset and experimental protocol, measured results, and cautious claims.

## 19. Separate companion project: Paper Checker

Paper Checker is a separate document-screening application located at `paper-checker/paper-checker/`. It accepts a PDF, DOCX, or TXT paper and produces a report containing reference checks, citation consistency checks, author/ORCID checks, and several text/statistics warnings. It does not analyze videos or images and does not share analysis APIs or data with the media detectors. The ImagePlag frontend provides a link to the Paper Checker UI.

Treat its output as a set of leads for a human reviewer, not a plagiarism verdict, proof of fabrication, proof that text was AI-written, or an academic misconduct finding. A failed online lookup may mean the source is unavailable or formatted unusually; a match is not proof that the cited work supports a claim.

### 19.1 Architecture and processing flow

1. The React/Vite browser client submits one file to the Express API at `POST /api/analyze`.
2. Express/Multer holds the upload in memory (the configured upload limit is 20 MB) and forwards it to the FastAPI service at `POST /analyze`.
3. FastAPI extracts text from PDF, DOCX, or TXT, separates the paper body and references, infers citation style, and matches citations to the reference list.
4. Up to five reference lookups run concurrently. Checks use external bibliographic resources including Crossref, OpenAlex, Semantic Scholar, DOI/URL lookups, and arXiv where applicable. OpenAlex data is also used for retraction checks.
5. Additional local and/or network-backed checks look for citation-pattern anomalies, ORCID/name issues, tortured phrases, similar passages, statistical inconsistencies, and percentage arithmetic issues. Numbered citations can be sent for optional claim-support checking when Groq is configured.
6. FastAPI returns structured JSON. Express saves the filename and report object in MongoDB, and the client renders the report and report history.

The optional AI-text check is disabled unless `ENABLE_AI_TEXT_CHECK=true` is set in `python-service/.env`. If enabled, paper body text is sent to the configured Groq model. Claim-support checking also uses Groq when a key is available and the paper has numbered references. Do not upload confidential, unpublished, personal, or otherwise sensitive manuscripts without authorization and a review of the external services' terms and data handling.

### 19.2 Technology

- **Python 3 / FastAPI / Uvicorn:** document analysis HTTP service.
- **PyMuPDF:** PDF text extraction; `python-docx` handles DOCX; TXT is decoded as text.
- **Requests:** external metadata and web lookups.
- **Groq SDK:** optional AI-text and citation-claim checks; requires a user-provided API key.
- **Node.js / Express:** upload API, forwarding, and report endpoints.
- **Multer:** in-memory upload handling, with a 20 MB file-size limit.
- **MongoDB / Mongoose:** report persistence and history.
- **React / React Router / Vite:** upload, report, and history browser interface.

### 19.3 Running Paper Checker locally

MongoDB must be running. Use three terminals for the application services. In this workspace, the existing ImagePlag Python environment is shared; the obsolete copied Paper Checker virtual environment was removed. The shared environment is not a new Paper Checker environment.

**Terminal 1 — FastAPI (port 8100):**

```powershell
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\python-service
C:\Users\HP\Downloads\DeepFake\DeepFake\ImagePlag\python-service\venv\Scripts\python.exe -m uvicorn main:app --reload --port 8100
```

**Terminal 2 — Express (port 5100):**

```powershell
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\server
npm start
```

**Terminal 3 — React/Vite (port 5173):**

```powershell
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\client
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://localhost:5173`. The server's `.env` uses MongoDB at `mongodb://127.0.0.1:27017/paperchecker`, Python at `http://127.0.0.1:8100`, and Express port 5100. The Python `.env.example` contains a placeholder Groq key; add a real key only to the local ignored `.env` if needed. Never put keys in shared documentation.

Paper Checker uses ports 8100/5100/5173, so it can run alongside the combined media app on 8000/5000/3000. Paper Checker's browser client API URL is set in `client/src/config.js`; changing the Express port requires updating it and the server `.env`. Paper Checker uses the shared ImagePlag Python environment; the invalid copied Paper Checker venv was removed.

**Smoke test performed:** the frontend production build passed. An authorized paper upload exercised the analysis and MongoDB persistence route; this single run is not an accuracy benchmark and its results must not be presented as scientific validation.

## 20. Paper Checker file-by-file guide

### Project root

- `README.md`: setup requirements and the three service start commands.
- `python-service/requirements.txt`: Python runtime dependencies.
- `python-service/.env.example`: placeholder `GROQ_API_KEY`; keep the real key in an unshared local `.env`.
- `server/.env.example`: Express port, MongoDB URL, and FastAPI base URL.
- `server/package.json`: Node dependencies and `npm start` script.
- `client/package.json`: React/Vite dependencies and development/build scripts.
- `client/package-lock.json` and `server/package-lock.json` (if present): reproducible npm dependency lockfiles; keep these, unlike generated `node_modules`.

### `python-service/`

- `main.py`: FastAPI `/analyze` endpoint; orchestrates text extraction, reference/citation checks, author checks, and text/statistics checks into the report JSON.
- `document_reader.py`: dispatches document text extraction based on filename extension.
- `pdf_reader.py`: PDF extraction and helpers to split the paper, parse reference sections, identify citations, and match citations against references.
- `reference_checker.py`: reference type/title parsing and bibliographic/DOI/URL/arXiv lookups, candidate matching, and retraction checking.
- `citation_patterns.py`: evaluates patterns in citations and references.
- `author_checker.py`: finds ORCID identifiers, validates their checksum, and checks author-name information where supported.
- `claim_checker.py`: prepares cited claim text and asks the configured language model to assess support from matched references.
- `groq_helper.py`: common Groq client/model selection and JSON-response helper.
- `text_checker.py`: searches a bundled phrase list and provides an optional AI-text likelihood check.
- `tortured_phrases.json`: phrase data used by the text checker; it is application data, not disposable build output.
- `similarity_checker.py`: looks for externally searchable similar passages/snippets; treat results as leads, not proof.
- `stats_checker.py`: checks reported statistical expressions for apparent inconsistencies.
- `percent_checker.py`: checks whether reported percentages agree with counts/totals when these are present.
- `__pycache__/` and `venv/` when present: generated runtime files, not project source. The copied Paper Checker venv in this workspace was stale and removed; use the shared ImagePlag environment shown above.

### `server/`

- `index.js`: Express API, CORS, 20 MB in-memory upload, forwarding to FastAPI, MongoDB report persistence, report listing/retrieval/deletion, and listener startup after MongoDB connects.
- `.env.example`: safe template for `PORT`, `MONGO_URL`, and `PYTHON_URL`.
- `package.json` / `package-lock.json`: server scripts and dependency manifest/lock.
- `node_modules/` when present: generated installed dependencies; not source to include in a research handoff.

### `client/`

- `index.html`: Vite HTML entry point.
- `src/main.jsx`: React bootstrap and router mounting.
- `src/App.jsx`: application routes and shared header.
- `src/config.js`: API base URL (`http://localhost:5100/api`).
- `src/components/Header.jsx`: shared navigation.
- `src/components/ReportView.jsx`: renders report sections and findings.
- `src/pages/UploadPage.jsx`: file selection, optional pasted-text UI, upload request, progress/error state, and navigation to a report.
- `src/pages/ReportPage.jsx`: fetches and displays one saved report.
- `src/pages/HistoryPage.jsx`: fetches prior reports, links to them, and supports deletion.
- `src/`: remaining CSS/assets support the layout and presentation.
- `dist/` when present: generated Vite production build output; can be recreated with `npm run build`.

## 21. Paper Checker limitations and research cautions

- **Not a plagiarism detector or adjudicator:** finding similar snippets or suspicious phrases does not establish copying, intent, or misconduct.
- **Reference lookup coverage:** external indexes are incomplete, change over time, and can rate-limit or fail. Books, reports, preprints, regional publications, and older works may not be indexed.
- **Parsing errors:** PDF/DOCX extraction and reference-section detection can mishandle columns, scans, unusual layouts, footnotes, tables, or inconsistent citation styles. OCR is not established by this implementation.
- **Heuristic checks:** citation-pattern, statistical, percentage, ORCID, phrase, and AI-text checks can yield false positives and false negatives. The AI-text estimate is especially unreliable and should not be used as evidence.
- **Claim support:** a model's assessment is not a scholarly verification; cited sources and claims need human reading.
- **Privacy and external processing:** bibliographic queries, similarity searches, and optional Groq features may send reference details or manuscript text to external providers. Review provider policies and institutional rules before use.
- **Operational limits:** Express accepts uploads up to 20 MB in memory; report persistence depends on MongoDB; external services and API keys affect which checks run.
- **Research readiness:** no dataset-based accuracy, fairness, calibration, privacy, or latency evaluation is included. Report component behavior and measured results separately; do not describe the prototype as validated.

## 22. Paper Checker research framing

Possible research questions include whether automated bibliographic metadata matching reduces manual reference-checking time, how often extracted citations are matched correctly across document styles, and how useful warning categories are to trained human reviewers. A defensible study would need consented/licensed documents, a manually verified ground-truth set, defined error categories, reviewer agreement, false-positive analysis, and careful handling of manuscript text. Evaluate each detector separately; do not treat the combined report as a single accuracy score without a defined target label.

Paper Checker and VidPlag can be described in the same handoff as separate student prototypes, but their results and evaluation methodology must remain distinct. Any proposed relationship between them is future work, not a capability in the current code.

## 23. Current combined media project

The active media application is `ImagePlag/`, which now hosts the existing image checker plus video-picture and audio checks in the existing React frontend. The original standalone `vidplag/` project remains in the workspace but is not part of the combined run command. See `ImagePlag/RUN_COMBINED.txt` for the manual PowerShell commands.

- **Image check:** the existing ImagePlag pipeline compares pHash and CLIP features against the MongoDB image registry and separately reports its AI-image classifier result.
- **Video picture check:** samples up to 10 frames from a video up to five minutes long, compares frames to the ImagePlag image registry, and returns average frame similarity, matched-frame rate, and the per-frame AI-provenance vote. This does not search the internet.
- **Audio reference check:** users register local reference tracks. The app compares compact spectral fingerprints and reports an estimated matched duration/overlap against the registered library. Only fingerprints are stored; the source reference audio is discarded after registration.
- **Synthetic-audio screening:** two pinned Hugging Face checkpoints are used: `mo-thecreator/Deepfake-audio-detection` and `MelodyMachine/Deepfake-audio-detection-V2`. The second is fine-tuned from the first, so these are correlated outputs, not independent evidence. Their scores are uncalibrated and are not plagiarism percentages.
- **Separate output meanings:** video frame similarity, audio reference overlap, and synthetic-audio score are separate metrics. A missing reference library is shown as unavailable, not as 0% similarity.
- **Runtime:** one Python environment is reused from `ImagePlag/python-service/venv`; FastAPI runs on 8000, Express/MongoDB on 5000, and React/Vite on 3000. Paper Checker remains separately available on 8100/5100/5173. FFmpeg must be available on PATH.
- **Validation:** five focused unit tests cover audio matching, the unavailable-reference case, video sampling limits, and separate visual/AI vote metrics. Python dependency checks, Node syntax checks, and both frontend builds passed. Both Hugging Face checkpoints loaded and returned outputs on a synthetic audio smoke test; accuracy on representative real/synthetic recordings still requires a proper evaluation before research claims.
