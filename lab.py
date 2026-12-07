"""Build a static, offline scouting replay from a local Statcast database."""
import argparse
import json
import math
import random
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from data import evidence_id, ingest, load

ROOT = Path(__file__).resolve().parent
LABELS = "FF SI FC SL ST SV CU KC CS CH FS FO SC KN EP FA FT IN AB UN".split()
NAMES = dict(zip(LABELS, ["Four-seam","Sinker","Cutter","Slider","Sweeper","Slurve","Curveball",
    "Knuckle curve","Slow curve","Changeup","Splitter","Forkball","Screwball","Knuckleball",
    "Eephus","Fastball","Two-seam","Intentional ball","Automatic ball","Other"]))
LEVELS = ["Training pool","Pitcher","Pitcher + batter hand","Pitcher + hand + count","Same context + previous pitch"]


def split(rows, validation, test):
    if not validation < test:
        raise ValueError("Expected validation cutoff before test cutoff")
    parts = [[],[],[]]
    games = {}
    for row in rows:
        part = int(row["day"] >= validation) + int(row["day"] >= test)
        if row["game"] in games and games[row["game"]] != part:
            raise ValueError("Game spans prediction partitions")
        games[row["game"]] = part
        if row["kind"]:
            parts[part].append({**row,"kind":row["kind"] if row["kind"] in LABELS else "UN"})
    if not all(parts):
        raise ValueError("Each chronological split needs labeled data; set --validation and --test")
    return parts


def keys(p):
    base = (p["pitcher"],)
    hand = (*base,p["hand"])
    count = (*hand,p["balls"],p["strikes"])
    return [(),base,hand,count,(*count,p["previous"] or "None")]


class History:
    def __init__(self, rows):
        self.rows = defaultdict(list)
        self.counts = defaultdict(Counter)
        self.games = defaultdict(set)
        for pitch in rows:
            for group in keys(pitch):
                self.rows[group].append(pitch)
                self.counts[group][pitch["kind"]] += 1
                self.games[group].add(pitch["game"])

    def predict(self, pitch, minimum, depth=3, omitted=None):
        probability = {label:1/len(LABELS) for label in LABELS}
        selected = ()
        support = 0
        outings = 0
        for level, group in enumerate(keys(pitch)[:depth+1]):
            counts = self.counts[group]
            games = self.games[group]
            if omitted in games:
                remaining = [p for p in self.rows[group] if p["game"] != omitted]
                counts = Counter(p["kind"] for p in remaining)
                games = games - {omitted}
            size = sum(counts.values())
            if not level or size >= minimum and len(games) >= 2:
                probability = {k:(counts[k]+12*probability[k])/(size+12) for k in LABELS}
                selected,support,outings,selected_level = group,size,len(games),level
        level = selected_level
        return probability, level, support, outings, selected

    def evidence(self,pitch,minimum,depth=3):
        probs,level,n,outings,group = self.predict(pitch, minimum, depth)
        order = picks(probs)
        local = self.rows[group]
        pitcher_rows = self.rows[(pitch["pitcher"],)]
        recent = list(dict.fromkeys(p["game"] for p in reversed(pitcher_rows)))[:8]
        changes = [dict(game=g,picks=next_picks) for g in recent
                   if set(next_picks := picks(self.predict(pitch,minimum,depth,omitted=g)[0])) != set(order)]
        exact = keys(pitch)[depth]
        return dict(probs=probs,level=LEVELS[level],n=n,outings=outings,
                    exact=len(self.rows[exact]),exactOutings=len(self.games[exact]),removed=len(recent),changes=changes,
                    rows=[dict(id=evidence_id(p),day=p["day"],game=p["game"],kind=p["kind"],hand=p["hand"],
                               count=f"{p['balls']}-{p['strikes']}",previous=p["previous"])
                          for p in reversed(local[-10:])])


def picks(probability):
    return sorted(probability,key=lambda label:(-probability[label], label))[:2]


