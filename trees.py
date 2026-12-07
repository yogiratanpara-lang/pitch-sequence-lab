"""Optional LightGBM model and native TreeSHAP logit contributions."""


def fit(training, validation, history, minimum):
    import lightgbm as lgb
    import numpy as np
    from lab import LABELS, picks
    from data import evidence_id

    predictors = ["pitcher","hand","throws","balls","strikes","previous"]
    rows = training
    categories = [{item:j for j,item in enumerate(sorted(
        {p[key] if p[key] is not None else "None" for p in rows},key=str))} for key in predictors]
    classes = sorted({p["kind"] for p in rows})
    class_id = {kind:i for i,kind in enumerate(classes)}

    def matrix(pitches):
        return np.array([[categories[i].get(p[key] if p[key] is not None else "None",-1)
                          for i,key in enumerate(predictors)] for p in pitches],dtype=float)

    tx=matrix(rows)
    y=[class_id[r["kind"]] for r in rows]
    known=[p for p in validation if p["kind"] in class_id]
    train=lgb.Dataset(tx,label=y,categorical_feature=[0,1,2,5])
    valid=lgb.Dataset(matrix(known),label=[class_id[p["kind"]] for p in known],reference=train)
    model=lgb.train(dict(objective="multiclass",num_class=len(classes),learning_rate=.06,
                         num_leaves=23,min_data_in_leaf=30,verbosity=-1,seed=71,
                         num_threads=2,force_col_wise=True),train,num_boost_round=180,
                    valid_sets=[valid],callbacks=[lgb.early_stopping(20,verbose=False)])

    def predict(pitches):
        return [{k:.98*(float(row[class_id[k]]) if k in class_id else 0.0)
                    + .02*prior[k] for k in LABELS}
                for pitch,row in zip(pitches,model.predict(matrix(pitches),num_threads=2))
                for prior in [history.predict(pitch,minimum)[0]]]

    def explain(pitches, probabilities):
        raw=model.predict(matrix(pitches),pred_contrib=True,num_threads=2)
        width=len(predictors)+1
        result={}
        for pitch,q,row in zip(pitches,probabilities,raw):
            selected=next(kind for kind in sorted(q,key=lambda k:-q[k]) if kind in class_id)
            start=class_id[selected]*width
            terms=row[start:start+width]
            result[evidence_id(pitch)]=dict(kind=selected,bias=float(terms[-1]),
                contributions={key:float(value) for key,value in zip(predictors,terms[:-1])})
        return result
    return predict,explain
