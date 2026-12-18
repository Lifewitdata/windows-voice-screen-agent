<div align="center">

# 🎙️ Windows Voice Screen Agent

### Talk. It clicks. Windows-first voice + screen agent with agent analytics.

**Speak or type a command. The agent reads your screen, plans with a model,
acts through Windows UI Automation, verifies the result, speaks back,
and records every run for analytics.**

![tests](https://img.shields.io/badge/tests-53%20passed-22c55e?style=for-the-badge)
![python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![platform](https://img.shields.io/badge/Windows-11-0078D4?style=for-the-badge&logo=windows&logoColor=white)
![license](https://img.shields.io/badge/license-MIT-f59e0b?style=for-the-badge)

| ✅ Tests | ⚡ Dry-run latency | 🚀 Speed fix | 🔁 Fallback chain |
|---|---|---|---|
| **53 passed** | **6,525 ms** (2 steps) | **93.2% faster** (96,245 → 6,525 ms) | Instant → Gemini → Groq vision → Groq text |

</div>

---

## 🏆 Verified on a real Windows 11 laptop

- 🎤 Voice command opens Paint/Chrome in Drive mode; spoken replies work.
- 🔴 Live mode: continuous listening, say **"stop"** to end.
- 🖥️ Dry-run screen planning, Guide highlight, Background mode, Private one-app capture.
- 🛟 Gemini quota 429 **and** Groq vision 429 both fall back automatically; dry-run kept working.
- ⏪ Replay example: Bhopal to Ujjain search entered, Drive mode, success in 1 step, **7,427 ms**.
- 📦 Windows `.exe` built with PyInstaller.

## ✨ Features

| Area | What it does |
|---|---|
| 🎛️ **Modes** | Dry-run (default, clicks nothing), Drive, Guide highlight, Background UIA click without moving the pointer |
| 🎤 **Voice** | Local faster-whisper first (offline, zero quota), Gemini/Groq Whisper fallback. English, Hindi, Hinglish |
| 🪟 **Overlay** | Always-on-top companion, **Ctrl+Space** talk, **Esc twice** stop, Live button, Private checkbox, approval dialog |
| ⚡ **Instant commands** | Open apps/folders, scroll, "again / phir se" repeat, bare app names. No model call |
| 🧠 **Planner fallback** | Gemini `gemini-3.5-flash-lite` → Groq vision `qwen/qwen3.8-27b` → Groq text `openai/gpt-oss-20b` |
| 🛡️ **Safety** | Approval before send/delete/pay/password, password fields never read, excluded apps, no telemetry |
| 📊 **Analytics** | Every run logged locally: success rate, latency, failure reasons, instant vs model share |
| 🔌 **MCP + brain** | `sam-ai mcp` for other agents, `sam-ai serve` local HTTP, same safety gate |
| 📝 **Per-app notes** | `notes/chrome.md` is added to the planner prompt for that app |

## 🔄 How it works

```text
Voice / typed command
        ↓
Instant command? ── yes ──→ act now, no model call
        ↓ no
Screenshot + Windows UI element list
        ↓
Planner model (Gemini → Groq fallback)
        ↓
Safety gate ── risky? ──→ approval dialog
        ↓
Executor (UI Automation first, mouse/keyboard second)
        ↓
Verify → next step or done → spoken reply + analytics log
```

## 🚀 Quick start (Windows, VS Code)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-phase2.txt
pip install -e .
copy .env.example .env   # add GEMINI_API_KEY and/or GROQ_API_KEY, never commit .env
sam-ai doctor
sam-ai overlay
```

Then press **Ctrl+Space**, say **"open paint"** in Drive mode.

## 📦 Build the exe

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
Copy-Item .env dist\SamAI\.env -Force
.\dist\SamAI\SamAI.exe
```

## ⌨️ Commands

| Command | Job |
|---|---|
| `sam-ai doctor` | Platform, key presence, dependencies |
| `sam-ai overlay` | Floating companion window |
| `sam-ai voice --mode drive` | One spoken command |
| `sam-ai run --text "open paint" --mode drive` | One typed command |
| `sam-ai analytics` | Run history summary |
| `sam-ai benchmark` | Success/latency report by mode and source |
| `sam-ai replay --last 10` | Last runs with actions and outcome |
| `sam-ai mcp` / `sam-ai serve` | MCP server / local brain HTTP server |

## ⚠️ Honest limits

- Free API quotas apply to cloud planning; instant commands and local voice need no quota.
- Background UIA clicking depends on the app exposing Invoke/Toggle/Select patterns.
- Guide highlight and Background pointer behaviour are built; separate live verification is still being collected.
- First local-voice use downloads the faster-whisper small model once.

## 📄 License

MIT. Original Windows-first implementation by **Isfaque Ansari**.