def score(rows, probabilities):
    return dict(n=len(rows), hits=sum(p["kind"] in picks(q) for p,q in zip(rows,probabilities)),
                loss=mean(-math.log(max(q.get(p["kind"],0),1e-9)) for p,q in zip(rows,probabilities)))


def compare(rows, baseline, model):
    if not rows:
        return None
    clustered = defaultdict(list)
    for p,b,m in zip(rows,baseline,model):
        clustered[p["game"]].append(int(p["kind"] in picks(m))-int(p["kind"] in picks(b)))
    groups = [(sum(v),len(v)) for v in clustered.values()]
    bounds = None
    if len(groups)>=20:
        rng=random.Random(49)
        reps=[]
        for _ in range(1500):
            s=rng.choices(groups,k=len(groups))
            reps.append(sum(x[0] for x in s)/sum(x[1] for x in s))
        reps.sort()
        bounds=[reps[37],reps[1462]]
    return dict(games=len(groups),baseline=score(rows,baseline),model=score(rows,model),coverageDelta95=bounds)


def alert_path(rows, context, limit):
    expected, observed = Counter(), Counter()
    for size, (p,q) in enumerate(zip(rows,context),1):
        expected.update(q)
        observed[p["kind"]] += 1
        distance = sum(abs(observed[k]-expected[k]) for k in LABELS)/(2*size)
        if size >= 20 and distance > limit:
            return dict(n=size, distance=distance, observed=dict(observed), expected=dict(expected),
                        evidence=evidence_id(p))
    return None


def grouped(rows, key):
    result=defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def calibrate_alert(rows, probs):
    games=grouped(list(zip(rows,probs)),lambda x:(x[0]["pitcher"],x[0]["game"]))
    eligible=[list(zip(*pairs)) for pairs in games.values() if len(pairs)>=20]
    if len(eligible)<10:
        return None, len(eligible), None
    for limit in [.12,.16,.20,.24,.28,.32,.36,.42,.50,.60,1.0]:
        fired=sum(alert_path(p,q,limit) is not None for p,q in eligible)
        if fired/len(eligible)<=.10:
            return limit,len(eligible),fired
    raise AssertionError("unreachable alert threshold")


def matchups(rows):
    by_pair = grouped(rows,lambda p:(p["pitcher"],p["home"],p["away"]))
    result=[]
    for entries in by_pair.values():
        current=[]
        for part in grouped(entries, lambda p:p["day"]).values():
            if current and (date.fromisoformat(part[0]["day"])-date.fromisoformat(current[-1]["day"])).days>4:
                result.append(current)
                current=[]
            current.extend(part)
        if current:
            result.append(current)
    return sorted(result,key=lambda pitches:(pitches[0]["day"],pitches[0]["game"],pitches[0]["pitcher"]))


