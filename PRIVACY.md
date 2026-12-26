# What leaves your PC

Zenglide has no server and collects nothing. It talks to the AI you choose, with your own account: your ChatGPT plan, OpenRouter, Claude, OpenAI, Gemini, Grok, DeepSeek or your own server. That company's own privacy terms apply. OpenRouter passes requests to the model used. With OpenRouter, planning, seeing and research requests ask for providers that do not collect data. Voice clips do not carry that setting, so your OpenRouter privacy settings decide.

**Sent while a request runs**
- What you said or typed.
- The names and text of controls in the window being used, and the titles of your open windows.
- Pictures of that window when text is not enough. The whole screen or taskbar only when the task needs it.
- For jobs across many tabs, files or list lines: their titles or names, and the start of each page when the AI has to judge what is inside. When you name the word to look for, the search happens on your PC and only the result is sent.
- What you asked it to remember, and the last few things said in this session.
- While **Remember our conversations** is on: what you said about yourself, and the few earlier requests and answers that fit the new one. They are picked on your PC.
- For a check-up of the PC: free space, names of running and startup programs, and the names and places of your biggest files.
- Research questions, and the text of web pages and files a request needs read.

**Sent while the microphone is on**
- Nothing you say as sound, if you chose **Free, on this PC** in Settings, Voice. It is turned into words here, and only the words go to your AI. If that ever fails it says so, and does not send the sound anywhere instead.
- Otherwise, every phrase it hears, as a short recording. That includes other people and a video in the room. Silence and plain noise are filtered out on your PC. It is off until you turn it on, hiding Zenglide turns it off, and nothing is sent while Windows is locked.

**While it waits to be called**
- Off until you pick it in Settings, Wake it by voice or clap. Then the microphone stays on, also while Zenglide is hidden, and listens for "Hey Zen" or two claps. That happens on your PC. Nothing is sent, and no sound is kept.
- Once called, the microphone works as described above, from the words right behind the name. It turns off again after about 12 quiet seconds.
- It does not listen while Windows is locked. Anybody in the room can call it, unless you chose **Only me**.

**If you choose to be the only one it listens to** (Settings, Voice, Who it listens to)
- You read three lines. Zenglide keeps a list of numbers that describes your voice, in `myvoice.bin` in its folder, locked to your Windows user. It is not a recording, and it never leaves your PC.
- Other voices are compared on your PC. With online listening, what they say may still be turned into words by the service first, and is then dropped.
- It is a convenience, not a lock: a similar voice or a recording of you can pass. "Forget my voice" deletes it.

**When the Claude or ChatGPT app uses Zenglide**
- Off until you switch it on, and you are asked before an app is let in. Then the text of the windows it works in, the titles of your open windows and pictures when it asks for them go to that app, and so to its maker, under your account there. Private apps stay out of it.
- The app reaches Zenglide through an address that only this PC can use, with a key that is new every time Zenglide opens.
- Switching it on adds one entry to that app's own settings file. A copy of the file from before stays beside it, ending in `.before-zenglide`. Switching it off takes the entry out.

**When you ask it to give a job to another AI**
- What you asked for goes to that app or website, under your account there, and its answer goes to your own AI to be checked.

**When you give it a project to build**
- What you asked for, and the files in that project's folder, go to the program that builds it: your own Claude Code or Codex, signed in by you, under your account with Anthropic or OpenAI. Zenglide never sees that sign-in.
- What it reports, the names of the files it made and parts of them go to your AI, which checks the work.

**If you connect your phone**
- Off until you set it up. Messages then go through Telegram, to a bot that only you own. Telegram can read what passes through a bot, so keep passwords out of it.
- Only the chat that sent the number shown on your screen can talk to your computer. Everybody else is ignored.
- A picture of your screen or a file is sent there only when you ask for it. A voice message is turned into words the same way as your microphone, then goes on like any other request.

