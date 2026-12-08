# CivilsPrep.ai: your private, offline study assistant

CivilsPrep.ai is a free, open-source desktop app for Civil Services (UPSC CSE) aspirants.
Point it at a folder of **your own study material** (NCERTs, class notes, standard books you
own, newspaper clippings, Yojana and Kurukshetra PDFs, coaching handouts) and it will:

- 💬 **Answer questions** from your documents, with numbered citations to the exact file, page and topic
- 📝 **Summarise** a whole document into revision notes (key facts, Prelims pointers, Mains angles)
- ✅ **Generate Prelims-style MCQs** and quiz you, with explanations
- ✍️ **Run answer-writing practice**: get a Mains question, write with a timer and word count, and get examiner-style feedback

It runs on **Windows, macOS and Linux**, and works **completely offline** by default. There
is no account, no subscription and no telemetry, and your documents never leave your computer.
If you prefer, you can also connect your own key for an online AI (OpenAI, Claude, Gemini,
Groq, OpenRouter). That is always optional and clearly marked.

> AI can make mistakes. Always check the cited source before you memorise anything.

> **Disclaimer:** CivilsPrep.ai is an independent community project. It is not affiliated
> with, endorsed by or connected to the Union Public Service Commission (UPSC) or the
> Government of India. "UPSC" is used only to describe the exam this tool helps you prepare for.

---

## Contents

