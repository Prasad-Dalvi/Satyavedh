# Satyavedh

Satyavedh is a student prototype for screening media and academic papers. The
combined media app supports image, video, and audio checks; Paper Checker is a
separate companion app.

## What it does

- **Images:** compares uploaded images against the local image registry using
  perceptual hashes and CLIP embeddings, and reports a separate AI-image
  screening result.
- **Video:** samples up to 10 frames from videos up to five minutes long. It
  compares sampled frames against registered images and reports frame-based
  AI-provenance signals.
- **Audio:** compares audio against tracks registered in a local fingerprint
  library and separately reports synthetic-audio screening scores from two
  Hugging Face checkpoints.
- **Paper Checker:** checks a submitted paper's references and text for
  review leads. It remains a separate app and database/API service.

These are screening signals, not proof of plagiarism, authorship, or AI
generation. Video and audio matching use local registered references; they do
not search the whole internet. The two audio checkpoints have related
training lineage, and their scores are not independent or calibrated.

## Project layout

```text
ImagePlag/                   Combined image, video, and audio application
paper-checker/paper-checker/  Separate paper-screening application
vidplag/                     Earlier standalone video prototype and research handoff
```

The combined app reuses the existing ImagePlag React, Express, FastAPI, and
MongoDB services. Video and audio analysis are implemented in the shared
Python service; no separate VidPlag server is needed for the combined app.

## Technology

- React and Vite frontend
- Node.js and Express APIs
- Python and FastAPI analysis services
- MongoDB persistence
- OpenCV and FFmpeg for video/audio processing
- PyTorch and Hugging Face Transformers for model-based screening

## Run locally on Windows

1. Start MongoDB on `127.0.0.1:27017`.
2. Ensure FFmpeg is installed and available on `PATH`.
3. Use the existing shared Python environment at
   `ImagePlag/python-service/venv`; do not create another virtual environment.
4. Follow [RUN_COMBINED.txt](ImagePlag/RUN_COMBINED.txt) for one-time
   dependency installation and copy-paste PowerShell commands.
5. Open the combined app at `http://localhost:3000`. Start the optional Paper
   Checker services from the same command file to use its link at
   `http://localhost:5173`.

The local ports are:

| Service | Port |
| --- | ---: |
| Combined React frontend | 3000 |
| ImagePlag Express API | 5000 |
| ImagePlag FastAPI | 8000 |
| Paper Checker Express API | 5100 |
| Paper Checker FastAPI | 8100 |
| Paper Checker React frontend | 5173 |

The first audio analysis downloads the two model checkpoints and may be slow,
especially on CPU.

## Documentation

- [Combined media app details](ImagePlag/README.md)
- [Paper Checker startup commands](paper-checker/paper-checker/RUN_COMMANDS.txt)
- [VidPlag research handoff](vidplag/VIDPLAG_RESEARCH_HANDOFF.md)

Keep local `.env` files, API keys, virtual environments, and private uploads
out of source control. Use the checked-in `.env.example` files as templates.
