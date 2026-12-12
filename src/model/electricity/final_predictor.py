"""Exploratory final electricity predictor. Target: grid-purchased MWh/year.
Calibration groups are disjoint from proper training. Repeated model selection
on this cohort means coverage claims remain exploratory, not independent proof.
"""
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .multivariate_models import fit, predict
from .nonlinear_models import load_data, design, BASE, WEATHER, choose, make_model
from .uncertainty_models import partition, conformal_quantile

PRIMARY='log_area_age'
ALTERNATIVE='boosted_area_age_climate'
SEED=20261209
ALPHA=.1
REGIONS={'CEC':'California benchmarking cohort','NYC':'New York City benchmarking cohort'}


def select_models(root='.'):
    """Compare like-for-like protocols; never mix full-training with calibration holdout."""
    root=Path(root); m=pd.read_csv(root/'outputs/conformal_metrics.csv')
    p=pd.read_csv(root/'outputs/nonlinear_metrics_climate.csv')
    if m.duplicated(['validation','model']).any() or p.duplicated(['validation','model']).any():
        raise ValueError('Duplicate metric keys')
    if set(m.validation)!={'grouped_5fold','region_holdout'} or set(p.validation)!=set(m.validation):
        raise ValueError('Unexpected validation protocols')
    if not (m.n.eq(281)&m.groups.eq(133)).all() or not (p.n.eq(281)&p.facilities.eq(133)).all():
        raise ValueError('Cohort changed; re-evaluate before applying fixed selection')
    cols=['rmse_mwh','mae_mwh','r2','group_coverage','median_width_mwh']
    table=m.pivot(index='model',columns='validation',values=cols)
    table.columns=[f'{metric}_{mode}' for metric,mode in table.columns];table=table.reset_index()
    table['role']=table.model.map({PRIMARY:'primary: lowest calibrated grouped RMSE; interpretable',ALTERNATIVE:'alternative: highest empirical interval coverage', 'gamma_area_age':'benchmark: best full-training grouped RMSE','log_area_age_climate':'benchmark: full-training geographic transfer'}).fillna('benchmark')
    return p,table.sort_values('rmse_mwh_grouped_5fold')


