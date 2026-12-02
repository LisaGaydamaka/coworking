"""Sabnis longitudinal validation. No test mouse enters any fitted transform."""
from pathlib import Path
import hashlib, io, json, urllib.request, warnings
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from factor_analyzer import FactorAnalyzer
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT=Path("results"); OUT.mkdir(exist_ok=True)
SEED=20261202
SRC="600f7bd6b5283ae8c8c8b6b5ec8c1915cfb70047"
BLOBS={"DO_frailty.csv":"f1b0d44edcd27a956ae1b1eb32dd4b8bbcbc1e91",
       "B6DO_video.csv":"b99030c80e35ca0e16c454393b24baff3eec0dbd"}
CLIN=["coat_condition","piloerection","kyphosis","body_condition","tail_stiffening",
      "gait_disorders","tremor","breathing_rate_depth","distended_abdomen",
      "dermatitis","vestibular_disturbance","diarrhea","rectal_prolapse"]
VIDEO=["median_speed_cm_per_sec","median_step_length1","median_step_width",
       "median_limb_duty_factor","median_base_tail_lateral_displacement",
       "distance_cm","center_time_secs","grooming_number_bouts","grooming_duration_secs",
       "Rearing_supported_T5","Rearing_unsupported_T5","median_angular_velocity"]
audit=[]; provenance=[]; loadings=[]; pa=[]; predictions=[]; metrics=[]; curves=[]; fi_preds=[]; fi_metrics=[]
def download(name):
    url=f"https://raw.githubusercontent.com/KumarLabJax/DO-vFI-modeling/{SRC}/Data/{name}"
    with urllib.request.urlopen(url,timeout=90) as r: b=r.read()
    actual=hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
    if actual!=BLOBS[name]: raise ValueError(f"Git blob mismatch: {name}")
    provenance.append(dict(file=name,url=url,git_blob_sha=actual,sha256=hashlib.sha256(b).hexdigest()))
    return pd.read_csv(io.BytesIO(b))

