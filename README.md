# AI Video Assistant

Turn a meeting recording or public YouTube video into a searchable transcript. Full analysis adds a summary, action items, decisions, open questions and chat grounded in the recording.

![Recording upload and analysis settings](docs/workspace.png)

[Mobile view](docs/mobile.png) ? [Example meeting report](docs/report.png)

## Getting started

1. Upload audio or video, paste a YouTube link, or select a file path when running locally.
2. Choose the spoken language and output, then select **Start analysis**.
3. Read the transcript, explore the report, or download a text copy before starting another session.

| Mode | Processing | Required credentials |
| --- | --- | --- |
| English transcript | Whisper on the machine running the app | None |
| Hinglish transcript | Sarvam transcribes and translates audio into English | SARVAM_API_KEY |
| Full analysis and chat | Mistral processes transcript text. MiniLM and Chroma retrieve relevant passages. | MISTRAL_API_KEY, plus SARVAM_API_KEY for Hinglish |

## Windows setup

Use Python 3.11–3.13 and put FFmpeg on PATH. Run PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r Requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python -m unittest -v test
.\.venv\Scripts\python -m streamlit run app.py --server.address localhost
```

Keep .env private. Restart after editing it. English transcript-only mode works
without API credentials. Whisper downloads the small model on first use.
Hinglish sends audio to Sarvam and requires SARVAM_API_KEY. Full analysis
sends text to Mistral and requires MISTRAL_API_KEY. Chat uses the MiniLM
embedding model (downloaded on first use) and a separate in-memory Chroma
collection per analysis. Old vector_db folders are ignored. Clear process
memory by stopping the app. Use locally because file paths refer to the server.

## Deploy from GitHub to Vercel

1. Push the project, including the root Dockerfile, vercel.json, .dockerignore and docs directory, to the main branch.
2. In the [Vercel dashboard](https://vercel.com/new), import Tarunpawar07/AI-Video-Assistant from GitHub. Authorize access to that repository if requested.
3. Use the repository root as the Root Directory and **Container** as the framework preset. The Dockerfile installs CPU PyTorch and FFmpeg and starts Streamlit on port 80.
4. Configure Production environment variables for the modes you plan to use. Copy real keys from your local .env into Vercel Settings. Keep the local .env private. WHISPER_MODEL defaults to small and SARVAM_STT_MODEL defaults to saaras:v4.
5. Deploy. Open the generated URL and test an English transcript with a short audio file under 4 MB. Download the transcript, then test Full analysis if its key is configured. Redeploy after changing environment variables.

The hosted app accepts uploads up to 4 MB and public YouTube links. Local file paths are available on desktop. Models download on first use, and session results reside in memory. Long recordings can exceed the function duration or available memory. Check the build log for the final image size and the project's Large Functions eligibility if the image exceeds its allowance. Restrict deployment access before sharing an instance that uses your paid API keys.

[Vercel container setup](https://vercel.com/changelog/deploy-a-container-from-a-plain-dockerfile) ? [Container limits](https://blog.vercel.com/kb/guide/vercel-docker-python-apps)

## Author

Tarun Pawar ? MCA, AI/ML Specialization
