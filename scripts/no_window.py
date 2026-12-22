# Generated from Vault Architect: the next release overwrites changes made here.
"""Import once and every child process started from this process gets no console window on Windows.

The app runs windowless (pythonw, or the .exe), and a windowless program that starts a console program (git, powershell,
schtasks, python) gives that child a console window of its own for a moment. Every subprocess call ends in Popen, so the flag
goes there, once, for all callers. Nothing changes on other systems. tests/test_no_window.py checks every caller imports this."""
import os, subprocess

if os.name == "nt" and not getattr(subprocess.Popen, "no_window", False):
    _init = subprocess.Popen.__init__

    def _quiet(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        _init(self, *a, **k)
    subprocess.Popen.__init__ = _quiet
    subprocess.Popen.no_window = True
