"""Rebuild brain.html and city.html from the Markdown in notes/. Usage: python3 build.py"""
import json, pathlib, re
root = pathlib.Path(__file__).parent
notes = []
for p in sorted((root / "notes").rglob("*.md")):
    text = re.sub(r"\A---\n.*?\n---\n", "", p.read_text(encoding="utf-8"), flags=re.S)
    text = re.sub(r"\A\s*# .*\n", "", text).strip()
    notes.append({"t": p.stem, "g": p.parent.name, "b": text})
data = json.dumps(notes, ensure_ascii=False).replace("</", "<\\/")
for template, output in (("template.html", "brain.html"), ("city-template.html", "city.html")):
    page = (root / "app" / template).read_text(encoding="utf-8").replace("/*NOTES*/[]", data)
    (root / output).write_text(page, encoding="utf-8")
    print(len(notes), "notes written to", output)
