"""Reproducible group folds, train-only preprocessing, nested Ridge tuning."""
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[3]/"electricity_prediction"
ALPHAS=[.01,.1,1.,10.,100.,1000.]

def splits(d,k=5):
    # Independent of sklearn versions; deterministic, balance row counts.
    counts=d.facility_group.value_counts().to_dict()
    groups=sorted(counts,key=lambda g:(-counts[g],hashlib.sha256(str(g).encode()).hexdigest()))
    if len(groups)<k: raise ValueError('Too few facility groups')
    loads=[0]*k; assignment={}
    for g in groups:
        f=min(range(k),key=lambda f:(loads[f],f));assignment[g]=f;loads[f]+=counts[g]
    fold=d.facility_group.map(assignment).to_numpy()
    return [(np.flatnonzero(fold!=f),np.flatnonzero(fold==f)) for f in range(k)]

def fit(x,y,alpha=0.):
    x=np.array(x,float);y=np.asarray(y,float)
    if np.any(np.all(~np.isfinite(x),axis=0)): raise ValueError('All-missing training predictor')
    x[~np.isfinite(x)]=np.nan; med=np.nanmedian(x,axis=0)
    x=np.where(np.isfinite(x),x,med);mu=x.mean(0);sd=x.std(0);sd[sd==0]=1
    z=(x-mu)/sd; X=np.column_stack([np.ones(len(z)),z]);
    if alpha:
        # Solve augmented least squares; intercept is not penalized.
        reg=np.diag(np.r_[0.,np.full(x.shape[1],np.sqrt(alpha))]);X=np.vstack([X,reg]);y=np.r_[y,np.zeros(x.shape[1]+1)]
    beta=np.linalg.lstsq(X,y,rcond=None)[0]
    return med,mu,sd,beta

def predict(params,x):
    med,mu,sd,beta=params;x=np.asarray(x,float);x=np.where(np.isfinite(x),x,med)
    return beta[0]+((x-mu)/sd)@beta[1:]

def tune(d,cols):
    y=d.grid_mwh.to_numpy(); x=d[cols].to_numpy(); ss=splits(d,min(4,d.facility_group.nunique())); scores=[]
    for a in ALPHAS:
        errors=[]
        for tr,te in ss: errors.extend((predict(fit(x[tr],y[tr],a),x[te])-y[te])**2)
        scores.append(np.mean(errors))
    return ALPHAS[int(np.argmin(scores))]

def evaluate(d,sets,mode='grouped_5fold'):
    d=d.reset_index(drop=True);y=d.grid_mwh.to_numpy();area=d.gross_sqft.to_numpy(); rows=[]
    if mode=='grouped_5fold': ss=splits(d)
    else: ss=[(np.flatnonzero(d.source.ne(s)),np.flatnonzero(d.source.eq(s))) for s in sorted(d.source.unique())]
    for f,(tr,te) in enumerate(ss):
        assert not set(d.facility_group.iloc[tr])&set(d.facility_group.iloc[te])
        predictions={'mean':(np.repeat(y[tr].mean(),len(te)),np.nan),'median_intensity':(np.median(y[tr]/area[tr])*area[te],np.nan),'through_origin':((area[tr]@y[tr])/(area[tr]@area[tr])*area[te],np.nan)}
        for name,cols in sets.items():
            x=d[cols].to_numpy(); alpha=tune(d.iloc[tr].reset_index(drop=True),cols) if name.startswith('ridge') else 0.
            if name.startswith('log_'):
                # log-response model: train-only Duan smearing for mean-scale prediction.
                x=x.copy(); x[:,0]=np.log(x[:,0])
                params=fit(x[tr],np.log(y[tr])); smear=np.mean(np.exp(np.log(y[tr])-predict(params,x[tr])))
                pred=np.exp(predict(params,x[te]))*smear
            else: pred=predict(fit(x[tr],y[tr],alpha),x[te])
            predictions[name]=(pred,alpha)
        for name,(p,a) in predictions.items():
            assert np.isfinite(p).all()
            for i,v in zip(te,p):rows.append(dict(model=name,validation=mode,fold=f,source=d.source.iloc[i],property_id=d.property_id.iloc[i],facility_group=d.facility_group.iloc[i],year=d.year.iloc[i],observed_mwh=y[i],predicted_mwh=v,alpha=a))
    return pd.DataFrame(rows)

def metrics(p):
    out=[]
    for (v,m),g in p.groupby(['validation','model']):
        y=g.observed_mwh.to_numpy();e=g.predicted_mwh.to_numpy()-y
        out.append(dict(validation=v,model=m,n=len(g),facilities=g.facility_group.nunique(),mae_mwh=np.abs(e).mean(),rmse_mwh=np.sqrt(np.mean(e**2)),r2=1-np.sum(e**2)/np.sum((y-y.mean())**2),negative_predictions=int((g.predicted_mwh<0).sum())))
    return pd.DataFrame(out).sort_values(['validation','rmse_mwh'])

def run(root=ROOT):
    root=Path(root);d=pd.read_csv(root/'data/electricity_features.csv',dtype={'property_id':str,'facility_group':str});
    sets={'ols_area':['gross_sqft'],'log_area':['gross_sqft'],'log_area_age':['gross_sqft','building_age'],'log_area_age_fraction':['gross_sqft','building_age','dc_fraction'],'ols_area_age':['gross_sqft','building_age'],'ols_area_age_fraction':['gross_sqft','building_age','dc_fraction'],'ridge_area_age_fraction':['gross_sqft','building_age','dc_fraction'],'ridge_geographic_exploratory':['gross_sqft','building_age','dc_fraction','lat','lon','year']}
    p=pd.concat([evaluate(d,sets,mode) for mode in ['grouped_5fold','region_holdout']],ignore_index=True);m=metrics(p)
    (root/'outputs').mkdir(exist_ok=True);p.to_csv(root/'outputs/multivariate_predictions.csv',index=False);m.to_csv(root/'outputs/multivariate_metrics.csv',index=False)
    folds=p[(p.validation=='grouped_5fold')&(p.model=='ols_area')][['facility_group','fold']].drop_duplicates();folds.to_csv(root/'outputs/fold_assignments_v2.csv',index=False)
    return m,p
if __name__=='__main__':print(run()[0].round(3).to_string(index=False))
