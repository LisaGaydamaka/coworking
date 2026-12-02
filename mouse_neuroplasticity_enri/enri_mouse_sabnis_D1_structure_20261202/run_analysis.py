#!/usr/bin/env python3
"""Compare shared motor/exploration measurements, not the complete 26-feature D1."""
from pathlib import Path
import urllib.request, hashlib, io
import numpy as np
import pandas as pd
from scipy.stats import rankdata, spearmanr
from scipy.optimize import linear_sum_assignment
from factor_analyzer import FactorAnalyzer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT=Path("results"); OUT.mkdir(exist_ok=True)
P=Path(__file__).resolve().parent.parent
EFA=P/"enri_mouse_neuroplasticity_efa26_robust_validation_rank_scores"/"results"
SOURCE=P/"enri_mouse_neuroplasticity_pca31_processed_drop_7_outlier_states"/"results"/"processed_matrix_31_living.csv"
SRC="600f7bd6b5283ae8c8c8b6b5ec8c1915cfb70047"
URL=f"https://raw.githubusercontent.com/KumarLabJax/DO-vFI-modeling/{SRC}/Data/B6DO_video.csv"
rng=np.random.default_rng(20261202)
MAP={"speed":"Average_speed_OFT","center":"Time_inCenter_OFT","supported":"rear_support","unsupported":"rear_nosupport","distance":"OFT_distance"}
MAIN=list(MAP)[:4]
AUDIT=[]; LOAD=[]; PA=[]; FIT=[]; CMP=[]; PAIRS=[]; BOOT=[]; SUB=[]; PROJ=[]

def corr(x):
    R=np.corrcoef(x,rowvar=False)
    if not np.isfinite(R).all(): raise ValueError("Constant/nonfinite rank feature")
    return (1-1e-8)*R+1e-8*np.eye(R.shape[0])
def ranks(d):
    return np.column_stack([rankdata(d[c].to_numpy(float)) for c in d.columns])
def common_eig(R):
    S=R.copy(); np.fill_diagonal(S,np.clip(1-1/np.maximum(np.diag(np.linalg.pinv(R)),1e-8),0,1))
    return np.linalg.eigvalsh(S)[::-1]
def ev(R): return np.linalg.eigvalsh(R)[::-1]
def count(e,q):
    k=0
    for a,b in zip(e,q):
        if a>0 and a>b:k+=1
        else:break
    return k
def pa(x,tag,cohort):
    R=corr(x); e=ev(R); ec=common_eig(R)
    null=[]; nc=[]
    for _ in range(500):
        Q=corr(np.column_stack([rng.permutation(x[:,j]) for j in range(x.shape[1])]))
        null.append(ev(Q)); nc.append(common_eig(Q))
    q=np.quantile(null,.95,axis=0); qc=np.quantile(nc,.95,axis=0)
    k=count(e,q); kc=count(ec,qc)
    for i in range(len(e)):
        PA.append(dict(panel=tag,cohort=cohort,component=i+1,eigen=e[i],null95=q[i],common_eigen=ec[i],common_null95=qc[i],ordinary_k=k,common_k=kc))
    return k,kc
def fit(R,k):
    m=FactorAnalyzer(n_factors=k,rotation="oblimin" if k>1 else None,method="minres",is_corr_matrix=True)
    m.fit(R); L=m.loadings_.copy(); phi=m.phi_.copy() if m.phi_ is not None else np.eye(k)
    W=np.linalg.pinv(R)@L@phi
    # Positive speed loading fixes one-factor sign; other factors matched by abs congruence.
    for j in range(k):
        i=0 if k==1 else np.argmax(abs(L[:,j]))
        if L[i,j]<0: L[:,j]*=-1; W[:,j]*=-1; phi[j,:]*=-1; phi[:,j]*=-1
    return L,phi,W
def cos(a,b):
    return float(a@b/max(np.linalg.norm(a)*np.linalg.norm(b),1e-12))
def residual(R,L,phi):
    a=R-L@phi@L.T; v=a[np.triu_indices(len(R),1)]
    return float(np.sqrt(np.mean(v*v))),float(np.max(np.abs(v)))
def make_ext(raw,strain,window):
    d=raw[raw.Strain==strain].drop_duplicates().copy()
    d["age"]=pd.to_numeric(d.AgeAtVid,errors="coerce")
    d=d.dropna(subset=["MouseID","age"])
    mp={"speed":"median_speed_cm_per_sec","center":"center_time_secs","supported":f"Rearing_supported_T{window}","unsupported":f"Rearing_unsupported_T{window}","distance":"distance_cm"}
    for c,src in mp.items(): d[c]=pd.to_numeric(d[src],errors="coerce").replace([np.inf,-np.inf],np.nan)
    agg={c:"median" for c in MAP}; agg.update({"Sex":"first","Diet":"first"})
    d=d.groupby(["MouseID","age"],as_index=False).agg(agg).sort_values(["MouseID","age"]).drop_duplicates("MouseID",keep="first")
    return d
