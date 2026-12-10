"""Join independent disclosure features; never use target-derived variables as predictors."""
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
KEY=['source','source_row','property_id','year']

def build_features(root=ROOT):
    root=Path(root); d=root/'data'
    base=pd.read_csv(d/'electricity_training.csv',dtype={'property_id':str,'facility_group':str})
    ny=pd.read_csv(d/'raw/nyc_candidates.csv',dtype={'property_id':str},low_memory=False)
    ny['source_row']=ny.index+2 # original CSV line number, including header
    ny['year']=pd.to_datetime(ny.year_ending,errors='coerce').dt.year
    ny['source']='NYC'
    tables=[ny[KEY+['year_built','occupancy']]]
    for year in (2024,2025):
        c=pd.read_csv(d/f'cec_{year}_candidates.csv',dtype={'Portfolio Manager Property ID':str},low_memory=False)
        c=c.rename(columns={'Portfolio Manager Property ID':'property_id','Year Built':'year_built'})
        c['source']='CEC';c['year']=year
        tables.append(c[KEY+['year_built']])
    details=pd.concat(tables,ignore_index=True)
    out=base.merge(details,on=KEY,how='left',validate='one_to_one',indicator=True)
    assert out['_merge'].eq('both').all(), 'Raw disclosure rows did not match training records.'
    out=out.drop(columns='_merge'); out['year_built']=pd.to_numeric(out.year_built,errors='coerce')
    out['age_invalid']=~out.year_built.between(1800,out.year)
    out['building_age']= (out.year-out.year_built).mask(out.age_invalid)
    out['occupancy']=pd.to_numeric(out.occupancy,errors='coerce').where(lambda x:x.between(0,100))
    # Retain outlier in original dataset; only use original screened cohort here.
    out=out.loc[~out.extreme_intensity_review].copy()
    out.to_csv(d/'electricity_features.csv',index=False)
    return out

if __name__=='__main__':
    d=build_features();print(d.groupby('source').agg(rows=('property_id','size'),groups=('facility_group','nunique'),age_available=('building_age','count'),age_invalid=('age_invalid','sum'),occupancy_available=('occupancy','count')))
