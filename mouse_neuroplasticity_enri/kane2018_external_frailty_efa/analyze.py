#!/usr/bin/env python3
"""Kane 2018 Table S2: independent exploratory analysis of frailty components."""
from pathlib import Path
import json, warnings
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from scipy.optimize import linear_sum_assignment
from factor_analyzer import FactorAnalyzer
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.preprocessing import StandardScaler
from lifelines import CoxPHFitter
from lifelines.utils import concordance_index
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results"; OUT.mkdir(exist_ok=True)
rng=np.random.default_rng(20261202)
data=pd.read_csv(ROOT/"Kane_2018_Table_S2.csv",encoding="utf-8-sig")
cols=[c for c in data if c.endswith("_score")]
assert len(cols)==9
d=data.sort_values("Age_days_at_FI",na_position="last").drop_duplicates("Mouse_ID").copy()
assert d.Mouse_ID.nunique()==272
d=d.reset_index(drop=True)
X=d[cols].astype(float)
assert not X.isna().any().any()
def corr(x):
    z=x.corr(method="spearman").to_numpy()
    if not np.isfinite(z).all(): raise ValueError("constant component")
    lam=np.linalg.eigvalsh(z).min()
    if lam<1e-8:
        z+=np.eye(len(z))*(1e-8-lam)
        z/=np.sqrt(np.outer(np.diag(z),np.diag(z)))
    return z
def eig(R,reduced=True):
    R=R.copy()
    if reduced: np.fill_diagonal(R,np.clip(1-1/np.maximum(np.diag(np.linalg.pinv(R)),1e-8),0,1))
    return np.linalg.eigvalsh(R)[::-1]
def pa(x,n=1000):
    R=corr(x); es=eig(R); ep=eig(R,False)
    v=x.to_numpy(); null=[]; nullp=[]
    for _ in range(n):
        rr=corr(pd.DataFrame(np.column_stack([rng.permutation(v[:,j]) for j in range(v.shape[1])])))
        null.append(eig(rr));nullp.append(eig(rr,False))
    q=np.quantile(null,.95,axis=0); qp=np.quantile(nullp,.95,axis=0)
    def count(a,b):
        k=0
        for ai,bi in zip(a,b):
            if ai>0 and ai>bi:k+=1
            else:break
        return k
    tab=pd.DataFrame(dict(component=np.arange(1,len(es)+1),common_observed=es,common_null95=q,pca_observed=ep,pca_null95=qp))
    return count(es,q),count(ep,qp),tab
def efa(R,k):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f=FactorAnalyzer(n_factors=k,rotation="oblimin" if k>1 else None,method="minres",is_corr_matrix=True,use_smc=True)
        f.fit(R)
    L=f.loadings_.copy(); P=f.phi_.copy() if f.phi_ is not None else np.eye(k)
    for j in range(k):
        if L[np.argmax(abs(L[:,j])),j]<0:L[:,j]*=-1;P[j,:]*=-1;P[:,j]*=-1
    if not np.isfinite(L).all():raise ValueError("invalid loadings")
    return L,P
def align(ref,L):
    S=ref.T@L/np.maximum(np.outer(np.linalg.norm(ref,axis=0),np.linalg.norm(L,axis=0)),1e-10)
    r,c=linear_sum_assignment(-abs(S))
    aligned=np.empty_like(ref); sim=np.empty(ref.shape[1])
    for i,j in zip(r,c):
        aligned[:,i]=L[:,j]*np.sign(S[i,j]);sim[i]=abs(S[i,j])
    return aligned,sim
def boot(x,ref,k,n):
    ls=[];ss=[]
    for _ in range(n):
        try:
            l,_=efa(corr(x.iloc[rng.integers(len(x),size=len(x))]),k)
            a,s=align(ref,l);ls.append(a);ss.append(s)
        except Exception:continue
    return np.asarray(ls),np.asarray(ss)
def fit_save(x,k,tag):
    R=corr(x);L,P=efa(R,k); labels=[f"F{i+1}" for i in range(k)]
    pd.DataFrame(L,index=cols,columns=labels).to_csv(OUT/f"{tag}_loadings.csv")
    pd.DataFrame(P,index=labels,columns=labels).to_csv(OUT/f"{tag}_phi.csv")
    Q=L@P@L.T; mask=~np.eye(len(cols),dtype=bool)
    return L,P,dict(k=k,n=len(x),rmse=float(np.sqrt(np.mean((R-Q)[mask]**2))),communality_min=float(np.diag(Q).min()),communality_max=float(np.diag(Q).max()),items_ge_04=(abs(L)>=.4).sum(axis=0).tolist())