def adjust(d,cols):
    a=d.age.to_numpy(float); a=(a-a.mean())/max(a.std(),1e-12)
    z=np.column_stack([a,a*a,a*a*a,pd.get_dummies(d[["Sex","Diet"]].fillna("unknown"),drop_first=True,dtype=float).to_numpy()])
    y=ranks(d[cols]); return y-LinearRegression().fit(z,y).predict(z)
def panel(tag,cols,frames,adjusted=False,boot=200,allow_two=False):
    fits={}; rawx={}
    for cohort,df in frames.items():
        d=df.dropna(subset=cols).copy()
        if adjusted and cohort=="RUDN": continue
        x=adjust(d,cols) if adjusted else ranks(d[cols])
        R=corr(x); rawx[cohort]=x
        k,kc=pa(x,tag,cohort)
        pd.DataFrame(R,index=cols,columns=cols).to_csv(OUT/f"{tag}_{cohort}_correlations.csv")
        AUDIT.append(dict(panel=tag,cohort=cohort,n=len(d),missing_rows=len(df)-len(d),distance_median=d.distance.median(),age_min=d.age.min() if "age" in d else np.nan,age_max=d.age.max() if "age" in d else np.nan))
        for nf in ([1,2] if allow_two else [1]):
            L,phi,W=fit(R,nf); rm,maxr=residual(R,L,phi)
            df_model=int(((len(cols)-nf)**2-(len(cols)+nf))/2)
            FIT.append(dict(panel=tag,cohort=cohort,n=len(d),factors=nf,df_model=df_model,ordinary_PA=k,common_PA=kc,RMSE=rm,max_abs_residual=maxr,min_uniqueness=float(np.min(1-np.diag(L@phi@L.T)))))
            for i,c in enumerate(cols):
                for j in range(nf):
                    LOAD.append(dict(panel=tag,cohort=cohort,k=nf,factor=j+1,feature=c,loading=L[i,j],score_weight=W[i,j]))
            fits[(cohort,nf)]=L
        L=fits[(cohort,1)][:,0]; draws=[]
        for _ in range(boot):
            ii=rng.integers(0,len(x),len(x))
            try:
                # For adjusted panels this resamples the fixed residual ranks.
                rr=corr(x[ii] if adjusted else rankdata(x[ii],axis=0)); l=fit(rr,1)[0][:,0]
                if l@L<0:l=-l
                draws.append(l)
            except (ValueError,np.linalg.LinAlgError): pass
        if not draws: raise RuntimeError(f"No bootstrap fits {tag} {cohort}")
        B=np.array(draws); fits[(cohort,"boot")]=B
        for i,c in enumerate(cols):
            BOOT.append(dict(panel=tag,cohort=cohort,feature=c,loading=L[i],q025=np.quantile(B[:,i],.025),q975=np.quantile(B[:,i],.975),n_boot=len(B)))
    for i,a in enumerate(rawx):
        for b in list(rawx)[i+1:]:
            la=fits[(a,1)][:,0]; lb=fits[(b,1)][:,0]
            A=fits[(a,"boot")]; B=fits[(b,"boot")]
            n=min(len(A),len(B)); v=np.array([cos(A[j],B[j]) for j in range(n)])
            RA=corr(rawx[a]); RB=corr(rawx[b])
            CMP.append(dict(panel=tag,cohort_a=a,cohort_b=b,congruence=cos(la,lb),q025=np.quantile(v,.025),q975=np.quantile(v,.975),correlation_matrix_RMSE=np.sqrt(np.mean((RA[np.triu_indices(len(cols),1)]-RB[np.triu_indices(len(cols),1)])**2))))
            for u in range(len(cols)):
                for w in range(u+1,len(cols)):
                    PAIRS.append(dict(panel=tag,cohort_a=a,cohort_b=b,feature_a=cols[u],feature_b=cols[w],rho_a=RA[u,w],rho_b=RB[u,w],difference=RA[u,w]-RB[u,w]))
            if allow_two:
                X=fits[(a,2)]; Y=fits[(b,2)]; C=np.array([[cos(X[:,u],Y[:,v]) for v in range(2)] for u in range(2)])
                rr,cc=linear_sum_assignment(-abs(C))
                for u,v in zip(rr,cc): SUB.append(dict(panel=tag,cohort_a=a,cohort_b=b,factor_a=u+1,factor_b=v+1,abs_congruence=abs(C[u,v])))
    return fits

