<p align="center"><a href="https://zen-ai-frontier.github.io/zenglide/"><img src="docs/banner.webp" alt="Zenglide. An AI that uses your computer for you. You just talk. Free and open source." width="100%"></a></p>

<p align="center">
<a href="https://github.com/zen-ai-frontier/zenglide/releases/latest/download/Zenglide.zip"><img src="docs/download.svg" alt="Download for Windows" height="52"></a>
</p>

<p align="center"><a href="https://github.com/zen-ai-frontier/zenglide/releases/latest">Mac and Linux</a> · <a href="https://zen-ai-frontier.github.io/zenglide/">Try it on the website</a> · <a href="docs/GUIDE.md">Everything you can say</a></p>

# Zenglide

You say what you want. Zenglide opens the apps and websites you already use, clicks, types and reads its way through, and tells you when it's done. You can keep working in another window meanwhile.

<p align="center"><img src="docs/jobs.webp" alt="Four jobs: ordering a pizza without olives and stopping before the money, starting a history assignment, picking what matters from an inbox, and giving an app idea to Claude and ChatGPT." width="100%"></p>

<p align="center"><sub>This is a drawing of what it does. On the <a href="https://zen-ai-frontier.github.io/zenglide/">website</a> you can give it orders yourself.</sub></p>

## What people say to it

| For | Say |
| --- | --- |
| **School** | "What homework do I have due?" · "Open my newest English assignment and start a draft" |
| **Shopping** | "Put a USB-C cable under 40 dirhams in my basket" |
| **Messages** | "Tell Sam I'm coming on Thursday at 5" |
| **Forms** | "Fill in the trip form. I'm in 9B and allergic to nuts" |
| **Ideas** | "Make me a quiz app for my biology test" |
| **Questions** | "Research whether creatine helps memory" · "Explain this page like I'm new to it" |
| **The laptop** | "Why is my laptop slow?" · "Where do I change the font?" · "Put those files back" |

Or just talk to it, like you would to a person.

## New in 1.4

- **It builds your ideas in the background.** Say what you want made. If it added something you didn't say, it shows you first. Then it hands the job to your own Claude Code or Codex, checks the result against what you asked for, sends it back if something is missing and tells you when it's ready.
- **It updates itself.** Say "update Zenglide".
- **It can live on your phone.** Connect a private Telegram chat, ask how things are going, and say yes or no from there.
- **It knows when to stop.** If a page won't let it through, it says so instead of trying the same thing again and again.
- **It's quicker.** Reading a short page took over four seconds. Now it takes about one.

[Everything that changed](https://github.com/zen-ai-frontier/zenglide/releases/latest)

## Start

1. [Download Zenglide.zip](https://github.com/zen-ai-frontier/zenglide/releases/latest/download/Zenglide.zip) and unzip it anywhere.
2. Open **Zenglide.exe**. There's no installer.
3. Pick your AI: a ChatGPT plan, or a key from OpenRouter, OpenAI, Claude, Gemini, Grok or DeepSeek.
4. Click the circle and say something.

**On a Mac or Linux**, take the file for your computer from the [newest release](https://github.com/zen-ai-frontier/zenglide/releases/latest). It says there how to open it.

Windows will probably warn you that it doesn't know this app. That's true, it's new and not signed yet. [What to do about the warning, and how to check your download](docs/GUIDE.md#the-windows-warning)

<p align="center"><img src="docs/app.png" alt="The small bar with its menu, the list of projects, and one finished project with what was tested" width="100%"></p>

## Why it feels different

- **It starts early.** The first part of your sentence is already running while you say the rest.
- **You can watch it.** It works in your own browser and apps, and you can take over at any moment.
- **Its ears and voice can be free.** After one download, listening and speaking happen on your computer, whatever AI you use.
- **Say "Hey Zen", or clap twice.** It can also learn your voice and ignore everybody else's.

## Can I trust it?

It's a program that clicks for you, so that's the right question.

- By default it asks before it pays, sends, deletes, installs or runs anything. No answer means no.
- Paying and deleting need a real click, so a voice in the room can't do it. If you connect your phone, your own chat can say yes too.
- Deleted files go to the Recycle Bin or the Trash. Esc stops it at once.
- Name an app as private and it never looks at it.
- There's no Zenglide server and no tracking. What you say and the text of the window it works in go to the AI you picked. [Exactly what leaves your computer](PRIVACY.md)

These are rules in code around an AI. They can miss things, so don't leave it alone with anything you can't undo.

## What it costs

Zenglide is free and open source. The AI behind it usually isn't. With a ChatGPT plan it uses what you already pay for. With OpenRouter, a simple step cost well under a tenth of a cent, and filling a basket on a real shop cost about 5 cents. You can set a limit. [More about cost and models](docs/GUIDE.md#what-it-costs)

## What it can't do yet

- Some shops sell only in their phone app. On Talabat's website, adding food kept bringing up "Switch to the app", so Zenglide tells you and stops. On Amazon.ae it filled the basket.
- The Mac and Linux versions pass their tests on GitHub's machines, but hardly anyone has used them on a computer of their own yet. Windows is tested on Windows 11, on one PC.
- On Linux it needs an X11 desktop to work in your apps. On Wayland it can only talk, research and handle files.
- Only OpenRouter has been used for real. The other AIs and the ChatGPT sign-in pass tests against pretend copies.
- Building projects has only been used with Claude Code on Windows. The Telegram chat is new and hasn't been used for real yet.
- It can't control windows that run as administrator, and some games and apps are slow for it.

Apps for phones come after that. [The plan for every device](docs/ROADMAP.md)

## Help out

Trying it and telling us what broke is the most useful thing you can do right now. [Tell us what happened](https://github.com/zen-ai-frontier/zenglide/issues/new/choose). If you write code, start with [CONTRIBUTING.md](CONTRIBUTING.md). If you like the idea, a star helps other people find it.

---

MIT licence. Parts come from Freefall, copyright (c) 2026 Freefall contributors. See [LICENSE](LICENSE). Zenglide is an independent project and isn't made or endorsed by OpenAI, Anthropic, OpenRouter, Microsoft, Amazon, Talabat, Telegram or the other companies named here.
