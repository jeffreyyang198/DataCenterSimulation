"""Phase 3: nonlinear positive-response regressors, nested grouped CV."""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, PolynomialFeatures, SplineTransformer
from sklearn.linear_model import Ridge, GammaRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits
from .multivariate_models import splits, evaluate, metrics
BASE=['gross_sqft','building_age']
WEATHER=['cdd65_f_days','hdd65_f_days']
KEYS=['weather_lat','weather_lon','year']
GRIDS={'poly_log_ridge':[.1,1.,10.,100.], 'additive_spline_log':[(k,a) for k in (3,4) for a in (1.,10.,100.)], 'gamma_log':[.001,.01,.1,1.], 'boosted_log':[(l,m) for l in (3,7) for m in (10,20)]}

def load_data(root='.', climate=True):
    root=Path(root)
    d=pd.read_csv(root/'data/electricity_features.csv',dtype={'facility_group':str,'property_id':str})
    if d.facility_group.isna().any() or d.duplicated(['source','property_id','year']).any(): raise ValueError('Invalid groups or duplicate property-years')
    for col in ['gross_sqft','grid_mwh']:
        if not (np.isfinite(d[col]) & (d[col]>0)).all(): raise ValueError(f'Invalid {col}')
    d['building_age']=pd.to_numeric(d.building_age,errors='coerce')
    d.loc[d.building_age<0,'building_age']=np.nan
    if climate:
        path=root/'data/climate_features.csv'
        if not path.exists(): raise FileNotFoundError('Run 08 first, or explicitly set USE_CLIMATE=False.')
        w=pd.read_csv(path)
        if w.duplicated(KEYS).any(): raise ValueError('Duplicate weather keys')
        d['weather_lat']=d.lat.round(1);d['weather_lon']=d.lon.round(1)
        d=d.merge(w[KEYS+WEATHER],on=KEYS,how='left',validate='many_to_one')
        if not (np.isfinite(d[WEATHER]) & (d[WEATHER]>=0)).all().all(): raise ValueError('Incomplete or invalid climate data; audit 08 first. No weather imputation.')
    return d.reset_index(drop=True)

def design(d,cols):
    x=d[cols].to_numpy(dtype=float,copy=True);x[:,0]=np.log(x[:,0]);x[~np.isfinite(x)]=np.nan
    return x

def make_model(kind,param):
    prep=[SimpleImputer(strategy='median'),StandardScaler()]
    if kind=='poly_log_ridge': return make_pipeline(*prep,PolynomialFeatures(degree=2,include_bias=False),StandardScaler(),Ridge(alpha=param))
    if kind=='additive_spline_log':
        k,a=param
        return make_pipeline(*prep,SplineTransformer(n_knots=k,degree=2,knots='uniform',include_bias=False,extrapolation='constant'),StandardScaler(),Ridge(alpha=a))
    if kind=='gamma_log': return make_pipeline(*prep,GammaRegressor(alpha=param,max_iter=2000,tol=1e-7))
    if kind=='boosted_log':
        l,m=param
        return make_pipeline(*prep,HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=l,min_samples_leaf=m,learning_rate=.05,l2_regularization=1.,early_stopping=False,random_state=42))
    raise ValueError(kind)

def fit_predict(kind,param,xtr,ytr,xte):
    if np.any(np.all(~np.isfinite(xtr),axis=0)): raise ValueError('All-missing training feature')
    model=make_model(kind,param)
    if kind=='gamma_log':
        model.fit(xtr,ytr/1000.);out=model.predict(xte)*1000.
    else:
        logy=np.log(ytr);model.fit(xtr,logy)
        smear=np.mean(np.exp(logy-model.predict(xtr)))
        out=np.exp(model.predict(xte))*smear
    if not (np.isfinite(out)&(out>0)).all(): raise ValueError('Nonpositive or nonfinite prediction')
    return out