def build(rows, provenance, validation_date, test_date, engine, source):
    training, validation, test = split(rows,validation_date,test_date)
    history = History(training)
    trials = {}
    for minimum in (8,16,32,64):
        q=[history.predict(p,minimum)[0] for p in validation]
        trials[minimum]=score(validation,q)["loss"]
    minimum = min(trials,key=trials.get)
    baseline = lambda p:history.predict(p,minimum)[0]
    b_test=[baseline(p) for p in test]
    if engine=="lightgbm":
        from trees import fit
        predict, explain = fit(training, validation, history, minimum)
        m_test=predict(test)
        explanations=explain(test,m_test)
        model="LightGBM"
    else:
        m_test=[history.predict(p,minimum,4)[0] for p in test]
        explanations={}
        model="Sequence model"
    lookup={evidence_id(p):q for p,q in zip(test,m_test)}
    threshold, validation_groups, validation_alerts = calibrate_alert(validation,[baseline(p) for p in validation])
    cases=[]
    groups=matchups(test)
    for group in groups:
        pitch=group[0]
        contexts={'All':history.evidence(pitch,minimum,depth=1)}
        for item in group:
            key=f"{item['balls']}-{item['strikes']} {item['hand']}"
            if key not in contexts:
                contexts[key]=history.evidence(item,minimum)
        complete=[]
        for item in group:
            eid=evidence_id(item)
            q=lookup[eid]
            complete.append(dict(id=eid,day=item["day"],game=item["game"],pa=item["pa"],seq=item["seq"],
                                 kind=item["kind"],context=f"{item['balls']}-{item['strikes']} {item['hand']}",
                                 previous=item["previous"],x=item["x"],z=item["z"],speed=item["speed"],
                                 rx=item["release_x"],rz=item["release_z"],q=q,
                                 basis=LEVELS[history.predict(item,minimum,4)[1]] if engine!="lightgbm" else None,
                                 explanation=explanations.get(eid)))
        alert=alert_path(group,[baseline(p) for p in group],threshold) if threshold is not None else None
        cases.append(dict(name=pitch["name"],teams=f"{pitch['away']} at {pitch['home']}",
                          start=pitch["day"],end=group[-1]["day"],games=len({p["game"] for p in group}),
                          pitches=complete,contexts=contexts,alert=alert))
    breakdown={}
    for name, idx in grouped(list(enumerate(test)),lambda pair:f"{pair[1]['balls']}-{pair[1]['strikes']} {pair[1]['hand']}").items():
        ids=[i for i,_ in idx]
        if len(ids)>=50:
            breakdown[name]=compare([test[i] for i in ids],[b_test[i] for i in ids],[m_test[i] for i in ids])
    tuned = [history.predict(p,minimum)[1]==3 for p in test]
    specific=[p["kind"] in picks(b) for p,b,has in zip(test,b_test,tuned) if has]
    report=dict(source=source,model=model,provenance=provenance,cutoff=validation_date,minimum=minimum,
                validationTrials=trials,coverage=compare(test,b_test,m_test),breakdown=breakdown,
                specific=dict(n=sum(tuned),hits=sum(specific)),
                shift=dict(threshold=threshold,validationGroups=validation_groups,validationAlerts=validation_alerts,
                           testEligible=sum(len(c["pitches"])>=20 for c in cases),testAlerts=sum(bool(c["alert"]) for c in cases)),
                splits={label:dict(pitches=len(s),games=len({p["game"] for p in s}),start=s[0]["day"],end=s[-1]["day"])
                        for label,s in zip(("Train","Validation","Test"),(training,validation,test))})
    return dict(report=report,cases=cases,names=NAMES)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="command",required=True)
    imp=sub.add_parser("import")
    imp.add_argument("db",type=Path)
    imp.add_argument("csv",nargs="+",type=Path)
    go=sub.add_parser("build")
    go.add_argument("db",type=Path)
    go.add_argument("--output",type=Path,required=True)
    go.add_argument("--validation",default="2024-01-01")
    go.add_argument("--test",default="2025-01-01")
    go.add_argument("--engine",choices=("sequence","lightgbm"),default="sequence")
    go.add_argument("--synthetic",action="store_true")
    args=cli.parse_args()
    if args.command=="import":
        print(json.dumps(ingest(args.csv,args.db),indent=2))
        return
    data,provenance=load(args.db)
    result=build(data,provenance,args.validation,args.test,args.engine,"Synthetic fixture" if args.synthetic else "Baseball Savant · Statcast")
    args.output.mkdir(parents=True,exist_ok=True)
    html=(ROOT/"site/index.html").read_text()
    text=json.dumps(result,ensure_ascii=True,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    html=html.replace("__STYLE__",(ROOT/"site/style.css").read_text()).replace("__SCRIPT__",(ROOT/"site/app.js").read_text()).replace("__DATA__",text)
    (args.output/"index.html").write_text(html)
    (args.output/"benchmark.json").write_text(json.dumps(result["report"],indent=2)+"\n")
    print(json.dumps({k:v for k,v in result["report"].items() if k!="breakdown"},indent=2))


if __name__=="__main__":
    main()
