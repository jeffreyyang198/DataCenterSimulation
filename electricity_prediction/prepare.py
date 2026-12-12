from pathlib import Path
import pandas as pd
import numpy as np
import re
ROOT=Path(__file__).resolve().parent
D=ROOT/'data'
def num(x): return pd.to_numeric(x,errors='coerce')
def prepare():
    ny=pd.read_csv(D/'nyc_candidates_selected.csv',dtype={'property_id':str},low_memory=False)
    nyc=pd.DataFrame(dict(source='NYC', source_row=ny.source_row, property_id=ny.property_id, year=ny.report_year, name=ny.property_name, address=ny.address_1, city='New York City', state='NY', lat=num(ny.latitude), lon=num(ny.longitude), primary=ny.primary_property_type, gross_sqft=num(ny.property_gfa_calculated_1), dc_sqft=num(ny.data_center_gross_floor_area), grid_mwh=num(ny.electricity_use_grid_purchase_1)/1000, buildings=num(ny.number_of_buildings), year_end=ny.year_ending, estimated_ok=ny.estimated_values_energy.eq('No') & ny.estimated_data_flag.eq('No'), meter_ok=ny[['alert_energy_meter_has_less','alert_energy_meter_has_gaps','alert_energy_meter_has','alert_energy_no_meters','alert_energy_meter_has_single']].eq('Ok').all(axis=1), scope_ok=ny.metered_areas_energy.eq('Whole Property')&ny.parent_property_id.eq('Not Applicable: Standalone Property')))
    cs=[]
    for yr in [2024,2025]:
        c=pd.read_csv(D/f'cec_{yr}_candidates.csv',dtype={'Portfolio Manager Property ID':str},low_memory=False)
        dc=c['List of All Property Use Types (GFA) (ft²)'].str.extractall(r'Data Center\s*\(([\d.,]+)\)',flags=re.I)[0].str.replace(',','').astype(float).groupby(level=0).sum()
        cs.append(pd.DataFrame(dict(source='CEC',source_row=c.source_row,property_id=c['Portfolio Manager Property ID'],year=yr,name=c['Property Name'],address=c['Address 1'],city=c.City,state='CA',lat=num(c.Latitude),lon=num(c.Longitude),primary=c['Primary Property Type - Portfolio Manager-Calculated'],gross_sqft=num(c['Property GFA - Calculated (Buildings) (ft²)']),dc_sqft=dc.reindex(c.index),grid_mwh=num(c['Electricity Use - Grid Purchase (kBtu)'])/3412.141633,buildings=num(c['Number of Buildings']),year_end=c['Year Ending'],estimated_ok=c['Used Estimated Energy Values'].astype(str).str.lower().eq('false'),meter_ok=c['Alert - Energy Meter has less than 12 full calendar months of data'].eq('Ok'),scope_ok=True)))
    a=pd.concat([nyc,*cs],ignore_index=True); a['dc_fraction']=a.dc_sqft/a.gross_sqft
    tests={'primary_data_center':a.primary.eq('Data Center'),'positive_area_and_grid':np.isfinite(a.gross_sqft)&np.isfinite(a.grid_mwh)&a.gross_sqft.gt(0)&a.grid_mwh.gt(0),'at_least_90pct_data_center':a.dc_fraction.between(.9,1.001),'single_building':a.buildings.eq(1),'no_estimates':a.estimated_ok,'meter_alerts_clear':a.meter_ok,'scope_screen':a.scope_ok,'calendar_year':a.year_end.astype(str).str[:10].eq(a.year.astype(str)+'-12-31'),'id_present':a.property_id.notna()}
    for k,v in tests.items():a[k]=v
    a['eligible']=a[list(tests)].all(axis=1)
    # conservative: remove all repeated ID-year records rather than arbitrarily selecting one
    a['duplicate_id_year']=a.duplicated(['property_id','year'],keep=False)
    a.loc[a.duplicate_id_year,'eligible']=False
    a['exclusions']=a.apply(lambda r:';'.join([k for k in tests if not r[k]]+(['duplicate_id_year'] if r.duplicate_id_year else [])),axis=1)
    # Link property IDs sharing the same normalized address, across years; conservative grouping.
    b=a[a.eligible].copy(); parent={i:i for i in b.property_id.unique()}
    def find(x):
        while parent[x]!=x: x=parent[x]
        return x
    def union(x,y): parent[find(x)]=find(y)
    addr=(b.state.fillna('')+' '+b.city.fillna('')+' '+b.address.fillna('')).str.lower().str.replace(r'[^a-z0-9]','',regex=True)
    for _,g in b[b.address.notna()].groupby(addr):
        ids=g.property_id.unique();
        for i in ids[1:]: union(ids[0],i)
    b['facility_group']=b.property_id.map(find); b['electricity_intensity_kwh_sqft']=b.grid_mwh*1000/b.gross_sqft
    # Explicit exploratory plausibility screen: 1 kW of average purchased power per square foot.
    # Not a certified engineering threshold. Flag and preserve the original, never correct it.
    b['extreme_intensity_review']=b.electricity_intensity_kwh_sqft.gt(8760)
    a['extreme_intensity_review']=a.index.isin(b.index[b.extreme_intensity_review])
    a.to_csv(D/'screening_audit.csv',index=False); b.to_csv(D/'electricity_training.csv',index=False)
    return a,b
if __name__=='__main__':
    a,b=prepare(); print(a.groupby('source').agg(candidates=('eligible','size'),eligible=('eligible','sum')));print(b.groupby('source').agg(rows=('property_id','size'),properties=('property_id','nunique'),groups=('facility_group','nunique'))); print(b[['gross_sqft','grid_mwh','electricity_intensity_kwh_sqft']].describe());print('total groups',b.facility_group.nunique());print('overlap',b.groupby('facility_group').source.nunique().max())
