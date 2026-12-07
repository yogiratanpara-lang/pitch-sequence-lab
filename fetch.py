"""Download the specific regular-season pitch slice used in this case study."""
import argparse
import csv
import io
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

PITCHERS = (543037, 605400, 669373)
PARAMETERS = [
    ("all","true"),("hfGT","R|"),("player_type","pitcher"),
    ("game_date_gt","2023-03-30"),("game_date_lt","2025-09-30"),
    *(("pitchers_lookup[]",str(pitcher)) for pitcher in PITCHERS),
    ("type","details"),
]
URL = "https://baseballsavant.mlb.com/statcast_search/csv?" + urlencode(PARAMETERS)


def download(path):
    with urlopen(URL,timeout=150) as response:
        content=response.read()
    rows=csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    actual=set()
    count=0
    for row in rows:
        actual.add(int(row["pitcher"]))
        count+=1
    if actual!=set(PITCHERS) or not 15000<=count<40000:
        raise ValueError("Unexpected Statcast coverage. Review the downloaded slice.")
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(".part")
    temporary.write_bytes(content)
    temporary.replace(path)
    print(f"Downloaded {count:,} pitches to {path}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    download(parser.parse_args().output)
