#!/usr/bin/env python3
"""Independent longitudinal factor forecasting with mouse-level CV."""
from pathlib import Path
import json,warnings
import numpy as np
import pandas as pd
from scipy.stats import rankdata,spearmanr
from scipy.optimize import linear_sum_assignment
from factor_analyzer import FactorAnalyzer
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LinearRegression,Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results";OUT.mkdir(exist_ok=True)
DATA=ROOT/"data"
rng=np.random.default_rng(20261202)
warnings.filterwarnings("ignore",category=RuntimeWarning)
VIDEO=["median_speed_cm_per_sec","speed_cm_per_sec_iqr","median_stride_length","median_step_width","median_limb_duty_factor","stride_count","angular_velocity_iqr","center_fraction","Rearing_supported_T55","Rearing_unsupported_T55","grooming_duration_secs","median_nose_lateral_displacement"]
CLIN=["breathing_rate_depth","coat_condition","piloerection","kyphosis","body_condition","nasal_discharge","rectal_prolapse","diarrhea","tail_stiffening","vestibular_disturbance","gait_disorders","tremor","distended_abdomen","malocclusions","dermatitis"]
def rankmat(x):
    return np.column_stack([rankdata(x[:,j]) for j in range(x.shape[1])])
def corr(z):
    R=np.corrcoef(z,rowvar=False)
    m=np.linalg.eigvalsh(R).min()
    if m<1e-8:
        R=R+np.eye(len(R))*(1e-8-m)
        R/=np.sqrt(np.outer(np.diag(R),np.diag(R)))
    return R
def eig(R):
    Q=R.copy();np.fill_diagonal(Q,np.clip(1-1/np.maximum(np.diag(np.linalg.pinv(R)),1e-8),0,1))
    return np.linalg.eigvalsh(Q)[::-1]
def pa(z,n):
    obs=eig(corr(z));null=[]
    for _ in range(n):
        null.append(eig(corr(np.column_stack([rng.permutation(z[:,j]) for j in range(z.shape[1])]))))
    q=np.quantile(null,.95,axis=0);k=0
    for a,b in zip(obs,q):
        if a>0 and a>b:k+=1
        else:break
    return min(k,z.shape[1]-1),obs,q
def baseline(d):
    return d.sort_values(["MouseID","time"]).drop_duplicates("MouseID")
def fit(d,features,npa):
    b=baseline(d)
    f=[c for c in features if b[c].notna().all() and b[c].nunique()>1 and b[c].value_counts(normalize=True).max()<=.95]
    if len(f)<3:return None
    x=b[f].to_numpy(float);z=rankmat(x);R=corr(z);k,obs,q=pa(z,npa)
    if k==0:return dict(f=f,k=0,obs=obs,q=q)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mod=FactorAnalyzer(n_factors=k,rotation="oblimin" if k>1 else None,method="minres",is_corr_matrix=True,use_smc=True)
        mod.fit(R)
    L=mod.loadings_.copy();P=mod.phi_.copy() if mod.phi_ is not None else np.eye(k)
    for j in range(k):
        if L[np.argmax(abs(L[:,j])),j]<0:L[:,j]*=-1;P[j,:]*=-1;P[:,j]*=-1
    W=np.linalg.pinv(R)@L@P
    mu=z.mean(axis=0);sd=z.std(axis=0,ddof=1)
    s=(z-mu)/sd@W;sm=s.mean(axis=0);ss=s.std(axis=0,ddof=1)
    if not np.isfinite(ss).all() or (ss<1e-8).any():raise ValueError("invalid score scaling")
    return dict(f=f,k=k,L=L,P=P,W=W,sorted=np.sort(x,axis=0),mu=mu,sd=sd,sm=sm,ss=ss,obs=obs,q=q)
def transform(d,m):
    x=d[m["f"]].to_numpy(float);r=np.empty_like(x)
    for j in range(x.shape[1]):
        a=m["sorted"][:,j]
        r[:,j]=(np.searchsorted(a,x[:,j],side="left")+np.searchsorted(a,x[:,j],side="right")+1)/2
    return (((r-m["mu"])/m["sd"])@m["W"]-m["sm"])/m["ss"]
def makepairs(d):
    # Rows retain original sorted integer index, no skipped missing visits.
    a=[];b=[]
    for _,g in d.groupby("MouseID"):
        v=g.sort_values("time").index.to_numpy()
        a.extend(v[:-1]);b.extend(v[1:])
    a=np.asarray(a,dtype=int);b=np.asarray(b,dtype=int)
    assert np.all(d.loc[b,"time"].to_numpy()>d.loc[a,"time"].to_numpy())
    return a,b
def evalmetric(y,p):
    y=np.asarray(y);p=np.asarray(p)
    err=y-p
    den=np.sum((y-y.mean())**2)
    return dict(MAE=float(np.mean(abs(err))),RMSE=float(np.sqrt(np.mean(err**2))),R2=float(1-np.sum(err**2)/den) if den>1e-12 else np.nan,Spearman=float(spearmanr(y,p).statistic) if np.std(y)>1e-8 and np.std(p)>1e-8 else np.nan)