**Not sent**
- Windows and tabs of apps or sites you called private. This goes by the name in the window title, so a site that does not show its name there is not recognised.
- What is in password boxes.
- The inside of files whose names suggest passwords or keys. This goes by the name only, so other private files are not recognised. If such a file is already open in the window you ask about, its text is sent like any other.

**Direct connections**
- Pages it is asked to read are fetched straight from that site, without cookies. Addresses on your PC or home network are refused.
- A site that turns that away is opened in your own browser and read there, so it sees your normal visit, with your sign-in if you have one. Checks that you are a person are always left to you.
- When you ask it to research something, it searches Google in your own browser, opens the best few results there and reads them. Google and those sites see a normal visit, and what the pages say goes to your AI for the answer. Turn that off in Settings, More, Do research in my browser. Then, and when no page can be read, it is looked up in the background instead.
- Choosing **Free, on this PC** fetches the speech model once from huggingface.co, 672 MB. The natural voices that run on your PC are fetched from there too, 145 MB, when you ask for them. That site sees an ordinary download and nothing about you.
- Once a day it asks GitHub for the number of the newest version. Turn it off in Settings, Check for updates. When you tell it to update, it downloads the new version from there and compares it with the checksum on the same page.
- When an answer is read out loud in a natural voice, its text goes to the voice service of OpenRouter, OpenAI, Gemini or Grok. Pick one of the voices marked **on this PC**, the **Windows voice**, or **Never** in Settings, Voice, to keep that on your PC.
- The date and time go along with each request, so "tomorrow" and "in an hour" can be worked out.
- If your AI can't turn speech into words or search the web, that part goes to another service only if you added a key for it.
- Signing in opens OpenRouter or OpenAI in your browser. It answers to an address that only your own PC can reach, open only during sign-in.

**Kept on your PC**
- Your keys, in Windows Credential Manager. Each one is only ever sent to the company it belongs to. Settings, Your AI, Sign out deletes the one in use. You can also delete a key on its maker's site.
- Your ChatGPT sign-in, in `chatgpt.bin` in `%USERPROFILE%\.zenglide`, encrypted by Windows for your user. It goes only to OpenAI. Signing out tells OpenAI to end it.
- The microphone test in setup stays on your PC.
- The speech model and the natural voices, in the `ears` folder there, if you chose them. Settings, Voice, It hears you, removes it again.
- A short list of errors, `%USERPROFILE%\.zenglide\errors.txt`, with places in the code and never words or screen text.
- What you asked it to remember, your private apps and your settings, in `notes.json` in the same folder. Say "forget everything" to clear what it remembers, earlier conversations too.
- Which apps and sites you open by name and how often, in `habits.json` there, so that "my email" means yours. A short version of it (such as "mail is Gmail") goes to your AI with a request. See it, delete any of it or turn it off in Settings, More, What it remembers.
- Your reminders, in `reminders.json` there, until they have rung.
- When you name an account, it looks up the names and addresses of the people set up in Chrome, Edge or Brave on your PC, to open the right one. It never reads sign-ins or passwords.
- What each part cost per day, in `spend.json` there. Amounts only.
- Earlier conversations, in `past.bin` there: the last 400 requests in short, how they were done, and up to 60 things you said about yourself. Windows locks the file to your user. Requests that seem to hold a password, a code or a long number are left out, and so are private apps, but this goes by the wording and can miss one. Read it, delete it or switch it off in Settings, More, What it remembers.
- Your projects, in `projects.bin` there: what you asked for, the reports and where the folders are. Windows locks the file to your user. What the builder needed for each is in the `projects` folder.
- When a project works in a folder you already had, a copy of that folder from before, in the `before` folder. The last five are kept.
- The link with your phone, in `phone.bin` there, and the bot's token in Windows Credential Manager. Settings, Phone, Disconnect deletes both.
- The sound of a few short words like "Sure", in `voice.bin` there, so they can be said at once.
- The History window itself starts empty each time.

Settings, Safety and privacy can remove all of this at once. What a project made stays, because it's yours.

Close private windows before asking for something.
