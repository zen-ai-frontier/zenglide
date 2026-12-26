"""Imported first by every test, so none of them can read or change the real settings in your user folder."""
import atexit
import os
import shutil
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="zenglide-test-")
os.environ["USERPROFILE"] = os.environ["HOME"] = HOME
os.makedirs(os.path.join(HOME,".zenglide"))
with open(os.path.join(HOME,".zenglide","notes.json"),"w") as f:
    f.write('{"ask":"never"}')      # Without settings it asks first, and nobody is there to say yes. Tests about asking set it themselves.
atexit.register(shutil.rmtree,HOME,True)
if sys.platform=="darwin":
    # There is no Keychain in that empty folder, and a Mac would ask the person about it in a box and wait.
    import ctypes
    ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security").SecKeychainSetUserInteractionAllowed(0)
