# Third-party notices

CivilsPrep.ai is released under the MIT License (see `LICENSE`). The installers
bundle the open-source libraries below. All of them allow redistribution in an
MIT-licensed application. Their license texts are included inside the installed
app folder by PyInstaller (each package's `*.dist-info/LICENSE*` files).

| Component | Used for | License |
|---|---|---|
| Python | Runtime | PSF License |
| pywebview | App window | BSD-3-Clause |
| PySide6 / Qt (Linux builds only) | App window on Linux | LGPL-3.0 (dynamically linked, unmodified) |
| pypdf | PDF text | BSD-3-Clause |
| pypdfium2 / PDFium | Rendering scanned PDF pages | Apache-2.0 / BSD-3-Clause |
| python-docx | Word files | MIT |
| openpyxl, et_xmlfile | Excel files | MIT |
| striprtf | RTF files | BSD-3-Clause |
| NumPy | Vector search | BSD-3-Clause (and compatible) |
| Pillow | Images | MIT-CMU (HPND) |
| RapidOCR + PP-OCR models | Offline OCR | Apache-2.0 |
| ONNX Runtime | OCR and reranker inference | MIT |
| OpenCV (headless) | OCR image processing | Apache-2.0 (bundled FFmpeg parts LGPL) |
| pyclipper, Shapely, PyYAML, OmegaConf, colorlog, six | OCR helpers | MIT / BSD |
| tqdm | Progress (OCR dependency) | MPL-2.0 AND MIT |
| requests | OCR dependency | Apache-2.0 |
| tokenizers, huggingface-hub | Reranker tokenizer | Apache-2.0 |
| protobuf, flatbuffers, packaging | ONNX Runtime dependencies | BSD-3-Clause / Apache-2.0 |

Build tools (not part of the app's license): PyInstaller (GPL-2.0 with a bootloader
exception that allows distributing built apps under any license), Inno Setup
(free for any use), appimagetool (MIT).

## Not bundled (the user installs or downloads them)

| Component | License |
|---|---|
| Ollama | MIT |
| AI models via Ollama | Each model's own license, e.g. Llama 3.x Community License (Meta), Gemma Terms of Use (Google), Qwen2.5 (Apache-2.0 for most sizes), Mistral 7B (Apache-2.0), Phi-4 (MIT), DeepSeek-R1 (MIT), gpt-oss (Apache-2.0). Check the model page on ollama.com before use. |
| Rerankers (downloaded in Settings) | cross-encoder/ms-marco-MiniLM-L6-v2 and cross-encoder/mmarco-mMiniLMv2-L12-H384-v1, Apache-2.0 |
| Tesseract OCR (optional, for Hindi) | Apache-2.0 |
| LibreOffice (optional, for old .doc/.ppt/.xls) | MPL-2.0 |
| Online AI providers (optional) | Governed by each provider's own terms of service |
