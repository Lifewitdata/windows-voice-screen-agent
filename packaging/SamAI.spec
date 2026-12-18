# PyInstaller spec: paths are relative to this spec file (packaging/).
import os
from PyInstaller.utils.hooks import collect_submodules
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
hidden = collect_submodules("sam_ai") + ["faster_whisper", "sounddevice", "pyttsx3"]
a = Analysis([os.path.join(SPECPATH, "sam_ai_entry.py")],
             pathex=[os.path.join(ROOT, "src")], hiddenimports=hidden,
             datas=[(os.path.join(ROOT, name), name if name != ".env.example" else ".")
                    for name in ("assets", "notes", ".env.example")
                    if os.path.exists(os.path.join(ROOT, name))])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SamAI", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="SamAI")