def pred(X,y,T,ridge=False):
    model=make_pipeline(StandardScaler(),Ridge(alpha=10) if ridge else LinearRegression())
    return model.fit(X,y).predict(T)
def grouped_visits(d,features):
    # Median within same mouse/time (technical replicates); no future observations used.
    n=len(d);d=d.drop_duplicates()
    d=d.groupby(["MouseID","time"],as_index=False)[["age","FI",*features]].median()
    nvisit=len(d);d=d.dropna(subset=["age","FI",*features]).sort_values(["MouseID","time"]).reset_index(drop=True)
    return d,dict(raw_rows=n,unique_visits=nvisit,complete_visits=len(d))
def savefit(m,tag):
    if not m:return
    pd.DataFrame(dict(component=np.arange(1,len(m["obs"])+1),observed=m["obs"],null95=m["q"])).to_csv(OUT/f"{tag}_parallel.csv",index=False)
    if m["k"]:
        labels=[f"F{i+1}" for i in range(m["k"])]
        pd.DataFrame(m["L"],index=m["f"],columns=labels).to_csv(OUT/f"{tag}_loadings.csv")
        pd.DataFrame(m["P"],index=labels,columns=labels).to_csv(OUT/f"{tag}_phi.csv")
def mapping(m,ref):
    # Full-cohort reference used ONLY to label held-out results retrospectively.
    if not ref or not ref["k"] or not m["k"]:return {}
    common=[c for c in m["f"] if c in ref["f"]]
    if len(common)<3:return {}
    A=ref["L"][[ref["f"].index(c) for c in common]];B=m["L"][[m["f"].index(c) for c in common]]
    S=A.T@B/np.maximum(np.outer(np.linalg.norm(A,axis=0),np.linalg.norm(B,axis=0)),1e-12)
    rr,cc=linear_sum_assignment(-abs(S))
    return {int(j):(f"F{i+1}",float(abs(S[i,j])),float(np.sign(S[i,j]))) for i,j in zip(rr,cc)}
allsummary={}
def run(d,features,tag,audit):
    a,b=makepairs(d);ids=d.loc[a,"MouseID"].to_numpy();gap=d.loc[b,"time"].to_numpy()-d.loc[a,"time"].to_numpy()
    audit.update(mice=int(d.MouseID.nunique()),repeat_mice=int(len(set(ids))),pairs=len(a),gap_weeks_min=float(gap.min()) if len(gap) else None,gap_weeks_median=float(np.median(gap)) if len(gap) else None,gap_weeks_max=float(gap.max()) if len(gap) else None)
    allsummary[tag]=audit
    ref=fit(d,features,500);savefit(ref,tag)
    audit["full_k"]=ref["k"] if ref else 0
    audit["full_features"]=ref["f"] if ref else []
    if len(set(ids))<10:
        audit["status"]="insufficient distinct-time pairs";return
    rows=[];preds=[];foldmeta=[]
    age=d.age.to_numpy();fi=d.FI.to_numpy()
    # Split longitudinal mice into 5 folds, repeated 3 times. Single-visit mice
    # are eligible for training-only baseline EFA, never for model target fitting.
    unique=np.array(sorted(set(ids)))
    for repeat in range(3):
        shuffled=rng.permutation(unique)
        for fold,testids in enumerate(np.array_split(shuffled,5)):
            test=set(testids);testmask=np.isin(ids,testids);i=np.flatnonzero(~testmask);j=np.flatnonzero(testmask)
            train=d.loc[~d.MouseID.isin(test)]
            assert set(train.MouseID).isdisjoint(test)
            m=fit(train,features,150);k=m["k"] if m else 0
            mp=mapping(m,ref) if m else {}
            foldmeta.append(dict(repeat=repeat,fold=fold,k=k,train_pairs=len(i),test_pairs=len(j),features=";".join(m["f"]) if m else ""))
            cov=np.column_stack([age[a],gap])
            def record(name,target,y,p,local=-1,match=np.nan,sign=1):
                met=evalmetric(y,p);rows.append(dict(repeat=repeat,fold=fold,model=name,target=target,local_factor=local,congruence=match,n=len(j),**met))
                for pos,yy,pp in zip(j,y,p):
                    preds.append(dict(repeat=repeat,fold=fold,mouse_id=ids[pos],age=age[a[pos]],gap=gap[pos],target=target,local_factor=local,model=name,congruence=match,actual=sign*yy,predicted=sign*pp))
            fy=fi[b];fx=fi[a,None]
            for name,p in [("persistence",fi[a[j]]),("mean",np.repeat(fy[i].mean(),len(j))),("AR",pred(fx[i],fy[i],fx[j])),("AR_age_gap",pred(np.c_[fx,cov][i],fy[i],np.c_[fx,cov][j])),("ridge_FI_age_gap",pred(np.c_[fx,cov][i],fy[i],np.c_[fx,cov][j],True))]:
                record(name,"FI",fy[j],p)
            if not k:continue
            s=transform(d,m);x=s[a];y=s[b]
            mult=np.c_[x,cov]
            for f in range(k):
                yy=y[:,f];xx=x[:,f,None];xxc=np.c_[xx,cov]
                label,match,sign=mp.get(f,("unmatched",np.nan,1))
                if not np.isfinite(match) or match<.75:label="unmatched"
                for name,p in [("persistence",x[j,f]),("mean",np.repeat(yy[i].mean(),len(j))),("AR",pred(xx[i],yy[i],xx[j])),("AR_age_gap",pred(xxc[i],yy[i],xxc[j])),("ridge_all_age_gap",pred(mult[i],yy[i],mult[j],True))]:
                    record(name,label,yy[j],p,f,match,sign)
            full=np.c_[fx,x,cov]
            record("ridge_FI_domains_age_gap","FI",fy[j],pred(full[i],fy[i],full[j],True))
    df=pd.DataFrame(rows);df.to_csv(OUT/f"{tag}_fold_metrics.csv",index=False)
    pd.DataFrame(preds).to_csv(OUT/f"{tag}_predictions.csv",index=False)
    fm=pd.DataFrame(foldmeta);fm.to_csv(OUT/f"{tag}_fold_structure.csv",index=False)
    metrics=["MAE","RMSE","R2","Spearman"]
    # Aggregate factor scores by fold first: prevents folds with extra factors dominating.
    dom=df[df.target!="FI"].groupby(["repeat","fold","model"])[metrics].mean().reset_index()
    overall=dom.groupby("model")[metrics].mean()
    individual=df[(df.target!="FI")&(df.target!="unmatched")].groupby(["target","model"])[metrics].mean()
    counts=df[(df.target!="FI")&(df.target!="unmatched")].groupby(["target","model"]).size().rename("fold_factor_count")
    individual=individual.join(counts)
    fiv=df[df.target=="FI"].groupby("model")[metrics].mean()
    overall.to_csv(OUT/f"{tag}_domain_metrics.csv");individual.to_csv(OUT/f"{tag}_matched_domain_metrics.csv");fiv.to_csv(OUT/f"{tag}_FI_metrics.csv")
    audit.update(status="complete",fold_k_counts={str(k):int(n) for k,n in fm.k.value_counts().items()},domain_metrics=overall.round(5).to_dict(orient="index"),FI_metrics=fiv.round(5).to_dict(orient="index"),FI_fold_counts=df[df.target=="FI"].groupby("model").size().to_dict(),matched_domain_metrics=individual.reset_index().round(5).to_dict(orient="records"))
    print(tag,json.dumps(audit,default=str),flush=True)

