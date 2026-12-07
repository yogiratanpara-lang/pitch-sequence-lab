"""Explicit synthetic fixture for testing chronological behavior."""
import csv
import random
from datetime import date,timedelta
from pathlib import Path

def generate(path):
    rng=random.Random(23)
    fields="game_pk game_date game_type at_bat_number pitch_number pitcher player_name pitch_type balls strikes stand p_throws home_team away_team inning_topbot plate_x plate_z release_speed".split()
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="") as stream:
        out=csv.writer(stream)
        out.writerow(fields)
        for i in range(18):
            for pa in range(1,24):
                hand = "L" if pa%2 else "R"
                last = None
                for seq,(balls,strikes) in enumerate(((0,0),(0,1),(1,1),(1,2)),1):
                    kinds=("FF","SL","CH")
                    weights=(6,3,1) if last in (None,"SL") else (3,5,2)
                    if i==17 and pa>6:
                        weights=(1,2,7)
                    last=rng.choices(kinds,weights)[0]
                    out.writerow([990000+i,(date(2025,4,1)+timedelta(days=4*i)).isoformat(),
                                   "R",pa,seq,900001,"Synthetic Pitcher",last,balls,strikes,hand,"R",
                                   "SIM","TST","Top",round(rng.uniform(-1.4,1.4),2),
                                   round(rng.uniform(1,4.5),2),{"FF":95,"SL":86,"CH":83}[last]])
