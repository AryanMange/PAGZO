Pagzo

Ask questions about your own documents. It runs on your computer.

You need
Python 3.12
Ollama
First-time setup

Open PowerShell in the folder that has app.py, then run:

ollama pull llama3.2:3b
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Start
Open Ollama.
Double-click start_pagzo.bat.
Go to http://127.0.0.1:8000
Use
Click Add files and choose a PDF or Word file.
Type or speak your question.
Press Enter.
Click Show sources to check the answer.
Features
Answers with sources
Multiple chats
Voice typing
Document summaries (choose one file, then type "Summarise")
Good to know
The first run needs internet.
Scanned PDFs need Tesseract OCR.
Your files and chats are saved in the data folder. Do not upload it to GitHub.
Pagzo can make mistakes. Check important information.
Made by

Aryan Mange
