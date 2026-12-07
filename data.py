"""Normalize Baseball Savant CSV exports into a local SQLite database."""
import csv
import hashlib
import json
import math
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

REQUIRED = set("game_pk game_date game_type at_bat_number pitch_number pitcher player_name pitch_type balls strikes stand p_throws home_team away_team inning_topbot".split())
OPTIONAL = ("plate_x", "plate_z", "release_speed", "release_pos_x", "release_pos_z")
SCHEMA = """
CREATE TABLE pitch (
 game INTEGER, pa INTEGER, seq INTEGER, day TEXT, pitcher INTEGER, name TEXT,
 kind TEXT, balls INTEGER, strikes INTEGER, hand TEXT, throws TEXT, home TEXT,
 away TEXT, half TEXT, x REAL, z REAL, speed REAL, release_x REAL, release_z REAL,
 PRIMARY KEY(game,pa,seq)
);
CREATE INDEX scouting_history ON pitch(pitcher,day,balls,strikes,hand);
CREATE TABLE provenance (report TEXT NOT NULL);
"""
QUERY = """
SELECT *, CASE WHEN previous_seq = seq - 1 THEN previous_kind END AS previous
FROM (
 SELECT *,
 LAG(seq) OVER w AS previous_seq, LAG(kind) OVER w AS previous_kind
 FROM pitch WINDOW w AS (PARTITION BY game,pa,pitcher ORDER BY seq)
)
ORDER BY day,game,pa,seq
"""


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def transform(row):
    if row["game_type"] != "R":
        return "non_regular", None
    keys = tuple(int(row[k]) for k in ("game_pk","at_bat_number","pitch_number"))
    if min(keys) < 1:
        raise ValueError("invalid pitch identifier")
    kind = (row["pitch_type"] or "").strip().upper() or None
    if kind in ("UN", "PO") or (kind and not (kind.isascii() and kind.isalpha() and len(kind)<=3)):
        kind = None
    balls, strikes = int(row["balls"]), int(row["strikes"])
    hand, throws = row["stand"], row["p_throws"]
    pitcher = int(row["pitcher"])
    if not (0 <= balls <= 3 and 0 <= strikes <= 2 and hand in ("L","R") and throws in ("L","R") and pitcher > 0):
        raise ValueError("invalid pre-pitch context")
    return None, (*keys,date.fromisoformat(row["game_date"]).isoformat(),
                  pitcher,row["player_name"],kind,balls,strikes,hand,throws,
                  row["home_team"],row["away_team"],row["inning_topbot"],
                  *(number(row.get(k)) for k in OPTIONAL))


def ingest(files, target):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".building")
    with sqlite3.connect(":memory:") as db:
        db.executescript(SCHEMA)
        exclusions, missing, files_report, rows = Counter(), Counter(), [], {}
        for file in files:
            raw = Path(file).read_bytes()
            with Path(file).open(encoding="utf-8-sig",newline="") as stream:
                reader = csv.DictReader(stream)
                absent = REQUIRED - set(reader.fieldnames or [])
                if absent:
                    raise ValueError(f"{file.name}: missing columns {sorted(absent)}")
                size = 0
                for row in reader:
                    size += 1
                    try:
                        reason, pitch = transform(row)
                    except (TypeError, ValueError):
                        exclusions["invalid_context"] += 1
                        continue
                    if reason:
                        exclusions[reason] += 1
                        continue
                    key = pitch[:3]
                    if key in rows:
                        exclusions["duplicates"] += 1
                        if rows[key] != pitch:
                            raise ValueError(f"conflicting duplicate: {key}")
                        continue
                    rows[key] = pitch
                files_report.append(dict(name=Path(file).name,sha256=hashlib.sha256(raw).hexdigest(),rows=size))
        if not any(row[6] for row in rows.values()):
            raise ValueError("No labeled regular-season pitches")
        for row in rows.values():
            missing.update(k for k,v in zip(OPTIONAL,row[14:]) if v is None)
            exclusions["unclassified_retained_for_order"] += int(row[6] is None)
        db.executemany("INSERT INTO pitch VALUES (" + ",".join("?"*19) + ")", rows.values())
        counts = db.execute("SELECT COUNT(*), COUNT(kind), COUNT(DISTINCT game), MIN(day), MAX(day) FROM pitch").fetchone()
        report = dict(files=files_report, rows=counts[0], eligible=counts[1], games=counts[2],
                      dates=list(counts[3:]), exclusions=dict(exclusions),
                      missing={k:{"n":missing[k],"rate":missing[k]/counts[0]} for k in OPTIONAL})
        db.execute("INSERT INTO provenance VALUES (?)",(json.dumps(report),))
        db.commit()
        with sqlite3.connect(temp) as output:
            db.backup(output)
    temp.replace(target)
    return report


def load(target):
    if not Path(target).is_file():
        raise ValueError("Import Statcast CSV before building")
    with sqlite3.connect(target) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(QUERY)], json.loads(db.execute("SELECT report FROM provenance").fetchone()[0])


def evidence_id(pitch):
    return "-".join(str(pitch[k]) for k in ("game","pa","seq"))
