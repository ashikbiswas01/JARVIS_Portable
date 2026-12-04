# JARVIS Portable

Double-click **setup.bat** only.

## What setup.bat does
1. Finds Python, or installs it (winget / python.org silent)
2. Creates venv
3. Installs requirements.txt
4. Creates .env (opens Notepad if keys empty)
5. Starts JARVIS

Next times: **run.bat**

## API keys in .env
```
GROQ_API_KEY=...
GEMINI_API_KEY=...
```
- https://console.groq.com/keys
- https://aistudio.google.com/apikey

Windows 10/11 + internet required for first run.
