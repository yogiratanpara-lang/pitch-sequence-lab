"""Build the distributable synthetic replay and attach real aggregate results."""
import csv
import json
import tempfile
from pathlib import Path

from data import ingest, load
from lab import ROOT, build
from small_sample import generate


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        pitches = folder / "synthetic.csv"
        generate(pitches)
        with pitches.open() as stream:
            rows = list(csv.reader(stream))
        with pitches.open("a", newline="") as stream:
            writer = csv.writer(stream)
            for row in rows[1:]:
                row[0] = str(int(row[0]) + 100)
                row[5] = "900002"
                row[6] = "Mason, Eli · simulated"
                row[7] = {"FF":"SI", "SL":"FC", "CH":"FS"}[row[7]]
                row[11] = "VAL"
                writer.writerow(row)
        db = folder / "pitches.sqlite"
        ingest([pitches], db)
        data, provenance = load(db)
        result = build(data, provenance, "2025-04-25", "2025-05-20", "sequence", "Synthetic fixture")
        result["realReport"] = json.loads((ROOT / "benchmark.json").read_text())
        target = ROOT / "public-build"
        target.mkdir(exist_ok=True)
        payload = json.dumps(result, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
        html = (ROOT/"site/index.html").read_text().replace("__STYLE__", (ROOT/"site/style.css").read_text())
        html = html.replace("__SCRIPT__", (ROOT/"site/app.js").read_text()).replace("__DATA__", payload)
        (target/"index.html").write_text(html)
        (target/"hero.jpg").write_bytes((ROOT/"site/hero.jpg").read_bytes())


if __name__ == "__main__":
    main()
