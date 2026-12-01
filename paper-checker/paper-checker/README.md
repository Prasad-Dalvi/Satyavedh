# Paper Checker

Needs: Node 18+, Python 3.10+, MongoDB running locally, and (optionally) a Groq API key.
This project reuses `ImagePlag/python-service/venv`; do not create a second Python environment.
Its API ports are 8100 (Python) and 5100 (Node) so it can run alongside the combined media app.

## 1. Python service (port 8100)
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\python-service
C:\Users\HP\Downloads\DeepFake\DeepFake\ImagePlag\python-service\venv\Scripts\python.exe -m uvicorn main:app --reload --port 8100

## 2. Node server (port 5100)
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\server
npm install
npm start

## 3. React client (port 5173)
cd C:\Users\HP\Downloads\DeepFake\DeepFake\paper-checker\paper-checker\client
npm install
npm run dev -- --host 127.0.0.1 --port 5173

Open http://localhost:5173
Pages: "/" upload, "/report/:id" report, "/history" past reports.

## Notes
- The server `.env` should use `PORT=5100`, `PYTHON_URL=http://127.0.0.1:8100`, and your existing MongoDB URL. Preserve local secrets when changing port settings.
- The Python `.env` is optional for basic checks. Add a Groq key locally only if you choose to enable Groq-backed features; never share the key.
- If you change `python-service/.env`, stop Uvicorn with Ctrl+C and start it again.
- References are looked up in Crossref, OpenAlex and Semantic Scholar. "Check by hand" means it could not be confirmed online (common for books, preprints and reports).
