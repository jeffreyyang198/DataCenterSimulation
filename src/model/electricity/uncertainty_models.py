"""Phase 4: group-aware split conformal intervals and distribution shift.
All electricity units MWh/year. No test target enters fitting or calibration.
"""
from pathlib import Path
import hashlib, math
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .multivariate_models import splits, fit, predict, metrics
from .nonlinear_models import BASE, WEATHER, design, choose, fit_predict, load_data

CANDIDATES={'gamma_area_age':('gamma_log',BASE),
            'log_area_age':('ols_log',BASE),
            'log_area_age_climate':('ols_log',BASE+WEATHER),
            'boosted_area_age_climate':('boosted_log',BASE+WEATHER)}
ALPHA=.10

def partition(d,seed=42,frac=.30):
    groups=sorted(d.facility_group.unique(),key=lambda g:hashlib.sha256(f'{seed}:{g}'.encode()).hexdigest())
    n=max(9,math.ceil(frac*len(groups)))
    if len(groups)-n<4: raise ValueError('Too few proper training groups')
    cal=d.facility_group.isin(groups[:n]).to_numpy()
    return np.flatnonzero(~cal),np.flatnonzero(cal)

def point_predictions(kind,cols,train,test):
    x=design(train,cols); z=design(test,cols);y=train.grid_mwh.to_numpy(float)
    if kind=='ols_log':
        p=fit(x,np.log(y));smear=np.mean(np.exp(np.log(y)-predict(p,x)))
        v=np.exp(predict(p,z))*smear;param='OLS + smearing'
    else:
        param=choose(kind,x,y,train.reset_index(drop=True))
        v=fit_predict(kind,param,x,y,z)
    if not (np.isfinite(v)&(v>0)).all(): raise ValueError('Invalid point prediction')
    return v,str(param)

def conformal_quantile(scores,alpha=ALPHA):
    scores=np.asarray(scores,float)
    if not (0<alpha<1) or not len(scores) or not np.isfinite(scores).all(): raise ValueError('Invalid scores')
    k=math.ceil((len(scores)+1)*(1-alpha))
    return np.sort(scores)[k-1] if k<=len(scores) else np.inf

def outer(d,mode):
    if mode=='grouped_5fold':return splits(d)
    if mode=='region_holdout':return [(np.flatnonzero(d.source.ne(s)),np.flatnonzero(d.source.eq(s))) for s in sorted(d.source.unique())]
    raise ValueError(mode)

def evaluate_intervals(d,alpha=ALPHA):
    frames=[]
    with threadpool_limits(limits=1):
        for mode in ['grouped_5fold','region_holdout']:
            for fold,(tr,te) in enumerate(outer(d,mode)):
                train=d.iloc[tr].reset_index(drop=True); test=d.iloc[te].reset_index(drop=True)
                a,b=partition(train,seed=420+fold)
                proper=train.iloc[a].reset_index(drop=True);cal=train.iloc[b].reset_index(drop=True)
                groups=[set(z.facility_group) for z in [proper,cal,test]]
                assert all(not groups[i]&groups[j] for i,j in [(0,1),(0,2),(1,2)])
                for name,(kind,cols) in CANDIDATES.items():
                    both=pd.concat([cal,test],ignore_index=True)
                    pred,param=point_predictions(kind,cols,proper,both)
                    scores=np.abs(np.log(cal.grid_mwh.to_numpy()/pred[:len(cal)]))
                    s=pd.Series(scores).groupby(cal.facility_group).max()
                    q=conformal_quantile(s,alpha)
                    if not np.isfinite(q):raise ValueError('Insufficient calibration groups for finite interval')
                    p=pred[len(cal):]; out=test[['source','property_id','facility_group','year','grid_mwh']].copy().rename(columns={'grid_mwh':'observed_mwh'})
                    out=out.assign(model=name,validation=mode,fold=fold,predicted_mwh=p,lower_mwh=p*np.exp(-q),upper_mwh=p*np.exp(q),q=q,proper_groups=len(groups[0]),calibration_groups=len(groups[1]),parameter=param)
                    frames.append(out)
    p=pd.concat(frames,ignore_index=True)
    p['covered']=(p.observed_mwh>=p.lower_mwh)&(p.observed_mwh<=p.upper_mwh)
    p['width_mwh']=p.upper_mwh-p.lower_mwh
    return p

def summarize(p):
    rows=[]
    for (v,m),g in p.groupby(['validation','model']):
        gs=g.groupby('facility_group').covered.all()
        y=g.observed_mwh.to_numpy();e=g.predicted_mwh.to_numpy()-y
        rows.append(dict(validation=v,model=m,n=len(g),groups=len(gs),mae_mwh=np.mean(abs(e)),rmse_mwh=np.sqrt(np.mean(e**2)),r2=1-(e@e)/np.sum((y-y.mean())**2),row_coverage=g.covered.mean(),group_coverage=gs.mean(),median_width_mwh=g.width_mwh.median(),median_multiplier=np.exp(g.q).median()))
    return pd.DataFrame(rows)

def bootstrap_coverage(p,B=2000,seed=42):
    """Descriptive bootstrap of fixed out-of-fold group coverage, not a full refit."""
    rng=np.random.default_rng(seed);rows=[]
    for (v,m),g in p.groupby(['validation','model']):
        vals=g.groupby('facility_group').covered.all().to_numpy(float)
        boot=rng.choice(vals,(B,len(vals)),replace=True).mean(axis=1)
        rows.append(dict(validation=v,model=m,group_coverage=vals.mean(),bootstrap_p025=np.quantile(boot,.025),bootstrap_p975=np.quantile(boot,.975)))
    return pd.DataFrame(rows)

def shift(d):
    cols=['gross_sqft','building_age','cdd65_f_days','hdd65_f_days','grid_mwh','electricity_intensity_kwh_sqft']
    summary=d.groupby('source')[cols].agg(['count','median','mean','std','min','max'])
    summary.columns=['_'.join(x) for x in summary.columns]
    rows=[]
    for source,test in d.groupby('source'):
        train=d[d.source.ne(source)]
        for c in cols[:4]:
            s=test[c].dropna();t=train[c].dropna()
            pooled=np.sqrt((s.var()+t.var())/2)
            rows.append(dict(test_region=source,feature=c,n=len(s),outside_training_range=((s<t.min())|(s>t.max())).mean(),standardized_mean_difference=(s.mean()-t.mean())/pooled if pooled>0 else np.nan))
    return summary.reset_index(),pd.DataFrame(rows)

def run(root='.'):
    root=Path(root);d=load_data(root,True)
    p=evaluate_intervals(d);m=summarize(p);b=bootstrap_coverage(p)
    s,t=shift(d);out=root/'outputs';out.mkdir(exist_ok=True)
    for name,frame in [('conformal_predictions',p),('conformal_metrics',m),('coverage_bootstrap',b),('regional_feature_summary',s),('regional_extrapolation',t)]:
        frame.to_csv(out/f'{name}.csv',index=False)
    return d,p,m,b,s,t