def prepare(raw,kind,features):
    d=raw.copy(); initial=len(d); d=d.drop_duplicates().copy()
    for c in features: d[c]=pd.to_numeric(d[c],errors="coerce").replace([np.inf,-np.inf],np.nan)
    d=d.dropna(subset=["MouseID"])
    d["MouseID"]=d.MouseID.astype(str)
    if kind=="DO_clinical":
        d["visit"]=pd.to_datetime(d.FIdate,errors="coerce")
        d["time"]=d.visit.astype("int64").where(d.visit.notna())/1e9/604800
        d["reported_age"]=pd.to_numeric(d.AgeW,errors="coerce")
        d["FI"]=pd.to_numeric(d.CFI,errors="coerce")/pd.to_numeric(d.FIs,errors="coerce").replace(0,np.nan)
        d["NFI"]=pd.to_numeric(d.NFI,errors="coerce")
        ok=d.NFI.notna() & d.FI.notna()
        audit.append(dict(cohort=kind,stage="published_FI_check",rows=int(ok.sum()),
                          details=f"CFI/FIs differs from NFI by >1e-6: {int(((d.NFI-d.FI).abs()>1e-6).sum())}"))
    else:
        d["time"]=pd.to_numeric(d.AgeAtVid,errors="coerce")
        d["reported_age"]=d.time
        d["FI"]=pd.to_numeric(d.CFI_norm,errors="coerce")
        # Flag inconsistency between video-age differences and filename dates.
        d["video_date"]=pd.to_datetime(d.NetworkFilename.str.extract(r"(\d{4}-\d{2}-\d{2})")[0],errors="coerce")
        bad=[]
        for mid,g in d.dropna(subset=["video_date","time"]).groupby("MouseID"):
            g=g.sort_values("video_date").drop_duplicates("video_date")
            if ((g.video_date.diff().dt.days/7-g.time.diff()).abs()>2).any(): bad.append(mid)
        audit.append(dict(cohort=kind,stage="video_age_date_conflict",mice=len(bad),details=";".join(bad)))
        d=d[~d.MouseID.isin(bad)]
    d.loc[~d.FI.between(0,1),"FI"]=np.nan
    d=d.dropna(subset=["time"])
    # Discard inconsistent metadata, not arbitrarily choose a diet or sex.
    badmeta=[]
    for mid,g in d.groupby("MouseID"):
        if any(g[c].dropna().nunique()>1 for c in ["Diet","Sex"]): badmeta.append(mid)
    d=d[~d.MouseID.isin(badmeta)]
    audit.append(dict(cohort=kind,stage="metadata_conflict",mice=len(badmeta),details=";".join(badmeta)))
    # Multiple rows on one visit are not independent; median within visit.
    dup=int(d.duplicated(["MouseID","time"]).sum())
    agg={c:"median" for c in features+["FI","reported_age"]}
    agg.update({"Diet":"first","Sex":"first"})
    d=d.groupby(["MouseID","time"],as_index=False).agg(agg).sort_values(["MouseID","time"])
    if kind=="DO_clinical":
        # AgeW can repeat or go backwards. Anchor at earliest clinical examination;
        # use calendar elapsed time, not unreliable differences in reported AgeW.
        d["age"]=d.groupby("MouseID").reported_age.transform("first")+d.time-d.groupby("MouseID").time.transform("first")
    else: d["age"]=d.time
    d=d.dropna(subset=["age"])
    d=d[d[features].notna().mean(axis=1)>=.8].copy()
    d=d[d.groupby("MouseID").time.transform("size")>=2].reset_index(drop=True)
    p=[]
    for mid,g in d.groupby("MouseID"):
        ids=g.index.to_numpy()
        for a,b in zip(ids[:-1],ids[1:]):
            dt=d.loc[b,"time"]-d.loc[a,"time"]
            if dt>0: p.append((mid,a,b,dt))
    p=pd.DataFrame(p,columns=["MouseID","a","b","dt"])
    audit.append(dict(cohort=kind,stage="eligible",rows=len(d),mice=d.MouseID.nunique(),pairs=len(p),
                      details=f"input={initial}; same_visit_extra_rows={dup}; interval_weeks_min_median_max={p.dt.min():.2f}/{p.dt.median():.2f}/{p.dt.max():.2f}"))
    d.to_csv(OUT/f"{kind}_visits.csv",index=False)
    p.to_csv(OUT/f"{kind}_pairs.csv",index=False)
    return d,p