def projection(our,base,cols,tag):
    src=our.rename(columns={v:k for k,v in MAP.items()})
    b=base.rename(columns={v:k for k,v in MAP.items()})
    d=b[cols]; r=ranks(d); R=corr(r); L,phi,W=fit(R,1)
    z=[]
    for c in cols:
        arr=np.sort(b[c].to_numpy(float)); rr=rankdata(arr); vals=src[c].to_numpy(float)
        rank=(np.searchsorted(arr,vals,"left")+np.searchsorted(arr,vals,"right")+1)/2
        z.append((rank-rr.mean())/rr.std(ddof=1))
    z=np.column_stack(z); score=z@W[:,0]
    s=src[["mouse_id","week"]].copy(); s["reduced"]=score
    original=pd.read_csv(EFA/"clean133_k3_rank_frozen_scores.csv",dtype={"mouse_id":str})
    s=s.merge(original[["mouse_id","week","D1_score"]],on=["mouse_id","week"],validate="one_to_one")
    for w,g in s.groupby("week"):
        PROJ.append(dict(panel=tag,week=w,n=len(g),rho_with_original_D1=spearmanr(g.reduced,g.D1_score).statistic))
    s.to_csv(OUT/f"{tag}_RUDN_reduced_scores.csv",index=False)

def save(rows,name):
    d=pd.DataFrame(rows); d.to_csv(OUT/name,index=False); return d
