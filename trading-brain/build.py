"""Rebuild brain.html from the Markdown in notes/. Usage: python3 build.py"""
import json, pathlib, re
root = pathlib.Path(__file__).parent
notes = []
for p in sorted((root / "notes").rglob("*.md")):
    text = re.sub(r"\A---\n.*?\n---\n", "", p.read_text(encoding="utf-8"), flags=re.S)
    text = re.sub(r"\A\s*# .*\n", "", text).strip()
    notes.append({"t": p.stem, "g": p.parent.name, "b": text})
data = json.dumps(notes, ensure_ascii=False).replace("</", "<\\/")
page = (root / "app" / "template.html").read_text(encoding="utf-8").replace("/*NOTES*/[]", data)
(root / "brain.html").write_text(page, encoding="utf-8")
print(len(notes), "notes written to brain.html")