1. [What you need](#1-what-you-need)
2. [Install Ollama, the offline AI engine](#2-install-ollama-the-offline-ai-engine)
3. [Download the AI models (one time)](#3-download-the-ai-models-one-time)
4. [Install CivilsPrep.ai](#4-install-civilsprepai) (Windows, macOS, Linux)
5. [Add your study folder](#5-add-your-study-folder)
6. [How to study with CivilsPrep.ai](#6-how-to-study-with-civilsprepai)
7. [A daily study routine](#7-a-daily-study-routine)
8. [Choosing a model: offline models and online APIs](#8-choosing-a-model-offline-models-and-online-apis)
9. [Getting the best answers](#9-getting-the-best-answers)
10. [Privacy and security](#10-privacy-and-security)
11. [Troubleshooting](#11-troubleshooting)
12. [How it works](#12-how-it-works)
13. [For developers](#13-for-developers)
14. [License and legal](#14-license-and-legal)

---

## 1. What you need

| | Minimum | Recommended |
|---|---|---|
| Computer | Windows 10/11 (64-bit), macOS 12+ (Apple Silicon or Intel), or 64-bit Linux | Any of these |
| Memory (RAM) | 8 GB | 16 GB |
| Free disk space | 6 GB | 10 GB |
| Graphics card | Not needed | Optional (makes Ollama faster) |
| Internet | Only once, to download the app and models | — |

Not sure how much RAM you have?
- **Windows:** press **Ctrl + Shift + Esc** → **Performance** → **Memory**
- **Mac:** Apple menu → **About This Mac** → **Memory**
- **Linux:** run `free -h`

## 2. Install Ollama, the offline AI engine

CivilsPrep.ai uses [Ollama](https://ollama.com), a free app that runs AI models on your own computer.

- **Windows:** download **OllamaSetup.exe** from https://ollama.com/download/windows and run it.
- **macOS:** download from https://ollama.com/download/mac, open the zip, and drag **Ollama** to **Applications**. Open it once.
- **Linux:** run `curl -fsSL https://ollama.com/install.sh | sh` in a terminal.

Ollama then runs quietly in the background and starts with your computer.

> You can skip this step only if you will use an online AI with your own key (section 8) for
> both answers and search. Most aspirants should install Ollama.

## 3. Download the AI models (one time)

Easiest: open CivilsPrep.ai → **Settings** → pick a model → **Download (Ollama)**.

Or in a terminal (Windows: press the Windows key, type `cmd`, Enter; Mac: open **Terminal**):

```
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

`llama3.2:3b` (about 2 GB) writes the answers. `nomic-embed-text` (about 270 MB) searches your
documents. Section 8 lists other models for different laptops. After this, **you can switch off
the internet**.

## 4. Install CivilsPrep.ai

Download the file for your computer from the project's **Releases** page.

### Windows
1. Download **`CivilsPrep.ai-Setup-x.y.z.exe`** and double-click it.
2. If Windows shows **"Windows protected your PC"**, click **More info → Run anyway**. This appears because the app is new and not code-signed. All source code is public, so anyone can check it.
3. Follow the installer (no administrator rights needed), then open **CivilsPrep.ai** from the Start menu.
4. Uninstall any time from **Settings → Apps**.

> On older Windows 10 PCs, if the window stays blank, install the free Microsoft Edge WebView2 Runtime from https://developer.microsoft.com/microsoft-edge/webview2/.

### macOS
1. Download the right file:
   - **`CivilsPrep.ai-x.y.z-macOS-arm64.dmg`** for Apple Silicon Macs (M1, M2, M3, M4)
   - **`CivilsPrep.ai-x.y.z-macOS-x86_64.dmg`** for Intel Macs

   Not sure? Apple menu → **About This Mac**: "Chip: Apple M…" means Apple Silicon.
2. Open the .dmg and drag **CivilsPrep.ai** into **Applications**.
3. **First launch only:** the app is not signed with a paid Apple certificate, so macOS blocks a normal double-click. In **Applications**, **right-click (or Control-click) CivilsPrep.ai → Open → Open**. On newer macOS versions, if there is no Open button, go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to CivilsPrep.ai.
4. After that, open it normally from Launchpad or Applications.

### Linux
- **AppImage (any distribution):** download **`CivilsPrep.ai-x.y.z-x86_64.AppImage`**, then:
  ```
  chmod +x CivilsPrep.ai-*.AppImage
  ./CivilsPrep.ai-*.AppImage
  ```
  If it complains about FUSE, install it (`sudo apt install libfuse2`) or run it with `--appimage-extract-and-run`.
- **Debian / Ubuntu / Mint (.deb):**
  ```
  sudo apt install ./civilsprep_x.y.z_amd64.deb
  ```
  Then open **CivilsPrep.ai** from your app menu, or run `civilsprep`.

When the app opens, the bottom-left shows the status. **● Ready offline** in green means everything works.

## 5. Add your study folder

1. Make a folder, for example `Documents/UPSC Study`, and copy your files into it. Sub-folders such as `Polity`, `Economy`, `Current Affairs` are fine.
2. In CivilsPrep.ai, open **📚 My library** → **Choose folder** → pick it.
3. Click **Index my documents**. The app reads every file once and builds a private search index. Later, only new or changed files are read, so click it again whenever you add files.

### Supported files

| Kind | Extensions |
|---|---|
| Word | `.docx` `.docm` `.dotx`, old `.doc` (best with LibreOffice installed) |
| PDF | `.pdf`, including **scanned** PDFs (offline OCR) |
| Notepad and text | `.txt` `.text` `.md` `.markdown` `.log` `.json` `.xml` `.srt` |
| Rich text / OpenOffice | `.rtf` `.odt` `.odp` `.ods` |
| PowerPoint | `.pptx` (slides and speaker notes), old `.ppt` (needs LibreOffice) |
| Excel and tables | `.xlsx` `.xlsm` `.csv` `.tsv`, old `.xls` (needs LibreOffice) |
| E-books and web pages | `.epub` `.html` `.htm` `.xhtml` `.mht` |
| Photos of notes | `.png` `.jpg` `.jpeg` `.bmp` `.tif` `.tiff` `.webp` `.gif` (offline OCR) |

Other files (videos, music, zip files) are skipped and listed under "files skipped", so you know.

- **Scanned pages and photos** are read with built-in offline OCR (English). For **Hindi** OCR, install the free [Tesseract](https://github.com/tesseract-ocr/tesseract#installing-tesseract) app with the Hindi language pack and tick **Hindi OCR** in Settings.
- **Old Office files** (`.doc`, `.ppt`, `.xls`) read best when the free [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/) is installed. Without it, `.doc` files are read in a basic way, and you can always re-save them as `.docx`.

Only use material you have the right to use. CivilsPrep.ai does not include any study material.

## 6. How to study with CivilsPrep.ai

### 💬 Ask
Type a question, such as *"What are the discretionary powers of the Governor?"*, and press **Ask** (or **Ctrl + Enter**).
- The answer uses **only your documents**. Each fact has a number like **[2]**. Click it to jump to the source, and click the source name to open the file.
- Choose one document under **Search in** to stay within one book.
- If your notes don't cover the topic, the app says so instead of guessing.

### 📝 Summarise
Pick a document and click **Summarise** for revision notes: overview, key points, important terms, likely Prelims facts and Mains angles. Add a request such as *"focus on schemes and data"*. Click **Copy notes** to paste them into your notebook.

### ✅ MCQ practice
Type a topic (e.g. *"Emergency provisions"*) or pick a document, choose how many questions and the level, and click **Generate**. Click an option to answer; the right answer and an explanation with its source appear.

### ✍️ Answer writing
1. Type a topic and click **Give me a question**, or paste a previous-year question.
2. Pick 150 or 250 words, click **Start timer** (about 7 minutes for 150 words and 11 for 250), and write.
3. Click **Evaluate my answer** for a score out of 10, strengths, improvements, missed points (with sources from your notes) and a model outline.

The score is a practice aid, not an official mark.

## 7. A daily study routine

1. **Morning:** add today's newspaper notes to your folder → **Index** → **Summarise** them.
2. **After each chapter:** generate **10 MCQs** and review the source of every wrong answer.
3. **Evening:** write **2 answers** with the timer, and fix one weakness each day.
4. **Revision:** quiz yourself with **Ask**: "List the committees related to …", "Compare … and …".

## 8. Choosing a model: offline models and online APIs

Open **Settings → 1. Where the AI runs**.

### Offline with Ollama (default, free, private)

Any model in the [Ollama library](https://ollama.com/library) works: type its name and click **Download (Ollama)**. Every model already installed on your computer is shown as a button. Good choices:

| Your RAM | Model | Notes |
|---|---|---|
| 4 GB | `llama3.2:1b`, `gemma3:1b` | Very fast, basic answers |
| 8 GB | **`llama3.2:3b`** (default), `gemma3:4b`, `phi4-mini`, `qwen2.5:3b` | Best balance for most laptops |
| 16 GB | `llama3.1:8b`, `qwen2.5:7b`, `mistral:7b`, `deepseek-r1:8b`, `gpt-oss:20b`, `gemma3:12b` | Better answers, slower on CPU |
| 32 GB+ | `qwen2.5:14b`, `phi4` | Desktop quality |

**Search model** (Settings → 3): `nomic-embed-text` (default, English), **`bge-m3`** (best for **Hindi** or mixed Hindi-English notes), `mxbai-embed-large`. Changing it means re-indexing.

### Other offline apps
Choose **Other local server** to use **LM Studio** (`http://127.0.0.1:1234/v1`), **llama.cpp server** (`:8080/v1`), **Jan** (`:1337/v1`) or **vLLM**. These stay fully offline.

### Online AI with your own API key (optional)

| Provider | Get a key | Example models | Search model? |
|---|---|---|---|
| OpenAI | platform.openai.com/api-keys | click **Show available models** | Yes |
| Anthropic Claude | platform.claude.com/settings/keys | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` | No (keep Ollama) |
| Google Gemini | aistudio.google.com/apikey | `gemini-3.8-flash`, `gemini-3.5-flash-lite` | Yes |
| Groq (very fast) | console.groq.com/keys | `llama-3.3-70b-versatile`, `openai/gpt-oss-120b` | No (keep Ollama) |
| OpenRouter (hundreds of models) | openrouter.ai/keys | `openrouter/auto` or any listed model | No (keep Ollama) |
| Any OpenAI-compatible service | your provider | your provider's models | Depends |

How to use one:
1. Choose the provider, paste your key and click **Save key**.
2. Read the orange box and tick **"I understand"**. Online mode sends your question and the few matching passages from your notes to that company. Your full files and your index are never uploaded.
3. Click **Show available models** to see the current list, pick one, and click **Save settings**.

Model names change often, so use **Show available models** rather than relying on the examples above. Online providers may charge you under your own account. Keep the **search model on Ollama** so your whole library is still indexed offline.

## 9. Getting the best answers

- **Download the reranker** (Settings → 4. Answer quality). It re-reads the top 30 passages with your question and keeps the ones that really answer it. This is the biggest single improvement, and it adds well under a second. Use the **Hindi + English** reranker for bilingual notes.
- Turn on **Smarter search for vague questions** if your questions are short ("GST?"). The AI rewrites the question three ways before searching (one extra model call).
- Use a bigger model if your RAM allows (section 8), and **bge-m3** for Hindi notes.
- Notes with clear headings give better citations: CivilsPrep.ai remembers the heading each passage came from.
- **Measure it on your own notes** (optional, for advanced users running from source):
  ```
  python -m civilsprep.quality make --n 30    # writes 30 test questions from random passages
  python -m civilsprep.quality run --answers  # hit@1, hit@3, MRR, citation rate, grounded answers
  ```
  It reports search quality with and without the reranker and multi-query, so you can see what each step adds.

## 10. Privacy and security

- **Offline by default.** The app talks only to Ollama or a local server on your own computer. The code refuses any other address unless you pick an online provider, add your key and tick "I understand".
- **No open ports.** The window talks to the app engine directly; the app runs no web server.
- **No telemetry**, analytics, crash reporting, accounts or ads.
- **API keys** stay on your computer: encrypted with your Windows login on Windows, and in a file only your user can read on macOS and Linux. They are never shown again, logged, or sent anywhere except to their own provider.
- **Your data stays in one folder:** `%LOCALAPPDATA%\CivilsPrep.ai` (Windows), `~/Library/Application Support/CivilsPrep.ai` (macOS) or `~/.local/share/CivilsPrep.ai` (Linux). Your original files are only read, never changed. Delete that folder to erase everything.
- Internet is used only when you download the app, Ollama, models or the reranker, or when you choose an online provider.

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| **"Ollama is not running"** | Start the Ollama app and wait 10 seconds. |
| **"Model missing"** | Settings → choose the model → **Download (Ollama)**. |
| Answers are slow | Use `llama3.2:3b`, close heavy apps, set **Sources per answer** to 4. |
| Ollama crashes or shows a "CUDA error" | Keep **Run Ollama on CPU only** ticked (the default). |
| "No readable text" for a file | Tick **Read scanned PDF pages and images** in Settings, then index again. |
| Old `.doc`/`.ppt`/`.xls` not read | Install LibreOffice, or re-save as `.docx`/`.pptx`/`.xlsx`. |
| "The embedding model changed" | Click **Rebuild index** in My library. |
| "The API key was rejected" | Check the key and that billing is set up with that provider. |
| MCQs fail to generate | Try again, ask for fewer questions, or use a bigger model. |
| Windows SmartScreen warning | **More info → Run anyway**. |
| Mac says the app "can't be opened" | Right-click → **Open**, or **System Settings → Privacy & Security → Open Anyway**. |
| Linux AppImage won't start | `sudo apt install libfuse2`, or use the `.deb`. |

## 12. How it works

```
Your study folder (Word, PDF, scans, PowerPoint, Excel, EPUB, web pages, images…)
  │  readers.py: text per page / slide / sheet; offline OCR for scans; headings detected
  ▼
Chunks of ~1,200 characters with overlap, split at headings so topics don't mix
  │  each chunk keeps: file, page, heading
  ▼
Local index (SQLite):  FTS5 keyword index (BM25)  +  embedding vectors (nomic-embed-text / bge-m3)
  │
Question ──► [optional] multi-query rewrite ──► hybrid search: keywords + meaning, fused with
             reciprocal rank fusion (top 30) ──► cross-encoder reranker (ONNX, CPU) ──► top 6
  ▼
Chat model (Ollama, local server, or your own API) answers ONLY from numbered sources [1]…[6]
  ▼
Citation check: removes citations to sources that don't exist, warns when an answer has none
```

Why this design: keyword search catches exact terms (Article 356, Sarkaria Commission) that
meaning-based search can miss, while vectors catch paraphrases. The reranker then fixes the
order, which matters most for small offline models that can only read a few passages. Every
step runs on an ordinary laptop CPU.

## 13. For developers

### Run from source (Windows, macOS or Linux; Python 3.11+, 3.13 tested)

```bash
git clone <this repository>
cd civilsprep
python3 -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1     macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q tests      # offline tests with fake models, no Ollama needed
python run.py                  # opens the app (add --debug for developer tools)
```

### Build installers

| OS | Command (from the repository root) | Output |
|---|---|---|
| Windows | `.\packaging\build.ps1` (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)) | `packaging\Output\CivilsPrep.ai-Setup-x.y.z.exe` |
| macOS | `bash packaging/build_macos.sh` (run on each Mac type) | `dist/CivilsPrep.ai-x.y.z-macOS-<arch>.dmg` |
| Linux | `bash packaging/build_linux.sh` | `dist/*.AppImage`, `dist/*.deb` |

The GitHub Actions workflow in `.github/workflows/build.yml` runs the tests and builds all four
installers (Windows, macOS Apple Silicon, macOS Intel, Linux) on every tag or manual run. The
files appear as downloadable artifacts on the workflow run. Nothing is published automatically.

### Code map

| File | Purpose |
|---|---|
| `civilsprep/readers.py` | Reading every file type, OCR |
| `civilsprep/ingest.py` | Finding files, heading-aware chunking |
| `civilsprep/store.py` | SQLite index, hybrid search |
| `civilsprep/rerank.py` | ONNX cross-encoder reranker |
| `civilsprep/llm.py` | Ollama, OpenAI-compatible and Claude clients; offline-first rules |
| `civilsprep/keys.py` | Local API key storage (DPAPI on Windows) |
| `civilsprep/assistant.py` | Ask, summarise, MCQs, answer evaluation |
| `civilsprep/prompts.py` | All prompts in one place |
| `civilsprep/quality.py` | Built-in quality test |
| `civilsprep/api.py` | Methods the UI calls; background tasks |
| `ui/` | The interface |
| `packaging/` | PyInstaller spec, installer scripts |

Contributions are welcome: better prompts, a Hindi interface, previous-year-question practice,
code signing. Please never add copyrighted study material to this repository.

## 14. License and legal

- **Code:** [MIT License](LICENSE). Anyone may use, copy, modify and share it, including commercially, as long as the license notice is kept.
- **Bundled libraries:** all permissive (MIT, BSD, Apache-2.0, and LGPL for Qt on Linux). See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- **AI models are not included.** You download them yourself through Ollama, and each has its own license, for example the Llama Community License (Meta) and the Gemma Terms of Use (Google). Read the model's page on ollama.com before using it, especially for commercial use.
- **Online providers** (OpenAI, Anthropic, Google, Groq, OpenRouter) are governed by their own terms, under your own account.
- **Study material:** you are responsible for having the right to use the documents you add. The app keeps them on your computer and never shares them.
- **Not affiliated with UPSC:** CivilsPrep.ai is an independent community project, not affiliated with, endorsed by or connected to the Union Public Service Commission or the Government of India.
- This project is provided "as is", without warranty. AI output can be wrong; always verify with the cited source.