def saveboot(x,L,k,tag,n):
    a,s=boot(x,L,k,n)
    rows=[]
    for j in range(k):
        for i,c in enumerate(cols):
            lo,hi=np.quantile(a[:,i,j],[.025,.975]) if len(a) else (np.nan,np.nan)
            rows.append(dict(feature=c,factor=j+1,loading=L[i,j],low=lo,high=hi))
    pd.DataFrame(rows).to_csv(OUT/f"{tag}_bootstrap_loadings.csv",index=False)
    return dict(success=len(a),requested=n,median_congruence=np.median(s,axis=0).tolist() if len(a) else [],p05_congruence=np.quantile(s,.05,axis=0).tolist() if len(a) else [],fraction_ge_085=(s>=.85).mean(axis=0).tolist() if len(a) else [])
R=corr(X)
pd.DataFrame(R,index=cols,columns=cols).to_csv(OUT/"spearman.csv")
pd.DataFrame({"feature":cols,"zero_fraction":(X==0).mean().values,"unique_values":X.nunique().values,"mean":X.mean().values}).to_csv(OUT/"descriptive.csv",index=False)
k,kp,tab=pa(X);tab.to_csv(OUT/"parallel_analysis.csv",index=False)
summary={"raw_rows":len(data),"unique_mice":len(d),"duplicate_policy":"earliest measurement per mouse","components":cols,"common_pa_k":k,"pca_pa_k":kp,"models":{},"subgroups":{}}
# Fixed one-, two-, three-factor alternatives are exploratory, including when PA retains zero.
for j in sorted(set([1,2,3]+([k] if 0<k<=4 else []))):
    l,p,m=fit_save(X,j,f"all_k{j}"); m["bootstrap"]=saveboot(X,l,j,f"all_k{j}",500 if j==max(1,k) else 200)
    summary["models"][str(j)]=m
maink=max(1,min(k,4)); ref,P=efa(R,maink)
for g,name in [(1,"WT"),(2,"3xTg_AD")]:
    x=d.loc[d.Genotype==g,cols]
    try:
        gk,gkp,gt=pa(x,500);gt.to_csv(OUT/f"{name}_parallel_analysis.csv",index=False)
        l,p,m=fit_save(x,maink,name);a,s=align(ref,l)
        pd.DataFrame(a,index=cols,columns=[f"F{i+1}" for i in range(maink)]).to_csv(OUT/f"{name}_aligned_loadings.csv")
        m.update(pa_k=gk,pca_pa_k=gkp,congruence_to_all=s.tolist(),bootstrap=saveboot(x,l,maink,name,250))
        summary["subgroups"][name]=m
    except Exception as e:summary["subgroups"][name]={"n":len(x),"error":str(e)}
# Scores for visualization only; survival scores refit entirely within each training fold.
def scores(train,test,k):
    R=corr(train);L,P=efa(R,k);W=np.linalg.pinv(R)@L@P
    ztr=[];zte=[]
    for c in cols:
        arr=np.sort(train[c].to_numpy())
        r=rankdata(train[c]); m=r.mean();s=r.std(ddof=1)
        if s==0:raise ValueError("constant feature")
        rtest=(np.searchsorted(arr,test[c],side="left")+np.searchsorted(arr,test[c],side="right")+1)/2
        ztr.append((r-m)/s);zte.append((rtest-m)/s)
    tr=np.array(ztr).T@W;te=np.array(zte).T@W
    sc=StandardScaler().fit(tr)
    return sc.transform(tr),sc.transform(te)
