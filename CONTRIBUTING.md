# Working on Zenglide

You don't need to write code to help. The most useful thing right now is a PC that isn't ours: Windows 10, a second screen, another language, another AI. [Tell us what happened](https://github.com/zen-ai-frontier/zenglide/issues/new/choose), good or bad.

## Before a big change

Open an issue first and say what you'd like to change and why. It saves you from building something that doesn't fit. Small fixes can go straight to a pull request.

A few things we care about:

- **Fix the cause.** If "close tabs about pizza" fails in Spanish, it probably fails in more languages than Spanish.
- **Nothing extra.** A feature has to earn its place on a very small bar.
- **Plain words.** Anything a user reads should make sense to somebody who has never seen code.
- **The safety rules stay.** `safe.py` decides what the AI can't talk its way around. A change there needs a test.

## Build it yourself

Needs Python 3.12 and Pillow (`pip install pillow`). For speech on the PC, and for the zip, also `pip install --no-deps sherpa-onnx-core==2.0.4`. The build downloads nothing.

On a Mac also `pip install pyobjc-framework-Quartz pyobjc-framework-ApplicationServices pyobjc-framework-Cocoa pyobjc-framework-UniformTypeIdentifiers`, on Linux `pip install jeepney`, and `pip install pyinstaller` for the download on either.

The code is in the `app` folder. Files in `app/mac`, `app/linux` and `app/unix` (both of them) take the place of the Windows file with the same name when you build there.

```powershell
cd app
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
| `lips.py` | Speaking with a natural voice on this PC |
| `manners.py`, `past.py`, `wake.py`, `who.py` | How it talks, earlier conversations, being called, whose voice it is |
| `notes.py`, `spend.py`, `aloud.py` | What it remembers, what it cost, reading aloud |
| `voice.py`, `ears.py`, `spoken.py`, `microphone.py` | Listening, and telling a voice from noise |
| `local.py`, `hearing.py` | Speech into words on the PC, and choosing how |
| `brain.py`, `wire.py`, `connection.py`, `vault.py` | The AI services, streaming, setup, and where keys are kept |
| `plan.py` | Signing in with a ChatGPT plan |
| `bridge.py`, `door.py` | Letting the Claude and ChatGPT apps use Zenglide (MCP) |
| `safety.py` | The safety window, and removing everything |
| `panel.py`, `card.py`, `mark.py`, `pointer.py`, `answers.py` | What you see |
| `desktop.py`, `summon.py` | Puts it together, shortcuts |

`%USERPROFILE%\.zenglide\errors.txt` lists where it failed, never what you said or had on screen. For a security problem, see [SECURITY.md](SECURITY.md).

The tests also run by themselves on every pull request.
