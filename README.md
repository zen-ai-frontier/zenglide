<p align="center"><a href="docs/film.mp4?raw=true"><img src="docs/banner.jpg" alt="Zenglide. Talk to your PC. It does the clicking." width="100%"></a></p>

<p align="center">
<a href="https://github.com/zen-ai-frontier/zenglide/releases/latest/download/Zenglide.zip"><img src="docs/download.svg" alt="Download for Windows" height="52"></a>
<a href="docs/film.mp4?raw=true"><img src="docs/watch.svg" alt="Get the film, with sound" height="52"></a>
</p>

# Zenglide

You opened your laptop to do one thing. Then came the tabs, the files, the updates and the settings, and an hour later you still haven't written that letter.

Zenglide does the other stuff. Say **"close every tab about shoes"** and they're gone. Say **"move the PDFs in Downloads to Documents"** and they're there. It uses the apps you already have, and you can keep typing while it works.

<p align="center"><img src="docs/film.webp" alt="The film: a letter to Grandma disappears in a storm of tabs, files, updates and settings. Someone asks for the shoe tabs to be closed and the PDFs to be moved. The storm clears and the letter goes on." width="100%"></p>

## The real thing

The film is a drawing. This is a recording, at normal speed, on tabs opened for the test:

![Zenglide closing every tab about pizza](docs/demo.gif)

Nobody told it that "Margherita recipe" was about pizza.

## Things people get stuck on, and what to say

| When | Say |
| --- | --- |
| You have 40 tabs open | "Close the tabs I have open twice" |
| Your Downloads folder is a mess | "Move the PDFs in Downloads to Documents, Invoices" |
| You can't find a setting | "Where do I change the font?" or "Turn on dark mode" |
| The laptop crawls | "Why is my laptop slow?" |
| Homework is due | "Open Classroom, read my newest assignment and start a draft" |
| You're hungry | "Put a shawarma without pickles in my basket" |
| You need an answer, not ten links | "Research whether creatine helps memory" |
| Your inbox is full of one sender | "Select every email from LinkedIn and delete them" |
| You're staring at an empty page | "Research green tea and write 200 words in Notepad" |
| It did something you didn't want | "Put those files back" |

Or just talk to it, like you would to a person. [Everything you can say](docs/GUIDE.md)

## Start

1. [Download Zenglide.zip](https://github.com/zen-ai-frontier/zenglide/releases/latest/download/Zenglide.zip) and unzip it anywhere.
2. Open **Zenglide.exe**. There's no installer.
3. Pick your AI: a ChatGPT plan, or a key from OpenRouter, OpenAI, Claude, Gemini, Grok or DeepSeek.
4. Click the circle and say something.

**On a Mac or Linux**, take the file for your computer from the [newest release](https://github.com/zen-ai-frontier/zenglide/releases/latest). It says there how to open it.

Windows will probably warn you that it doesn't know this app. That's true, it's new and not signed yet. [What to do about the warning, and how to check your download](docs/GUIDE.md#the-windows-warning)

<p align="center"><img src="docs/app.png" alt="The small bar with its menu, the settings, and the list of voices" width="100%"></p>

## Why it feels different

- **It starts early.** The first part of your sentence is already running while you say the rest.
- **You stay in charge of your PC.** Keep working in another window. Esc stops it at once.
- **You can watch it research.** It opens your browser, reads the pages and tells you which ones it used.
- **Its ears and voice can be free.** After one download, listening and speaking happen on your PC, whatever AI you use.
- **Say "Hey Zen", or clap twice.** It can also learn your voice and ignore everybody else's.

## Can I trust it?

It's a program that clicks for you, so that's the right question.

- By default it asks before it pays, sends, deletes, installs or runs anything. No answer means no.
- Paying and deleting need a real click, so a voice in the room can't do it.
- Deleted files go to the Recycle Bin or the Trash.
- Name an app as private and it never looks at it.
- There's no Zenglide server and no tracking. What you say and the text of the window it works in go to the AI you picked. When you ask it to look something up, the search goes to Google too. [Exactly what leaves your PC](PRIVACY.md)

These are rules in code around an AI. They can miss things, so don't leave it alone with anything you can't undo.

## What it costs

Zenglide is free and open source. The AI behind it usually isn't. With a ChatGPT plan it uses what you already pay for. With OpenRouter, a simple step cost well under a tenth of a cent in a small test, and you can set a limit. [More about cost and models](docs/GUIDE.md#what-it-costs)

## What it can't do yet

- The Mac and Linux versions are new. They pass their tests on GitHub's machines, and hardly anyone has used them on a computer of their own yet. Windows is tested on Windows 11, on one PC.
- On Linux it needs an X11 desktop to work in your apps. On Wayland it can only talk, research and handle files.
- Only OpenRouter has been used for real. The other AIs and the ChatGPT sign-in pass tests against pretend copies.
- It can't control windows that run as administrator, and some games and apps are slow for it.

Phones come after that. [The plan for every device](docs/ROADMAP.md)

## Help out

Trying it on your PC and telling us what broke is the most useful thing you can do right now. [Tell us what happened](https://github.com/zen-ai-frontier/zenglide/issues/new/choose). If you write code, start with [CONTRIBUTING.md](CONTRIBUTING.md). If you like the idea, a star helps other people find it.

---

MIT licence. Parts come from Freefall, copyright (c) 2026 Freefall contributors. See [LICENSE](LICENSE). Zenglide is an independent project and isn't made or endorsed by OpenAI, Anthropic, OpenRouter, Microsoft or the other companies named here.