class RankEFA:
    def fit(self,first,features,rng,cohort,fold):
        x=first[features].apply(pd.to_numeric)
        self.cols=[c for c in features if x[c].notna().mean()>=.8 and x[c].nunique()>1 and (x[c].value_counts(normalize=True).max()<.98)]
        if len(self.cols)<3: raise ValueError("Too few usable features")
        self.med=x[self.cols].median()
        raw=x[self.cols].fillna(self.med).to_numpy(float)
        self.ref=np.sort(raw,axis=0)
        z=self.ranks(raw)
        self.mean=z.mean(axis=0); self.sd=z.std(axis=0); self.sd[self.sd==0]=1
        z=(z-self.mean)/self.sd
        R=np.corrcoef(z,rowvar=False)
        # Stabilize nearly singular Spearman correlation matrix (rank ties preserved).
        R=(1-1e-5)*R+1e-5*np.eye(len(self.cols))
        eig=np.linalg.eigvalsh(R)[::-1]
        null=[]
        for _ in range(200):
            zz=np.column_stack([rng.permutation(z[:,j]) for j in range(z.shape[1])])
            null.append(np.linalg.eigvalsh(np.corrcoef(zz,rowvar=False))[::-1])
        q=np.quantile(null,.95,axis=0)
        k=0
        for a,b in zip(eig,q):
            if a>b: k+=1
            else: break
        # A zero-factor result is reported; exploratory 1-factor fallback is flagged.
        self.k=max(1,min(k,len(self.cols)-1))
        for j,(a,b) in enumerate(zip(eig,q)):
            pa.append(dict(cohort=cohort,fold=fold,component=j+1,observed=a,null95=b,pa_k=k,fitted_k=self.k))
        fa=FactorAnalyzer(n_factors=self.k,method="minres",rotation="oblimin" if self.k>1 else None,is_corr_matrix=True)
        fa.fit(R)
        L=fa.loadings_; phi=fa.phi_ if fa.phi_ is not None else np.eye(self.k)
        # Oblique regression scores use structure loadings = pattern @ phi.
        W=np.linalg.solve(R,L@phi)
        order=np.argsort(-(L**2).sum(axis=0)); L=L[:,order]; W=W[:,order]
        s=np.sign(L[np.argmax(np.abs(L),axis=0),np.arange(self.k)])
        s[s==0]=1; L=L*s; W=W*s
        self.W=W
        rawscore=z@W
        self.sm=rawscore.mean(axis=0); self.ss=rawscore.std(axis=0); self.ss[self.ss<1e-10]=1
        for i,c in enumerate(self.cols):
            for j in range(self.k):
                loadings.append(dict(cohort=cohort,fold=fold,factor=j+1,feature=c,loading=L[i,j],weight=W[i,j]/self.ss[j]))
        self.fallback=(k==0)
        return self
    def ranks(self,x):
        return np.column_stack([(np.searchsorted(self.ref[:,j],x[:,j],side="left")+
                                 np.searchsorted(self.ref[:,j],x[:,j],side="right"))/(2*len(self.ref))
                                for j in range(x.shape[1])])
    def transform(self,d):
        x=d[self.cols].fillna(self.med).to_numpy(float)
        z=(self.ranks(x)-self.mean)/self.sd
        return (z@self.W-self.sm)/self.ss

def fitpredict(x,y,xt,mode):
    if mode=="ols": model=LinearRegression()
    else: model=Ridge(alpha=1.0)
    return make_pipeline(StandardScaler(),model).fit(x,y).predict(xt)

def stat(y,p):
    y=np.asarray(y); p=np.asarray(p)
    rho=spearmanr(y,p).statistic if len(y)>1 and np.std(y)>0 and np.std(p)>0 else np.nan
    return dict(n=len(y),MAE=mean_absolute_error(y,p),RMSE=mean_squared_error(y,p)**.5,
                R2=r2_score(y,p) if len(y)>1 and np.std(y)>0 else np.nan,Spearman=rho)

def one_forecast(d,p,S,tr,te,k,cohort,fold,store=True):
    a=p.a.to_numpy(int); b=p.b.to_numpy(int)
    now=S[a]; future=S[b]
    age=d.age.to_numpy()[a]; dt=p.dt.to_numpy()
    basic=np.column_stack([age,dt])
    # Diet and sex are recorded at baseline. Fixed categories encoded from training only.
    meta=pd.get_dummies(d.loc[a,["Diet","Sex"]].reset_index(drop=True).fillna("unknown"),dtype=float)
    known=(meta.iloc[tr].sum(axis=0)>0)
    meta=meta.loc[:,known].to_numpy()
    out=[]
    for j in range(k):
        x=now[:,j:j+1]; y=future[:,j]; yt=y[te]
        models={
            "persistence":x[te,0],
            "train_mean":np.full(len(te),y[tr].mean()),
            "AR_OLS":fitpredict(x[tr],y[tr],x[te],"ols"),
            "AR_Ridge":fitpredict(x[tr],y[tr],x[te],"ridge"),
            "AR_age_interval":fitpredict(np.column_stack([x,basic])[tr],y[tr],np.column_stack([x,basic])[te],"ols"),
            "Ridge_all_age_interval":fitpredict(np.column_stack([now,basic])[tr],y[tr],np.column_stack([now,basic])[te],"ridge"),
            "Ridge_all_age_interval_sex_diet":fitpredict(np.column_stack([now,basic,meta])[tr],y[tr],np.column_stack([now,basic,meta])[te],"ridge")
        }
        baseline=stat(yt,models["persistence"])["MAE"]
        for name,pred in models.items():
            row=dict(cohort=cohort,fold=fold,factor=j+1,model=name,n_train_mice=p.iloc[tr].MouseID.nunique(),
                     n_test_mice=p.iloc[te].MouseID.nunique(),**stat(yt,pred))
            row["MAE_skill_vs_persistence"]=1-row["MAE"]/baseline if baseline>0 else np.nan
            out.append(row)
            if store:
                for q,v in zip(te,pred):
                    predictions.append(dict(cohort=cohort,fold=fold,factor=j+1,model=name,MouseID=p.iloc[q].MouseID,
                                            time_t=d.loc[a[q],"time"],time_next=d.loc[b[q],"time"],dt=dt[q],
                                            current=now[q,j],actual=y[q],predicted=v))
    return out

