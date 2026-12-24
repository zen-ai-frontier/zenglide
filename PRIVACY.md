# What leaves your PC

Zenglide has no server and collects nothing. It talks to the AI you choose, with your own account: your ChatGPT plan, OpenRouter, Claude, OpenAI, Gemini, Grok, DeepSeek or your own server. That company's own privacy terms apply. OpenRouter passes requests to the model used. With OpenRouter, planning, seeing and research requests ask for providers that do not collect data. Voice clips do not carry that setting, so your OpenRouter privacy settings decide.

**Sent while a request runs**
- What you said or typed.
- The names and text of controls in the window being used, and the titles of your open windows.
- Pictures of that window when text is not enough. The whole screen or taskbar only when the task needs it.
- For jobs across many tabs, files or list lines: their titles or names, and the start of each page when the AI has to judge what is inside. When you name the word to look for, the search happens on your PC and only the result is sent.
- What you asked it to remember, and the last few things said in this session.
- For a check-up of the PC: free space, names of running and startup programs, and the names and places of your biggest files.
- Research questions, and the text of web pages and files a request needs read.

**Sent while the microphone is on**
- Every phrase it hears, as a short recording. That includes other people and a video in the room. Silence and plain noise are filtered out on your PC. It is off until you turn it on, hiding Zenglide turns it off, and nothing is sent while Windows is locked.

**When the Claude or ChatGPT app uses Zenglide**
- Off until you switch it on, and you are asked before an app is let in. Then the text of the windows it works in, the titles of your open windows and pictures when it asks for them go to that app, and so to its maker, under your account there. Private apps stay out of it.
- The app reaches Zenglide through an address that only this PC can use, with a key that is new every time Zenglide opens.
- Switching it on adds one entry to that app's own settings file. A copy of the file from before stays beside it, ending in `.before-zenglide`. Switching it off takes the entry out.

**Not sent**
- Windows and tabs of apps or sites you called private. This goes by the name in the window title, so a site that does not show its name there is not recognised.
- What is in password boxes.
- The inside of files whose names suggest passwords or keys. This goes by the name only, so other private files are not recognised. If such a file is already open in the window you ask about, its text is sent like any other.

**Direct connections**
- Pages it is asked to read are fetched straight from that site, without cookies. Addresses on your PC or home network are refused.
- A site that turns that away is opened in your own browser and read there, so it sees your normal visit, with your sign-in if you have one. Checks that you are a person are always left to you.
- When you ask it to research something, it searches Google in your own browser and opens the best few results there for a moment, so Google and those sites see a normal visit. Turn that off in Settings, More, Show research in the browser.
- Once a day it asks GitHub for the number of the newest version. Turn it off in Settings, Check for updates.
- When an answer is read out loud in a natural voice, its text goes to the voice service through OpenRouter or OpenAI. Pick **Windows voice** or **Never** in Settings, Voice, to keep that on your PC.
- The date and time go along with each request, so "tomorrow" and "in an hour" can be worked out.
- If your AI can't turn speech into words or search the web, that part goes to another service only if you added a key for it.
- Signing in opens OpenRouter or OpenAI in your browser. It answers to an address that only your own PC can reach, open only during sign-in.

**Kept on your PC**
- Your keys, in Windows Credential Manager. Each one is only ever sent to the company it belongs to. Settings, Your AI, Sign out deletes the one in use. You can also delete a key on its maker's site.
- Your ChatGPT sign-in, in `chatgpt.bin` in `%USERPROFILE%\.zenglide`, encrypted by Windows for your user. It goes only to OpenAI. Signing out tells OpenAI to end it.
- The microphone test in setup stays on your PC.
- A short list of errors, `%USERPROFILE%\.zenglide\errors.txt`, with places in the code and never words or screen text.
- What you asked it to remember, your private apps and your settings, in `notes.json` in the same folder. Say "forget everything" to clear what it remembers.
- Which apps and sites you open by name and how often, in `habits.json` there, so that "my email" means yours. A short version of it (such as "mail is Gmail") goes to your AI with a request. See it, delete any of it or turn it off in Settings, More, What it remembers.
- What each part cost per day, in `spend.json` there. Amounts only.
- History stays in memory and is gone when Zenglide closes.

Settings, Safety and privacy can remove all of this at once.

Close private windows before asking for something.
