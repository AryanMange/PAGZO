# Pagzo: private document search

Needs Python 3.12 and Ollama (`ollama pull llama3.2:3b`).

**Start:** open Ollama, then double-click `start_pagzo.bat`. If the page is not ready, refresh it.
The first run installs libraries and downloads models, so it needs internet.

**Scanned PDFs:** install Tesseract OCR with English, Hindi and Marathi.

**Accuracy test:** copy `questions_example.csv` to `questions.csv`, add about 50 questions
(question, file, page), then run `.venv\Scripts\python.exe evaluate.py`.

**Your data** is in the `data` folder. Keep it when you update. There is no login, so do not share a public link.