# Clinical B6: no date column, identical ages for repeats in the source;
# do not manufacture a clinical timeline from the many-to-many merged table.
b6=pd.read_csv(DATA/"B6_frailty.csv")
b6_counts=b6.groupby("MouseID")["Age.at.Test"].nunique()
allsummary["B6_clinical"]={"raw_rows":len(b6),"mice":int(b6.MouseID.nunique()),"repeat_mice_distinct_age":int((b6_counts>1).sum()),"pairs":int((b6_counts-1).clip(lower=0).sum()),"status":"not run: no verified clinical chronology in source file"}
do=pd.read_csv(DATA/"DO_frailty.csv")
do["time"]=(pd.to_datetime(do.FIdate)-pd.Timestamp("2000-01-01")).dt.days/7
do["age"]=do.AgeW;do["FI"]=do.CFI/do.FIs
# DO dates establish visit order, age is the published (potentially inaccurate) AgeW.
# Use consistently recorded clinical items; FI normalization uses source denominator.
d,audit=grouped_visits(do[["MouseID","time","age","FI",*CLIN]],CLIN)
a,b=makepairs(d);delta=d.loc[b,"time"].to_numpy()-d.loc[a,"time"].to_numpy()
audit["age_date_gap_disagree_gt2w"]=int(np.sum(abs(d.loc[b,"age"].to_numpy()-d.loc[a,"age"].to_numpy()-delta)>2))
run(d,CLIN,"DO_clinical",audit)
video=pd.read_csv(DATA/"B6DO_video.csv")
video["center_fraction"]=video.center_time_secs/(video.center_time_secs+video.periphery_time_secs)
video["time"]=video.AgeAtVid;video["age"]=video.AgeAtVid;video["FI"]=video.CFI_norm
# No distance_cm (known B6/DO unit inconsistency), redundant T5/T20 rearing omitted.
# FI on video table is a linked label; time of clinical exam may differ from video.
for strain in ["B6","DO"]:
    d,audit=grouped_visits(video.loc[video.Strain==strain,["MouseID","time","age","FI",*VIDEO]],VIDEO)
    run(d,VIDEO,f"{strain}_video",audit)
def clean(x):
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    if isinstance(x,(float,np.floating)):return float(x) if np.isfinite(x) else None
    if isinstance(x,np.integer):return int(x)
    return x
(OUT/"summary.json").write_text(json.dumps(clean(allsummary),indent=2,ensure_ascii=False,allow_nan=False))
print("FINISHED",flush=True)