def choose(kind,x,y,d):
    inner=splits(d,min(4,d.facility_group.nunique()));losses=[]
    for param in GRIDS[kind]:
        errors=[]
        for tr,te in inner:
            assert not set(d.facility_group.iloc[tr])&set(d.facility_group.iloc[te])
            errors.extend((fit_predict(kind,param,x[tr],y[tr],x[te])-y[te])**2)
        losses.append(np.mean(errors))
    return GRIDS[kind][int(np.argmin(losses))]

def run(root='.',climate=True):
    root=Path(root);d=load_data(root,climate);y=d.grid_mwh.to_numpy(float)
    sets={'ols_area':['gross_sqft'],'log_area_age':BASE,'ridge_area_age':BASE}
    if climate: sets.update({'log_area_age_climate':BASE+WEATHER,'ridge_age_climate':BASE+WEATHER})
    feature_sets={'area_age':BASE}
    if climate: feature_sets['area_age_climate']=BASE+WEATHER
    frames=[];rows=[]
    with threadpool_limits(limits=1):
        for mode in ['grouped_5fold','region_holdout']:
            frames.append(evaluate(d,sets,mode))
            outer=splits(d) if mode=='grouped_5fold' else [(np.flatnonzero(d.source.ne(s)),np.flatnonzero(d.source.eq(s))) for s in sorted(d.source.unique())]
            for fold,(tr,te) in enumerate(outer):
                assert not set(d.facility_group.iloc[tr])&set(d.facility_group.iloc[te])
                for label,cols in feature_sets.items():
                    x=design(d,cols)
                    for kind in GRIDS:
                        param=choose(kind,x[tr],y[tr],d.iloc[tr].reset_index(drop=True))
                        pred=fit_predict(kind,param,x[tr],y[tr],x[te])
                        for i,v in zip(te,pred): rows.append(dict(model=f'{kind}_{label}',validation=mode,fold=fold,source=d.source.iloc[i],property_id=d.property_id.iloc[i],facility_group=d.facility_group.iloc[i],year=d.year.iloc[i],observed_mwh=y[i],predicted_mwh=v,parameter=str(param)))
                print(mode,'fold',fold+1,'complete',flush=True)
    p=pd.concat([*frames,pd.DataFrame(rows)],ignore_index=True)
    for _,g in p.groupby(['validation','model']):
        assert len(g)==len(d) and not g.duplicated(['source','property_id','year']).any()
    m=metrics(p);per=[]
    for (model,source),g in p[p.validation=='region_holdout'].groupby(['model','source']):
        a=g.observed_mwh.to_numpy();e=g.predicted_mwh.to_numpy()-a
        per.append(dict(model=model,test_region=source,n=len(g),mae_mwh=np.abs(e).mean(),rmse_mwh=np.sqrt(np.mean(e**2)),r2=1-np.sum(e**2)/np.sum((a-a.mean())**2)))
    region=pd.DataFrame(per);out=root/'outputs';out.mkdir(exist_ok=True)
    folds=p[(p.validation=='grouped_5fold')&(p.model=='ols_area')][['facility_group','fold']].drop_duplicates()
    prev=out/'fold_assignments_v2.csv'
    if prev.exists():
        old=pd.read_csv(prev,dtype={'facility_group':str});j=old.merge(folds,on='facility_group',suffixes=('_old','_new'),validate='one_to_one')
        if len(j)!=len(folds) or len(old)!=len(folds) or not j.fold_old.eq(j.fold_new).all(): raise ValueError('Phase 2 fold mismatch: audit cohort first.')
    suffix='climate' if climate else 'no_climate'
    p.to_csv(out/f'nonlinear_predictions_{suffix}.csv',index=False);m.to_csv(out/f'nonlinear_metrics_{suffix}.csv',index=False);region.to_csv(out/f'nonlinear_region_metrics_{suffix}.csv',index=False)
    return d,m,p,region
