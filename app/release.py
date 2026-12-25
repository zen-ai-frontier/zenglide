"""Collects a clean copy for publishing: only what Zenglide needs, checked for keys and personal paths. Uploads nothing."""
from pathlib import Path
import re
import shutil
import sys

here = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
if out.exists() and any(out.iterdir()):
    raise SystemExit(f"{out} is not empty")
out.mkdir(parents=True,exist_ok=True)
(out/"app").mkdir()
for file in here.glob("*.py"):
    shutil.copyfile(file,out/"app"/file.name)       # In a folder of their own, so the page starts with the README.
for place in ("mac","linux","unix"):               # what is different on those systems
    shutil.copytree(here/place,out/"app"/place,ignore=shutil.ignore_patterns("__pycache__"))
for file in [here/n for n in ("README.md","PRIVACY.md","SECURITY.md","CONTRIBUTING.md","CODE_OF_CONDUCT.md","LICENSE")]:
    shutil.copyfile(file,out/file.name)
shutil.copytree(here/"docs",out/"docs")
shutil.copytree(here/".github",out/".github")
(out/".gitignore").write_text("dist/\n__pycache__/\n*.pyc\n.env\n*.log\n",encoding="utf-8")
bad = re.compile(r"sk-or-[\w-]{8,}|sk-[A-Za-z0-9]{20,}|[A-Z]:\\+Users\\+\w+|/Users/\w+|[\w.]+@(?:gmail|outlook|hotmail)\.\w+",re.I)
found = [(str(f.relative_to(out)),m[0][:12]+"…") for f in out.rglob("*") if f.suffix in (".py",".md","",".txt",".yml",".svg") and f.is_file()
         for m in bad.finditer(f.read_text(encoding="utf-8",errors="ignore"))]
# Names that must never leave this PC. The list itself is never copied.
mine = here/"private-words.txt"
secret = re.compile("|".join(x for x in mine.read_text(encoding="utf-8").split("\n") if x.strip()),re.I) if mine.exists() else None
if secret and (hits := [str(f.relative_to(out)) for f in out.rglob("*") if f.is_file() and (secret.search(f.name) or f.suffix in (".py",".md","",".txt",".yml",".svg",".html",".js",".css") and secret.search(f.read_text(encoding="utf-8",errors="ignore")))]):
    shutil.rmtree(out)
    raise SystemExit(f"Stopped. Private words in: {hits}")
print(f"{sum(f.is_file() for f in out.rglob('*'))} files in {out}")
print("Look at these before publishing:",found) if found else print("No keys, e-mail addresses or personal paths found.")