tr,_=scores(X,X,maink)
ds=d[["Mouse_ID","Sex","Genotype","Age_days_at_FI","FI"]].copy()
for j in range(maink):ds[f"F{j+1}"]=tr[:,j]
ds.to_csv(OUT/"factor_scores.csv",index=False)
# Censoring: 1 = censored, 0 = death, per Table S2 and paper counts.
s=d.dropna(subset=["Age_days_at_FI","Age_days_at_death","Censored","FI"]).copy()
s["duration"]=s.Age_days_at_death-s.Age_days_at_FI
s=s[s.duration>=0].copy()
s["duration"]=s.duration.clip(lower=.5) # same-day outcomes retained at half day
s["event"]=1-s.Censored.astype(int)
s=s.reset_index(drop=True)
summary["survival"]={"n":len(s),"events":int(s.event.sum()),"censored":int((1-s.event).sum()),"same_day_events_or_censorings":int((s.duration==.5).sum()),"penalizer":.05,"cv":"5 folds x 10 repeats, stratified by event; identical folds; training-only scaling, PA and EFA; common-factor PA 100 permutations/fold; when zero factors, domains model identical to baseline","time_origin":"age at FI; follow-up days"}
records=[]
for fold,(i,j) in enumerate(RepeatedStratifiedKFold(n_splits=5,n_repeats=10,random_state=20261202).split(s,s.event)):
    a=s.iloc[i];b=s.iloc[j]
    # With no PA-supported factors, no unsupervised domain signal is added.
    fk,_,_=pa(a[cols],100);fk=min(fk,4)
    base=["Age_days_at_FI","Sex","Genotype"]
    scaler=StandardScaler().fit(a[base+["FI"]])
    A=pd.DataFrame(scaler.transform(a[base+["FI"]]),columns=base+["FI"])
    B=pd.DataFrame(scaler.transform(b[base+["FI"]]),columns=base+["FI"])
    fn=[]
    if fk:
        u,v=scores(a[cols],b[cols],fk)
        fn=[f"F{l+1}" for l in range(fk)]
        for t,c in enumerate(fn):A[c]=u[:,t];B[c]=v[:,t]
    A["duration"]=a.duration.to_numpy(); A["event"]=a.event.to_numpy()
    for name,pred in [("age_sex_genotype",base),("base_FI",base+["FI"]),("base_domains",base+fn),("base_FI_domains",base+["FI"]+fn)]:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model=CoxPHFitter(penalizer=.05).fit(A[pred+["duration","event"]],"duration","event")
            risk=model.predict_partial_hazard(B[pred]).to_numpy()
            ci=concordance_index(b.duration,-risk,b.event)
            records.append(dict(fold=fold,repeat=fold//5,model=name,k=fk,n_test=len(b),events_test=int(b.event.sum()),c_index=ci))
        except Exception as e:
            records.append(dict(fold=fold,repeat=fold//5,model=name,k=fk,n_test=len(b),events_test=int(b.event.sum()),c_index=np.nan,error=str(e)))
cv=pd.DataFrame(records);cv.to_csv(OUT/"survival_cv_folds.csv",index=False)
rep=cv.groupby(["repeat","model"]).c_index.mean().unstack()
rep.to_csv(OUT/"survival_cv_repeats.csv")
stats=cv.groupby("model").c_index.agg(["count","mean","std","median"]);stats.to_csv(OUT/"survival_cv_summary.csv")
summary["survival"]["cv_mean_cindex"]=stats["mean"].to_dict()
summary["survival"]["cv_successful_folds"]=stats["count"].to_dict()
summary["survival"]["mean_paired_delta_domains_minus_FI"]=float((rep.base_domains-rep.base_FI).mean())
summary["survival"]["mean_paired_delta_FI_domains_minus_FI"]=float((rep.base_FI_domains-rep.base_FI).mean())
summary["survival"]["fold_k_counts"]={str(i):int(j) for i,j in cv.drop_duplicates("fold").k.value_counts().items()}
fig,ax=plt.subplots(figsize=(8,7))
im=ax.imshow(R,vmin=-1,vmax=1,cmap="coolwarm");ax.set_xticks(range(len(cols)),[c.replace("_score","") for c in cols],rotation=55,ha="right");ax.set_yticks(range(len(cols)),[c.replace("_score","") for c in cols])
for i in range(len(cols)):
    for j in range(len(cols)):ax.text(j,i,f"{R[i,j]:.2f}",ha="center",va="center",fontsize=8)
fig.colorbar(im,ax=ax);fig.tight_layout();fig.savefig(OUT/"spearman.png",dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(7,4));ax.plot(tab.component,tab.common_observed,"o-",label="Observed common-factor eigenvalue");ax.plot(tab.component,tab.common_null95,"o--",label="Permutation 95th percentile");ax.axhline(0,color="gray",lw=.8);ax.set_xlabel("Factor");ax.legend();fig.tight_layout();fig.savefig(OUT/"parallel_analysis.png",dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(6,5));im=ax.imshow(ref,vmin=-1,vmax=1,cmap="coolwarm",aspect="auto");ax.set_yticks(range(len(cols)),[c.replace("_score","") for c in cols]);ax.set_xticks(range(maink),[f"F{j+1}" for j in range(maink)]);fig.colorbar(im,ax=ax);fig.tight_layout();fig.savefig(OUT/"main_loadings.png",dpi=180);plt.close(fig)
(OUT/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False))
print(json.dumps(summary,indent=2,ensure_ascii=False))
