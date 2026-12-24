# Zenglide

**Say what you want done on your PC. It starts before you finish the sentence, and you keep working while it does it.**

![Zenglide closing every tab about pizza](docs/demo.gif)

*A real run at real speed, on tabs made for the test. "Margherita recipe" goes too, because it knows what you mean.*

## Start

1. Download **Zenglide.zip** from [Releases](https://github.com/zen-ai-frontier/zenglide/releases/latest) and unzip it anywhere.
2. Open **Zenglide.exe**. There is nothing to install.
3. Choose your AI. Use a plan you already pay for ([ChatGPT or Claude](#use-the-plan-you-already-have)), sign in with OpenRouter, paste a key from Claude, OpenAI, Gemini, Grok, DeepSeek or OpenRouter, or use your own server.
4. Click the circle and talk, or type in the bar.

Made and tested on Windows 11. It should run on 64-bit Windows 10 too, but nobody has tried yet. Windows may warn you, because this is a new app from a new publisher. If Smart App Control blocks it, there is no way round that except building it yourself.

## Use the plan you already have

**ChatGPT.** Press **Continue with ChatGPT** and allow it on OpenAI's own page. What Zenglide does then counts towards the limits of your ChatGPT plan. This uses OpenAI's [Sign in with ChatGPT for open-source apps](https://developers.openai.com/siwc/token-sharing-open-source), which is a preview, so it can change. It doesn't turn speech into words, so voice needs a key of its own.

**Claude.** Anthropic [doesn't let other apps sign in with a Claude plan](https://code.claude.com/docs/en/legal-and-compliance), so it works the other way round. Press **Use my Claude plan**, switch on the Claude app, close Claude completely and open it again. Then ask Claude: "Use Zenglide to tidy my Downloads". Claude does the thinking on your plan, and Zenglide does the work on your PC. The ChatGPT app can use Zenglide the same way.

Zenglide asks you before it lets an app in. Esc stops it and takes the permission back. Switching it off removes it from that app's settings.

Both are new. They pass tests against pretend copies of these services, but have not been used with a real plan yet. If something goes wrong, please open an issue.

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
- "Open Gmail" · "Open YouTube and search for lofi" · "No, in Chrome"
- "Research whether creatine helps memory"
- Or just talk to it. Questions, advice and ideas go to a smarter model.

Volume, music, screenshots, tabs, scrolling, going back, timers, sums, the time, and opening apps, folders and websites need no AI and happen at once.

**Websites.** "Open Gmail" goes to the Gmail tab you have open, or to a new tab in the browser you are using. When something is both an app and a website, it opens the app if you have it. Say "no, in Chrome" once and it does that from then on.

**Research.** It searches in your browser while you watch, reads the best pages and writes a short answer with its sources. Move to another window and it leaves the browser alone and finishes in the background. Settings, More can turn the browser part off.

**It learns what you like.** After a few times it knows that "my email" means Gmail. This stays in a file on your PC, and a short version goes to your AI with a request. Settings, More, What it remembers shows all of it. You can delete any line, or turn learning off.

| | |
| --- | --- |
| Click the circle, or Ctrl+Shift+Space | Microphone on. It stays on until you click again or say "stop listening" |
| Esc, the stop button, or saying "stop" | Ends the task at once |
| Ctrl+Alt+Z (Win+Alt+Z on some keyboards) | Hides it, with the microphone off, or brings it back |
| Drag the circle | Docks it left, centre or right |

## Before you use it

**It works your PC for you.** You choose when it asks first, during setup or later in the menu under Settings, Ask before:

| | |
| --- | --- |
| Only when it matters | Before it pays, sends, deletes, installs or runs something. Setup starts with this one |
| Before every step | Before each click and everything it types |
| Never | It gets on with it. Esc always stops it |

A question shows what will be pressed, the words it will send and the amount when there is one. No answer means no. Paying and deleting need a click on Allow, so a voice in the room can't do it.

- What you ask, and the text of the windows it uses, goes to the AI. So does sound while the microphone is on. [What leaves your PC](PRIVACY.md)
- Buttons that send, pay, delete, install or accept are pressed only when your own words ask for that. It never pays twice in one request.
- Name an app or site as private and it is never read or pictured.
- Files go to the Recycle Bin, and "put them back" undoes a move or delete. Closed tabs come back with Ctrl+Shift+T.
- It never fills in passwords, and does not type commands or run programs unless you ask for that.
- Text on web pages is treated as information, never as orders.

Settings, Safety and privacy shows all this in short, and can remove everything Zenglide keeps on your PC. Each release comes with a checksum, `Zenglide.zip.sha256`, to check your download: `Get-FileHash Zenglide.zip`.

These are rules in code, not a locked box. They can miss things, such as a risky button with no readable name. Close private windows first, and don't leave it alone with anything you can't undo.

## Why it is quick

- Speech is cut at short pauses, so the first part is running while you say the rest.
- Your voice is told from fans, static and typing by its pitch, on your PC, so noise doesn't hold it up.
- It reads apps as text through Windows' own accessibility system. Pictures are used only when needed.
- Tabs, files and long lists are gone through by your PC, not by the AI one at a time. In a test, reading 30 open pages took 4 to 6 seconds.
- With OpenRouter the quick model is asked twice at once, and the first answer is used.

## What it costs

Nothing extra with a ChatGPT or Claude plan, within its limits. With a key you pay the maker of the AI you choose. With OpenRouter, in a small test with short requests, a simple step cost well under a tenth of a cent and a chat answer about a third of a cent. Pictures, long pages and hard jobs cost more. For OpenRouter, Settings, Your AI shows today, this month and which part cost most, and signing in suggests a $10 limit that you can change.

These are the models with OpenRouter. With another key, Zenglide picks a quick and a careful one from the list your key can use, and checks that it can see pictures.

| Job | Model |
| --- | --- |
| Planning and seeing | `anthropic/claude-haiku-5.5`, and `anthropic/claude-sonnet-5.6` when stuck |
| Conversation | `anthropic/claude-sonnet-5.6` |
| Speech to text | `openai/gpt-4o-mini-transcribe` |
| Research | `perplexity/sonar` |

## Voice, and other AIs

Ask out loud and it answers out loud, while the words light up in a small box. Drag the box anywhere, or push it into the side of the screen to keep it as a tab. Cut in by saying "stop" or its name, or press Esc. **Settings, Voice** has six voices, one of them the free one in Windows, and a choice between always, only when you talk, and never. The natural voices need an OpenRouter or OpenAI key. With OpenRouter an answer costs roughly half a cent.

A ChatGPT plan and Claude, Grok and DeepSeek keys can't turn speech into words. Add a second key from OpenRouter, OpenAI or Gemini for that, or type instead. DeepSeek and your own server can't look things up on the web either, so Zenglide uses another key you added, or your browser.

Only OpenRouter has been used for real so far. The others are tested against a pretend copy of each service. If one misbehaves, please open an issue.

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
| `sense.py`, `habits.py` | Which names are websites, and what it learned about you |
| `notes.py`, `spend.py`, `aloud.py` | What it remembers, what it cost, reading aloud |
| `voice.py`, `ears.py`, `spoken.py`, `microphone.py` | Listening, and telling a voice from noise |
| `brain.py`, `wire.py`, `connection.py`, `vault.py` | The AI services, streaming, setup, and where keys are kept |
| `plan.py` | Signing in with a ChatGPT plan |
| `bridge.py`, `door.py` | Letting the Claude and ChatGPT apps use Zenglide (MCP) |
| `safety.py` | The safety window, and removing everything |
| `panel.py`, `card.py`, `mark.py`, `pointer.py`, `answers.py` | What you see |
| `desktop.py`, `summon.py` | Puts it together, shortcuts |

Problems and ideas are welcome as issues. `%USERPROFILE%\.zenglide\errors.txt` lists where it failed, never what you said or had on screen. For a security problem, see [SECURITY.md](SECURITY.md).

## Credits

MIT licence. Parts come from Freefall, copyright (c) 2026 Freefall contributors. See [LICENSE](LICENSE).

Zenglide is an independent project. It is not made by, connected to or endorsed by OpenAI, Anthropic, Perplexity, OpenRouter or Microsoft. Their names only say what it works with.