def main():
    with urllib.request.urlopen(URL,timeout=60) as f: data=f.read()
    assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()=="b99030c80e35ca0e16c454393b24baff3eec0dbd"
    raw=pd.read_csv(io.BytesIO(data))
    our=pd.read_csv(SOURCE,dtype={"mouse_id":str}); base=our[our.week.eq(0)].copy()
    assert len(base)==54 and base.mouse_id.nunique()==54
    # Main uses 52 non-imputed baseline rows; 54 sensitivity separate.
    baseline=base[base.status.eq("observed")].copy()
    RUDN=baseline.rename(columns={v:k for k,v in MAP.items()})
    ext={s:make_ext(raw,s,5) for s in ["B6","DO"]}
    frames={"RUDN":RUDN,**ext}
    print("Main four comparable proxies (distance excluded)",flush=True)
    panel("main4",MAIN,frames)
    print("Five-proxy panel incl distance, one and two factors",flush=True)
    panel("distance5",list(MAP),frames,allow_two=True)
    panel("main4_all54",MAIN,{"RUDN":base.rename(columns={v:k for k,v in MAP.items()}),**ext},boot=100)
    for window in (20,55):
        panel(f"rear_T{window}",MAIN,{"RUDN":RUDN,**{s:make_ext(raw,s,window) for s in ["B6","DO"]}},boot=100)
    panel("age_sex_diet_adjusted",MAIN,ext,adjusted=True,boot=100)
    # Compare D1's restricted original loading pattern, not full-score weights.
    old=pd.read_csv(EFA/"main26_k3_loadings.csv").set_index("feature")
    weights=pd.read_csv(EFA/"clean133_k3_rank_score_weights.csv").set_index("feature")
    orig=[]
    for c,key in MAP.items(): orig.append(dict(feature=c,original_D1_loading=old.loc[key,"D1"],original_D1_score_weight=weights.loc[key,"D1_weight"]))
    oldtab=save(orig,"original_D1_shared_loadings_weights.csv")
    for tag,cols in [("main4",MAIN),("distance5",list(MAP))]:
        for cohort in frames:
            l=np.array([next(a["loading"] for a in LOAD if a["panel"]==tag and a["cohort"]==cohort and a["k"]==1 and a["feature"]==c) for c in cols])
            ref=old.loc[[MAP[c] for c in cols],"D1"].to_numpy()
            SUB.append(dict(panel=tag,cohort_a="original_D1_restricted_loadings",cohort_b=cohort,factor_a=1,factor_b=1,abs_congruence=abs(cos(ref,l))))
        projection(our,baseline,cols,tag)
    au=save(AUDIT,"audit.csv"); ld=save(LOAD,"loadings_and_weights.csv"); pa=save(PA,"parallel_analysis.csv"); ft=save(FIT,"factor_fit.csv")
    co=save(CMP,"congruence.csv"); save(PAIRS,"correlation_pair_differences.csv"); bt=save(BOOT,"bootstrap_loadings.csv"); sub=save(SUB,"factor_alignment.csv"); pr=save(PROJ,"RUDN_reduced_vs_original_D1.csv")
    fig,axes=plt.subplots(1,3,figsize=(11,4),layout="constrained")
    for ax,c in zip(axes,frames):
        R=pd.read_csv(OUT/f"main4_{c}_correlations.csv",index_col=0)
        im=ax.imshow(R,vmin=-1,vmax=1,cmap="coolwarm"); ax.set_title(c)
        ax.set_xticks(range(len(MAIN)),MAIN,rotation=35,ha="right"); ax.set_yticks(range(len(MAIN)),MAIN)
        for i in range(len(MAIN)):
            for j in range(len(MAIN)): ax.text(j,i,f"{R.iloc[i,j]:.2f}",ha="center",va="center",fontsize=9)
    fig.colorbar(im,ax=axes,shrink=.7); fig.savefig(OUT/"main4_correlation_heatmaps.png",dpi=180); plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,5)); y=np.arange(len(MAIN))
    for j,c in enumerate(frames):
        b=bt[(bt.panel=="main4")&(bt.cohort==c)].set_index("feature").loc[MAIN]
        ax.errorbar(b.loading,y+(j-1)*.18,xerr=[np.maximum(0,b.loading-b.q025),np.maximum(0,b.q975-b.loading)],fmt="o",label=c,capsize=3)
    ax.axvline(0,color="gray"); ax.set_yticks(y,MAIN); ax.set_xlabel("One-factor MINRES loading (bootstrap 95% interval)"); ax.legend(); fig.tight_layout(); fig.savefig(OUT/"main4_loadings.png",dpi=180); plt.close(fig)
    def table(d):return d.round(4).to_markdown(index=False)
    report=["# Эксперимент 1. Внешняя проверка структуры двигательного домена D1",
            "Исходная матрица РУДН: 54 baseline (основной анализ 52 observed); Sabnis — один первый видеовизит на мышь отдельно B6 и DO. Не объединяем популяции. DOI 10.1007/s11357-025-01583-z. Использованы оригинальные CSV с проверкой Git blob.",
            "## Сопоставление признаков",table(oldtab),
            "Прокси не эквивалентны: средняя vs медианная скорость, время в центре, показатели стоек T5/T20/T55. Дистанция исключена из основного анализа из-за различий масштаба/протокола и возвращена в чувствительности. Нельзя переносить коэффициенты без калибровки.",
            "## Выборка",table(au[au.panel.isin(["main4","distance5"])]),
            "## Однофакторная и двухфакторная структура",table(ft[ft.panel.isin(["main4","distance5"])]),
            "Для p=4 двухфакторная EFA недоидентифицирована (df=-1); поэтому 2 фактора только разведочно на панели p=5 (df=1), даже если PA предлагает 2. PA: 500 перестановок, обычные и SMC common-factor eigenvalues. Принудительный k=1 диагностический, не доказательство одного фактора.",
            "## Нагрузки основного анализа",table(bt[bt.panel=="main4"]),
            "## Сходство структур",table(co),
            "Tucker congruence (cosine) с ориентированием по скорости; bootstrap 95% интервалы описательные, не тест инвариантности. Остатки после возраста/пола/питания в Sabnis — чувствительность, bootstrap условен на фиксированной коррекции; возраст РУДН неизвестен. Дистанция и стойки не полностью сопоставимы; высокий cosine сам по себе не доказывает идентичность структур.",
            "## Сопоставление с исходной структурой D1",table(sub),
            "## Упрощённый домен РУДН и исходный D1",table(pr),
            "Корреляции на тех же мышах, не независимая валидация. Упрощённый домен построен на baseline наблюдениях, ранговая шкала заморожена. Полная исходная формула использует 26 признаков; здесь только общая часть, поэтому исходные коэффициенты не заменяем. Факторные нагрузки и веса расчёта баллов — разные величины.",
            "## Ограничения","Выводы описательные. Ни одна внешняя выборка не содержит все 26 показателей. Sabnis сильно различается по возрасту и протоколу; остаточная коррекция не гарантирует устранения смешения. Проверка структуры не доказывает прогнозную или биологическую ценность. Низкая размерность панелей ограничивает проверку многомерной структуры. Не меняем первоначальный D1 по этому эксперименту автоматически."]
    (OUT/"REPORT.md").write_text("\n\n".join(report)+"\n",encoding="utf-8")
    print(ft[ft.panel.isin(["main4","distance5"])].to_string(index=False),flush=True)
if __name__=="__main__":main()
