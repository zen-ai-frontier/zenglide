# Where this is going

One assistant that knows you on every device. You speak on whichever is nearest, and the work happens on the one that can do it. "On my PC, run the tests and tell me when they pass", said into a phone.

There are no dates here on purpose. This is a small project, and one thing gets finished before the next one starts.

## Now: make Windows solid

- People other than us using it, on other PCs
- A signed download, so Windows stops warning about it
- The other AIs tried with real accounts, not only pretend ones

## Next: split the brain from the hands

Voice, memory, the AI services and the safety rules are the same on every computer. Reading windows, clicking, typing, the bar and the locked key storage are different on each one. Today they're mixed together. Pulling them apart comes before any new device, and it's also the best place to help if you write Python.

## Then: every device

| Device | Can an app control other apps there? | What Zenglide would be |
| --- | --- | --- |
| Windows | Yes | The full app. It exists |
| Mac | Yes, once you allow Accessibility and Screen Recording | The full app |
| Linux | Mostly, it depends on the desktop | The full app, later |
| Android | Not through Google Play, which [forbids it](https://support.google.com/googleplay/android-developer/answer/10964491) for most apps | A remote for your computer |
| iPhone | No | A remote for your computer |

**Phone.** It starts as a web page that you pair with your PC by scanning a code. You talk, watch, approve and stop from there. One page works on both kinds of phone.

**Mac.** The parts that need a Mac version, and what would replace them:

| On Windows (in `app/`) | On a Mac |
| --- | --- |
| UI Automation reads the buttons and text in a window (`uia.py`) | The Accessibility API |
| Sending clicks and keys (`hands.py`) | Quartz events |
| The key locked to your Windows user (`vault.py`) | Keychain |
| The see-through bar and the pointer (`panel.py`, `pointer.py`) | A borderless window that floats on top |
| Speech on the PC (`local.py`, `lips.py`) | The same models |
| The sign next to the clock (`tray.py`) | The menu bar |

We ran a first check on one of GitHub's Macs (macOS 26, Intel, 24 December 2026). It's a small experiment, not a Mac version:

- It could see the buttons in TextEdit, take a picture of the screen, move the pointer, use Keychain and show a clear floating bar.
- 24 of the 48 code files already load there. The other 24 stop at something only Windows has. Loading isn't the same as working.
- Reading TextEdit took over two minutes, which is far too slow. Whether that was the borrowed machine or our simple test, we don't know yet.
- Typing isn't proven. The test found no text box to check.

It needs testing on real Macs, and Apple's developer membership (99 dollars a year) so that it opens without a warning. If you have a Mac and want to help, [say so in an issue](https://github.com/zen-ai-frontier/zenglide/issues/new/choose).

## For people who build things with AI

If you use several coding tools, you probably jump between them to see which one is waiting for you. Zenglide could watch them all, speak up when one finishes or gets stuck, and explain an error in plain words. This comes after the phone page.