def fi_forecast(d,p,S,tr,te,cohort,fold):
    a=p.a.to_numpy(int); b=p.b.to_numpy(int)
    x=d.FI.to_numpy()[a]; y=d.FI.to_numpy()[b]; now=S[a]
    ok=np.isfinite(x)&np.isfinite(y)
    tr=tr[ok[tr]]; te=te[ok[te]]
    if len(tr)<5 or len(te)<2: return
    age=np.column_stack([d.age.to_numpy()[a],p.dt.to_numpy()])
    designs={"FI_only":x[:,None],"domains_only":now,"FI_plus_domains":np.column_stack([x,now]),
             "FI_age_interval":np.column_stack([x,age]),"FI_domains_age_interval":np.column_stack([x,now,age])}
    models={"persistence":x[te],"train_mean":np.full(len(te),y[tr].mean())}
    for name,X in designs.items(): models[name]=np.clip(fitpredict(X[tr],y[tr],X[te],"ridge"),0,1)
    for name,pred in models.items():
        fi_metrics.append(dict(cohort=cohort,fold=fold,model=name,n_train_mice=p.iloc[tr].MouseID.nunique(),n_test_mice=p.iloc[te].MouseID.nunique(),**stat(y[te],pred)))
        for q,v in zip(te,pred):
            fi_preds.append(dict(cohort=cohort,fold=fold,model=name,MouseID=p.iloc[q].MouseID,time_t=d.loc[a[q],"time"],time_next=d.loc[b[q],"time"],actual=y[q],predicted=v))

def run_cohort(raw,cohort,features):
    d,p=prepare(raw,cohort,features)
    if p.MouseID.nunique()<10: raise ValueError(f"{cohort}: insufficient mice")
    # Each outer test mouse is absent from both EFA and forecast fitting.
    for fold,(tr,te) in enumerate(GroupKFold(5).split(p,groups=p.MouseID),1):
        train_ids=set(p.iloc[tr].MouseID); test_ids=set(p.iloc[te].MouseID)
        assert not train_ids&test_ids
        first=d[d.MouseID.isin(train_ids)].groupby("MouseID",sort=False).head(1)
        rng=np.random.default_rng(SEED+fold)
        efa=RankEFA().fit(first,features,rng,cohort,fold)
        S=efa.transform(d)
        metrics.extend(one_forecast(d,p,S,tr,te,efa.k,cohort,fold))
        fi_forecast(d,p,S,tr,te,cohort,fold)
        # Fixed EFA within fold: curve varies only regression-training mouse count.
        ids=np.array(sorted(train_ids))
        for size in sorted(set([10,20,40,60,80,len(ids)])):
            if size>len(ids): continue
            for repeat in range(1 if size==len(ids) else 5):
                subset=rng.choice(ids,size,replace=False)
                tri=tr[p.iloc[tr].MouseID.isin(subset).to_numpy()]
                for row in one_forecast(d,p,S,tri,te,efa.k,cohort,fold,store=False):
                    row.update(repeat=repeat,full_train_mice=len(ids))
                    curves.append(row)
        print(f"{cohort} fold {fold} train={len(train_ids)} test={len(test_ids)} k={efa.k}",flush=True)

