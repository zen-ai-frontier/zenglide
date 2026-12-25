# Where this is going

One assistant that knows you on every device. You speak on whichever is nearest, and the work happens on the one that can do it. "On my PC, run the tests and tell me when they pass", said into a phone.

There are no dates here on purpose. This is a small project, and one thing gets finished before the next one starts.

## Now: make Windows solid

- People other than us using it, on other PCs
- A signed download, so Windows stops warning about it
- The other AIs tried with real accounts, not only pretend ones

## Next: every device

| Device | Can an app control other apps there? | What Zenglide would be |
| --- | --- | --- |
| Windows | Yes | The full app. It exists |
| Mac | Yes, once you allow Accessibility and Screen Recording | The full app. First version |
| Linux | Mostly, it depends on the desktop | The full app. First version, for X11 |
| Android | Not through Google Play, which [forbids it](https://support.google.com/googleplay/android-developer/answer/10964491) for most apps | A remote for your computer |
| iPhone | No | A remote for your computer |

**Phone.** It starts as a web page that you pair with your PC by scanning a code. You talk, watch, approve and stop from there. One page works on both kinds of phone.

**Mac and Linux.** The first versions exist. What was written for each:

| On Windows (in `app/`) | On a Mac (`app/mac/`) | On Linux (`app/linux/`) |
| --- | --- | --- |
| UI Automation reads a window (`uia.py`) | The Accessibility API | AT-SPI |
| Clicks and keys (`hands.py`) | Quartz events | X11 |
| The key locked to your user (`vault.py`) | Keychain | Your keyring |
| The see-through bar and pointer (`layers.py`) | Core Animation | X11 |
| The sign next to the clock (`tray.py`) | The menu bar | The tray, where the desktop has one |

On GitHub's machines (macOS 15, Ubuntu 24.04) both can read, click and type in real apps, use a browser, open files, record, speak and lock away a key. Still unknown: how they do on people's own computers, with their screens, microphones, languages and apps. If you have one, [tell us what happened](https://github.com/zen-ai-frontier/zenglide/issues/new/choose).

- **Mac:** it opens with a warning until Zenglide is signed, which needs Apple's developer membership (99 dollars a year). After an update your Mac may ask for its permissions again.
- **Linux:** working in your apps needs X11. Wayland keeps apps from controlling each other, and its own way of allowing that differs per desktop. Chrome and its relatives have to be opened by Zenglide, or it sees them only as pictures.

## For people who build things with AI

If you use several coding tools, you probably jump between them to see which one is waiting for you. Zenglide could watch them all, speak up when one finishes or gets stuck, and explain an error in plain words. This comes after the phone page.