class FinalPredictor:
    def __init__(self,model=PRIMARY):
        if model not in (PRIMARY,ALTERNATIVE):raise ValueError('Unknown final candidate')
        self.model=model;self.cols=list(BASE if model==PRIMARY else BASE+WEATHER)

    def fit(self,d):
        d=d.reset_index(drop=True).copy()
        a,b=partition(d,seed=SEED,frac=.30)
        self.train=d.iloc[a].copy().reset_index(drop=True);self.cal=d.iloc[b].copy().reset_index(drop=True)
        if set(self.train.facility_group)&set(self.cal.facility_group):raise ValueError('Calibration leakage')
        x=design(self.train,self.cols);y=self.train.grid_mwh.to_numpy(float)
        with threadpool_limits(limits=1):
            if self.model==PRIMARY:
                self.params=fit(x,np.log(y));self.smear=float(np.mean(np.exp(np.log(y)-predict(self.params,x))));self.parameter='OLS + Duan smearing'
            else:
                param=choose('boosted_log',x,y,self.train)
                self.estimator=make_model('boosted_log',param);self.estimator.fit(x,np.log(y))
                self.smear=float(np.mean(np.exp(np.log(y)-self.estimator.predict(x))));self.parameter=str(param)
        calpred=self._point(self.cal)
        scores=pd.Series(np.abs(np.log(self.cal.grid_mwh.to_numpy()/calpred))).groupby(self.cal.facility_group).max()
        self.q=float(conformal_quantile(scores,ALPHA))
        if not np.isfinite(self.q):raise ValueError('Insufficient calibration groups')
        return self

    def _point(self,d):
        x=design(d,self.cols)
        with threadpool_limits(limits=1):
            z=predict(self.params,x) if self.model==PRIMARY else self.estimator.predict(x)
        p=np.exp(z)*self.smear
        if not (np.isfinite(p)&(p>0)).all():raise ValueError('Invalid electricity prediction')
        return p

    def audit(self):
        return pd.concat([self.train[['facility_group']].drop_duplicates().assign(role='proper_training'),self.cal[['facility_group']].drop_duplicates().assign(role='calibration')],ignore_index=True).assign(model=self.model)

    def predict_facility(self,gross_sqft,building_age,region='OTHER',cdd65_f_days=None,hdd65_f_days=None):
        if not np.isfinite(gross_sqft) or gross_sqft<=0:raise ValueError('Positive reported/planned gross floor area required; not footprint')
        if not np.isfinite(building_age) or building_age<0:raise ValueError('Nonnegative age required')
        values={'gross_sqft':float(gross_sqft),'building_age':float(building_age)}
        if self.model==ALTERNATIVE:
            for k,v in [('cdd65_f_days',cdd65_f_days),('hdd65_f_days',hdd65_f_days)]:
                if v is None or not np.isfinite(v) or v<0:raise ValueError(f'Valid {k} required for climate model')
                values[k]=float(v)
        flags=[]
        if region not in REGIONS:flags.append('Location outside represented disclosure cohorts; geographic transfer unreliable')
        ref=self.train[self.train.source.eq(region)] if region in REGIONS else self.train
        if ref.empty:flags.append('No proper training records in region');ref=self.train
        for c,v in values.items():
            lo,hi=ref[c].min(),ref[c].max()
            if v<lo or v>hi:flags.append(f'{c} outside proper-training marginal range [{lo:.2f}, {hi:.2f}]')
        # Marginal ranges are a screening check, not a guarantee of joint support.
        if building_age==0:flags.append('New construction not independently validated')
        p=float(self._point(pd.DataFrame([values]))[0]);lo=p*np.exp(-self.q);hi=p*np.exp(self.q)
        return {'model':self.model,'region':region,**values,'predicted_grid_mwh':p,'lower_grid_mwh':lo,'upper_grid_mwh':hi,'average_grid_mw_8760h':p/8760.,'nominal_coverage':1-ALPHA,'calibration_groups':self.cal.facility_group.nunique(),'proper_training_groups':self.train.facility_group.nunique(),'interval_multiplier':float(np.exp(self.q)),'support_status':'unsupported_or_extrapolative' if flags else 'within_marginal_ranges_only','warnings':' | '.join(flags) if flags else 'Marginal range check passed; joint support and future performance not established','interval_status':'exploratory; no coverage guarantee for new region or distribution shift'}


def regional_burden(pred,baseline_grid_mwh,*,baseline_source,region,year):
    """Conditional incremental demand for a hypothetical additional facility.
    Denominator must be independently supplied pre-project annual grid electricity
    for the same boundary, period and accounting basis. No peak-load inference.
    """
    if not np.isfinite(baseline_grid_mwh) or baseline_grid_mwh<=0:raise ValueError('Positive annual baseline grid MWh required')
    if not isinstance(baseline_source,str) or not baseline_source.strip() or not isinstance(region,str) or not region.strip():raise ValueError('Denominator source and geography required')
    if not isinstance(year,(int,np.integer)) or year<1900:raise ValueError('Explicit reporting year required')
    vals=[float(pred[k]) for k in ('lower_grid_mwh','predicted_grid_mwh','upper_grid_mwh')]
    if not np.isfinite(vals).all() or not (0<vals[0]<=vals[1]<=vals[2]):raise ValueError('Invalid prediction interval')
    out={'baseline_grid_mwh':baseline_grid_mwh,'baseline_source':baseline_source,'denominator_region':region,'denominator_year':year,'scenario_assumption':'new additional facility; baseline fixed; same grid-electricity accounting basis','prediction_support_status':pred['support_status']}
    for label,v in zip(('lower','point','upper'),vals):
        out[f'increment_pct_{label}']=100*v/baseline_grid_mwh
        out[f'post_project_share_pct_{label}']=100*v/(baseline_grid_mwh+v)
    return out


def hashes(root):
    root=Path(root);paths=['data/electricity_features.csv','data/climate_features.csv','outputs/conformal_metrics.csv','outputs/nonlinear_metrics_climate.csv']
    return pd.DataFrame([{'path':p,'sha256':hashlib.sha256((root/p).read_bytes()).hexdigest()} for p in paths])
