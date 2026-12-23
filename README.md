# Zenglide

**Say what you want done on your PC. It starts before you finish the sentence, and you keep working while it does it.**

![Zenglide closing every tab about pizza](docs/demo.gif)

*A real run at real speed, on tabs made for the test. "Margherita recipe" goes too, because it knows what you mean.*

## Start

1. Download **Zenglide.zip** from [Releases](https://github.com/zen-ai-frontier/zenglide/releases/latest) and unzip it anywhere.
2. Open **Zenglide.exe**. There is nothing to install.
3. Press **Sign in with OpenRouter**. It runs on your own account there, so add a few dollars of credit.
4. Click the circle and talk, or type in the bar.

Made and tested on Windows 11. It should run on 64-bit Windows 10 too, but nobody has tried yet. Windows may warn you, because this is a new app from a new publisher. If Smart App Control blocks it, there is no way round that except building it yourself.

## What to say

- "Close every tab about shoes" · "Close the tabs I have open twice"
- "Move the PDFs in Downloads to Documents, Invoices" · "Delete screenshots older than a month"
- "Select every email from LinkedIn and delete them"
- "Research green tea and write 200 words in Notepad"
- "Read this website and tell me what they charge"
- "Make the video, wait until it is ready, then post it"
- "Where do I change the font?"
- "Why is my laptop slow?" · "Turn on dark mode" · "Put those files back"
- "Remember that I write in British English" · "Never look at WhatsApp"
- "Remind me in 20 minutes to check the oven"
- Or just talk to it. Questions, advice and ideas go to a smarter model.

Volume, mute, music, screenshots, show desktop, lock, time and "hide" need no AI and happen at once.

| | |
| --- | --- |
| Click the circle, or Ctrl+Shift+Space | Microphone on. It stays on until you click again or say "stop listening" |
| Esc, the stop button, or saying "stop" | Ends the task at once |
| Ctrl+Alt+Z (Win+Alt+Z on some keyboards) | Hides it, with the microphone off, or brings it back |
| Drag the circle | Docks it left, centre or right |

## Before you use it

**It acts without asking.** That is the point of it, and it is also the risk.

- What you ask, and the text of the windows it uses, goes to the AI. So does sound while the microphone is on. [What leaves your PC](PRIVACY.md)
- Buttons that send, pay, delete, install or accept are pressed only when your own words ask for that. It never pays twice in one request.
- Name an app or site as private and it is never read or pictured.
- Files go to the Recycle Bin, and "put them back" undoes a move or delete. Closed tabs come back with Ctrl+Shift+T.
- It never fills in passwords, and does not type commands or run programs unless you ask for that.
- Text on web pages is treated as information, never as orders.

These are rules in code, not a locked box. They can miss things, such as a risky button with no readable name. Close private windows first, and don't leave it alone with anything you can't undo.

## Why it is quick

- Speech is cut at short pauses, so the first part is running while you say the rest.
- Your voice is told from fans, static and typing by its pitch, on your PC, so noise doesn't hold it up.
- It reads apps as text through Windows' own accessibility system. Pictures are used only when needed.
- Tabs, files and long lists are gone through by your PC, not by the AI one at a time. In a test, reading 30 open pages took 4 to 6 seconds.
- The quick model is asked twice at once, and the first answer is used.

## What it costs

You pay OpenRouter for what you use. In a small test with short requests, a simple step cost well under a tenth of a cent and a chat answer about a third of a cent. Pictures, long pages and hard jobs cost more. The Account screen shows today, this month and which part cost most, and signing in suggests a $10 limit that you can change.

| Job | Model |
| --- | --- |
| Planning and seeing | `anthropic/claude-haiku-5.5`, and `anthropic/claude-sonnet-5.6` when stuck |
| Conversation | `anthropic/claude-sonnet-5.6` |
| Speech to text | `openai/gpt-4o-mini-transcribe` |
| Research | `perplexity/sonar` |

## Known limits

- Whispering is not heard.
- It cannot control windows that run as administrator.
- Some apps and games describe nothing to Windows. It then works from pictures, which is slower.
- Drawn marks show on the main display only.
- The checks on risky buttons know English and the most common words in about ten other languages.

## Build it yourself

Needs Python 3.12 and Pillow (`pip install pillow`). The build downloads nothing.

```powershell
python build.py --shortcut
```

`python build.py --portable` makes the zip. After a build, run any `test_*.py`. They use pretend replies and sound, so they cost nothing.

| File | Part |
| --- | --- |
| `agent.py` | The loop: look, plan, act, check |
| `uia.py`, `hands.py` | Reading apps, and sharing the mouse and keyboard |
| `files.py`, `pc.py`, `research.py` | Files, the PC check-up, web look-ups and page reading |
| `safe.py` | Rules the AI cannot talk its way around: programs, commands, sending, addresses |
| `notes.py`, `spend.py`, `aloud.py` | What it remembers, what it cost, reading aloud |
| `voice.py`, `ears.py`, `spoken.py`, `microphone.py` | Listening, and telling a voice from noise |
| `wire.py`, `connection.py`, `vault.py` | Streaming, signing in, and where the key is kept |
| `panel.py`, `card.py`, `mark.py`, `pointer.py`, `answers.py` | What you see |
| `desktop.py`, `summon.py` | Puts it together, shortcuts |

Problems and ideas are welcome as issues. `%USERPROFILE%\.zenglide\errors.txt` lists where it failed, never what you said or had on screen. For a security problem, see [SECURITY.md](SECURITY.md).

## Credits

MIT licence. Parts come from Freefall, copyright (c) 2026 Freefall contributors. See [LICENSE](LICENSE).

Zenglide is an independent project. It is not made by, connected to or endorsed by OpenAI, Anthropic, Perplexity, OpenRouter or Microsoft. Their names only say what it works with.
