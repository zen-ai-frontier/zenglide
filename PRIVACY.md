# What leaves your PC

Zenglide has no server and collects nothing. It talks to OpenRouter with your own account, and OpenRouter passes requests to the model used. Planning, seeing and research requests ask for providers that do not collect data. Voice clips do not carry that setting, so your OpenRouter privacy settings decide.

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

**Not sent**
- Windows and tabs of apps or sites you called private. This goes by the name in the window title, so a site that does not show its name there is not recognised.
- What is in password boxes.
- The inside of files whose names suggest passwords or keys. This goes by the name only, so other private files are not recognised. If such a file is already open in the window you ask about, its text is sent like any other.

**Direct connections**
- Pages it is asked to read are fetched straight from that site, without cookies. Addresses on your PC or home network are refused.
- Signing in opens OpenRouter in your browser. It answers to an address that only your own PC can reach, open only during sign-in.

**Kept on your PC**
- Your OpenRouter key, in Windows Credential Manager. Account, Sign out deletes it there. You can also delete the key itself at openrouter.ai/keys.
- A short list of errors, `%USERPROFILE%\.zenglide\errors.txt`, with places in the code and never words or screen text.
- What you asked it to remember, your private apps and whether it reads aloud, in `notes.json` in the same folder. Say "forget everything" to clear what it remembers.
- What each part cost per day, in `spend.json` there. Amounts only.
- History stays in memory and is gone when Zenglide closes.

Close private windows before asking for something.
