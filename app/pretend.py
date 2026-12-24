"""Imported first by every test, so none of them can read or change the real settings in your user folder."""
import atexit
import os
import shutil
import tempfile

HOME = tempfile.mkdtemp(prefix="zenglide-test-")
os.environ["USERPROFILE"] = os.environ["HOME"] = HOME
atexit.register(shutil.rmtree,HOME,True)
