"""Build out/label.html, the single file you send to people who label headlines."""
import json

from jinja2 import Environment, FileSystemLoader

from agreement import batch_version
from collect import ROOT


def main():
    batch = json.loads((ROOT / "data" / "batch.json").read_text(encoding="utf-8"))
    version = batch_version()
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    html = env.get_template("label.html").render(
        n=len(batch), version=version, batch=json_for_script(batch))
    (ROOT / "out" / "label.html").write_text(html, encoding="utf-8")
    print(f"out/label.html: {len(batch)} headlines, version {version}")


def json_for_script(obj):
    from markupsafe import Markup
    return Markup(json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c"))


if __name__ == "__main__":
    main()