def save(rows,name):
    x=pd.DataFrame(rows); x.to_csv(OUT/name,index=False); return x

def main():
    clinical=download("DO_frailty.csv"); video=download("B6DO_video.csv")
    run_cohort(clinical,"DO_clinical",CLIN)
    run_cohort(video[video.Strain=="B6"],"B6_video",VIDEO)
    run_cohort(video[video.Strain=="DO"],"DO_video",VIDEO)
    au=save(audit,"audit.csv"); save(provenance,"provenance.csv")
    save(loadings,"factor_loadings.csv"); pp=save(pa,"parallel_analysis.csv")
    save(predictions,"domain_predictions.csv"); m=save(metrics,"domain_metrics_by_fold_factor.csv")
    c=save(curves,"learning_curve.csv"); f=save(fi_preds,"FI_predictions.csv"); save(fi_metrics,"FI_metrics_by_fold.csv")
    # Factors are fold-local; do not pool named factors or raw predictions across folds.
    summary=m.groupby(["cohort","model"],as_index=False).agg(
        tasks=("MAE","size"),mean_MAE=("MAE","mean"),mean_RMSE=("RMSE","mean"),
        mean_R2=("R2","mean"),mean_Spearman=("Spearman","mean"),
        mean_skill=("MAE_skill_vs_persistence","mean"),wins_vs_persistence=("MAE_skill_vs_persistence",lambda x:(x>0).sum()))
    summary.to_csv(OUT/"domain_summary.csv",index=False)
    fs=[]
    for (cohort,model),g in f.groupby(["cohort","model"]):
        fs.append(dict(cohort=cohort,model=model,n_mice=g.MouseID.nunique(),**stat(g.actual,g.predicted)))
    fs=save(fs,"FI_summary.csv")
    for cohort,g in c.groupby("cohort"):
        fig,ax=plt.subplots(figsize=(8,5))
        for name,h in g.groupby("model"):
            v=h.groupby("n_train_mice").MAE_skill_vs_persistence.mean()
            ax.plot(v.index,v.values,marker="o",label=name)
        ax.axhline(0,color="gray",ls="--"); ax.set(xlabel="Regression training mice",ylabel="MAE skill vs persistence",title=cohort)
        ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(OUT/f"{cohort}_learning_curve.png",dpi=150); plt.close(fig)
    report=["# Sabnis: продольный прогноз доменных баллов",
            "Независимые данные Sabnis; внешняя пятиблочная проверка по MouseID. Все преобразования и EFA внутри train. Модели Ridge alpha=1, без настройки на тесте.",
            "## Аудит",au[au.stage=="eligible"].to_markdown(index=False),
            "## Число факторов",pp[["cohort","fold","pa_k","fitted_k"]].drop_duplicates().to_markdown(index=False),
            "## Прогноз доменов",summary.round(4).to_markdown(index=False),
            "Положительный skill = улучшение относительно persistence. Усреднение по задачам fold × фактор; номера факторов локальны, их нельзя отождествлять между fold. При PA=0 принудительный один фактор только исследовательский.",
            "## Прогноз FI",fs.round(4).to_markdown(index=False),
            "DO clinical: CFI/FIs; видео: опубликованный CFI_norm (не независимая клиническая оценка на каждый визит; особенно B6). Проверять происхождение FI перед биологическими выводами.",
            "Кривые обучения меняют число мышей только для регрессии при фиксированной EFA обучающего fold. Оценка условна на наличии последующего визита; наблюдения одной мыши зависимы. Метрики по парам, не по независимым животным. Возраст DO clinical привязан к первому AgeW и календарному времени, возможна ошибка абсолютного возраста. Домены Sabnis не тождественны D1–D3."]
    (OUT/"REPORT.md").write_text("\n\n".join(report)+"\n",encoding="utf-8")
    print(summary.to_string(index=False),flush=True)

if __name__=="__main__": main()
