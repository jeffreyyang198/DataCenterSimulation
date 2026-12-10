"""Read existing team outputs, without changing or retraining models."""
from pathlib import Path
import re
import pandas as pd

def lookup_context(repo,huc8):
    result={"status":"not_requested","cluster":None,"importance":None}
    if repo is None or huc8 is None: return result
    if not isinstance(huc8,str) or not re.fullmatch(r"[0-9]{8}",huc8): raise ValueError("Use verified eight-digit HUC8 string")
    out=Path(repo)/"outputs"; f=out/"huc8_clusters_2030.csv"
    if not f.is_file():
        result["status"]="cluster_file_missing"; return result
    c=pd.read_csv(f,dtype={"huc8":str})
    if c.huc8.duplicated().any(): raise ValueError("Duplicate watershed keys")
    row=c.loc[c.huc8.eq(huc8)]
    if row.empty:
        result["status"]="watershed_not_found"; return result
    if pd.isna(row.iloc[0]["cluster"]):
        result["status"]="watershed_unclassified"; return result
    result["cluster"]=row[["huc8","cluster","cluster_label"]].iloc[0].to_dict()
    f=out/"huc8_cluster_feature_importance.csv"
    if f.is_file():
        result["importance"]=pd.read_csv(f).sort_values("rank")
        result["status"]="existing_cluster_and_global_importance_only"
    else: result["status"]="existing_cluster_only_importance_missing"
    return result
