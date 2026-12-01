# Image Plagiarism Checker (MERN + Python)

Checks uploaded images against a database of previously uploaded images for
near-duplicates (perceptual hash) and style/content similarity (CLIP embeddings).
Zero-cost stack — no paid APIs required.

The combined Satyavedh app also checks sampled video frames against the image
registry and extracts audio for reference matching and synthetic-audio
screening. Paper Checker remains a companion app, opened from the main page.

## Architecture

```
React (client) --> Express (server) --> Python/FastAPI (python-service)
                          |                       |
                       MongoDB              image/video/audio models
```

- **client/** — React (Vite) upload UI
- **server/** — Express API: handles uploads, talks to Mongo + Python service
- **python-service/** — FastAPI: computes perceptual hash + CLIP embedding, compares two images

## Combined image, video, and audio checks

The active combined application is this `ImagePlag/` project. It uses the
existing React frontend, Express API, FastAPI service, MongoDB, and the one
shared Python environment at `ImagePlag/python-service/venv`. The separate
`vidplag/` folder is retained as the earlier standalone prototype; do not
start it for the combined app.

- **Image:** existing pHash/CLIP comparison against previously registered images,
  plus the existing AI-image classifier ensemble.
- **Video picture:** samples up to 10 frames from videos no longer than five
  minutes, compares each frame to the registered ImagePlag images, and reports
  average frame similarity, matched-frame rate, and the existing per-frame
  AI-provenance vote. Similarity is limited to this local registry, not a
  whole-web search.
- **Audio reference matching:** users can register up to 50 reference tracks.
  The service stores a compact acoustic fingerprint (not the uploaded
  reference audio) and estimates how much of a submitted clip aligns with a
  registered track. This experimental spectral-fingerprint score is not a
  legal plagiarism determination and may miss edits or produce false matches.
- **Synthetic-audio screening:** two Hugging Face audio-classification
  checkpoints provide separate synthetic-likelihood scores:
  `mo-thecreator/Deepfake-audio-detection` and
  `MelodyMachine/Deepfake-audio-detection-V2`. The second checkpoint is
  fine-tuned from the first, so their outputs are correlated, not independent
  votes. Their scores are uncalibrated screening signals—not plagiarism
  percentages or proof that a person used AI.
- **Modes:** the main page offers Image, Video picture, Video audio, Video +
  audio, and standalone Audio checks. Image/video similarity and audio
  reference overlap are displayed as separate metrics; synthetic-audio score
  is labeled separately.
- **Paper Checker:** the main-page button opens `http://localhost:5173`.
  Paper Checker's API uses ports 5100 and 8100 so it can run alongside the
  combined media app (which uses 5000 and 8000).

FFmpeg must be installed and available on `PATH` for audio decoding. Audio
model weights download from Hugging Face on first audio analysis (about 756 MB
combined, plus framework/runtime memory). This project runs both models on CPU
when CUDA is unavailable, so first inference can be slow.

## Run locally (Windows)

The copy-paste PowerShell setup is in [RUN_COMBINED.txt](RUN_COMBINED.txt). It
includes one-time dependency installation and commands for all three combined
media services. It also gives the three optional Paper Checker commands, which
use separate ports and the same ImagePlag Python environment.

Start MongoDB before the APIs. FFmpeg must be installed and available on
`PATH`. Keep using `ImagePlag/python-service/venv`; do not create another
virtual environment. Start the Paper Checker services too if you want the
main-page button to open its UI at `http://localhost:5173`.

The combined app runs at `http://localhost:3000`. If dependencies have already
been installed, skip the one-time setup section in the command file.

## Deploying (one container, one URL, free — Hugging Face Spaces)

Everything — Python AI service, Express API, and the built React app — runs
in a **single Docker container** (see `Dockerfile` / `start.sh` at the
project root). Express is the only public process; it serves the API *and*
the built React app itself, and talks to Python internally over
`localhost:8000`. One deployment, one URL, nothing else to stand up.

**Why Hugging Face Spaces:** its free CPU tier gives 16GB RAM and 2 vCPUs at
no cost, permanently — not a trial — with no credit card required. That's
enough headroom for CLIP + 3 AI-detection models, which a typical free-tier
web host (512MB-1GB) can't hold.

### 1. MongoDB Atlas
atlas.mongodb.com → free M0 cluster → Database Access (add a user) →
Network Access (allow `0.0.0.0/0` for simplicity) → Connect → copy the
`mongodb+srv://...` connection string.

### 2. Create the Space (dashboard only, no CLI)
1. huggingface.co → sign up/log in → New → Space
2. Give it a name, choose **Docker** as the Space SDK, choose **Public** or
   **Private**, hardware stays on the free **CPU basic** tier
3. Once created, go to the **Files** tab → **Add file → Upload files** →
   drag your whole project folder in (the `Dockerfile` needs to end up at
   the repo root)
4. Go to **Settings → Variables and secrets** → add a secret:
   - `MONGO_URI` = your Atlas connection string
   (leave `PYTHON_SERVICE_URL` alone — it's already set inside the Dockerfile)
5. The Space builds automatically on upload. Watch the **Logs** tab — first
   build is slow (installing torch/transformers, ~1GB); after that it's
   cached. Once it says "Running", your app is live at
   `https://<your-username>-<space-name>.hf.space`

### 3. Keep it awake with UptimeRobot (free)
Free Spaces sleep after 48 hours with no visits — not billed, just paused,
and the next visitor wakes it back up with a short delay. To avoid that
delay entirely for anyone checking the project out:

1. uptimerobot.com → sign up (free plan)
2. Add New Monitor → **HTTP(s)** → paste your Space URL + `/ping`
   (e.g. `https://<your-username>-<space-name>.hf.space/ping`) — this hits
   the dedicated lightweight endpoint in `server.js` that just confirms the
   container is alive, without touching Python or loading any AI model
3. Set the check interval to **every 5 minutes** (free plan's minimum) —
   comfortably under the 48-hour sleep threshold
4. Save. UptimeRobot now pings the Space regularly, keeping it awake
   indefinitely at no cost.

That's it — one link, always warm, still free.

### Known limitations, worth knowing upfront
- **Disk isn't persistent.** Uploaded images in `server/uploads` are wiped
  on rebuild/restart. Fine for a demo; persisting uploads long-term would
  mean switching to Cloudinary or S3 later.
- Hugging Face's free-tier terms can shift over time — worth a quick check
  of huggingface.co/pricing before relying on this beyond a personal project.
- UptimeRobot's free plan pings publicly reachable URLs only — fine here
  since the Space is public, but keep that in mind if you ever make it private.

## How matching works

1. On upload, Express sends the file to Python's `/analyze` endpoint.
2. Python returns a perceptual hash (pixel-level fingerprint), a CLIP
   embedding (semantic/style fingerprint), and an AI-generation estimate.
3. Express compares the new image against every existing image in MongoDB by
   calling Python's `/compare` endpoint for each pair.
4. Results are tagged:
   - `near_duplicate` — hash distance is low (same image, lightly edited)
   - `similar` — CLIP cosine similarity is high (recolored, cropped, or
     stylistically close)
   - `no_match` — neither threshold triggered

Thresholds live in `python-service/app/compare.py` — tune them once you have
real test images (start with the given defaults: hash distance ≤ 8, cosine
similarity ≥ 0.9).

## AI-generation detection (separate from duplicate matching)

Each upload is run through an **ensemble of three open-source classifiers**
pulled from Hugging Face (no API key or cost):
- `umm-maybe/AI-image-detector`
- `Organika/sdxl-detector`
- `dima806/ai_vs_real_image_detection`

They vote, and the response includes both the majority verdict and the full
per-model breakdown (so you can see when models disagree, not just a single
number). This is a **different problem** from duplicate detection: it looks
at statistical artifacts within a single image rather than comparing it to
anything else.

Why an ensemble instead of one model: a 2026 benchmark study of open-source
AI-image detectors found no consistent best performer — rankings shift
dramatically across image types and generators. Voting across three
independently-trained models means one model's blind spot doesn't silently
drive the whole verdict.

Important limitations, surfaced directly in the UI, not just here:
- Even the ensemble is meaningfully less accurate than paid detection APIs
  (Hive, Sightengine) — treat it as one signal, never a definitive verdict.
- It's especially unreliable on photorealistic images from newer generators,
  which these open-source models weren't trained to catch.
- First call downloads all three models (~1GB total) — expect the first
  upload after starting the Python service to be slow. If disk space is
  tight, trim `MODEL_NAMES` in `python-service/app/ai_detection.py` down to
  1-2 entries; with 2 models a tie is possible and is broken by summed
  confidence.

## Known limitations (by design, to stay free)

- Only compares against images already uploaded to **this** database — it does
  not search the whole internet. Adding whole-web reverse search later would
  require a paid API (Google Vision, TinEye, Bing Visual Search).
- Comparing against every existing image (O(n) per upload) is fine for a
  prototype/small dataset; at scale you'd want a vector index (e.g. FAISS or
  MongoDB Atlas Vector Search) instead of a live loop.

## Next steps you could add

- Show image thumbnails in the results list (serve via `/uploads` static route)
- Pagination on `GET /api/images` once the dataset grows
- Vector index for faster comparison at scale
- User accounts / auth if this needs to be multi-user with permissions
