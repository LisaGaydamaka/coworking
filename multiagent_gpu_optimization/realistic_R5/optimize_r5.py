"""R1=R2=5: exhaustive placements, exact lumping and regenerative bounds."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import csv, sys
import numpy as np
from scipy.sparse import csr_matrix
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'realistic'))
import optimize_realistic as baseline
s=baseline.solver
# Symmetric branches 3/6, 4/7, 5/8: identical work, resources and lumped routes.
model=(0,0,1,1,1)
work=s.work[:5]
assert s.work[2:5]==s.work[5:8]
routes=(((-1,F(1,5)),(1,F(4,5))),((2,F(1)),),((3,F(1)),),((4,F(1)),),((2,F(1,5)),(-1,F(4,5))))
R=(5,5)
lam=s.lam
cut=7  # evaluation cutoff, NOT a change to the physical queue capacities
v=[F(0)]*5
v[2]=(work[2]+work[3]+work[4])/F(4,5)
v[4]=work[4]+F(1,5)*v[2]
v[3]=work[3]+v[4]
v[1]=work[1]+v[2]
v[0]=work[0]+F(4,5)*v[1]
drift=min(s.C)-lam*v[0]
assert drift>0

def evaluate(groups):
    V=tuple(s.V_full[g]-sum(s.weights[m]/len(groups[m]) for m in range(2) if g in groups[m]) for g in range(2))
    B=tuple(tuple(s.cache[m]/len(groups[m]) if g in groups[m] else F(0) for g in range(2)) for m in range(2))
    if any(B[m][g]>V[g] for m in range(2) for g in range(2)):
        return None
    caps=[int(min(V[g]/B[m][g] for g in range(2) if B[m][g]>0)) for m in range(2)]
    allowed={(a,b) for a,b in product(range(caps[0]+1),range(caps[1]+1)) if all(a*B[0][g]+b*B[1][g]<=V[g] for g in range(2))}
    maxN=max(a+b for a,b in allowed)+sum(R)
    dedicated=not(set(groups[0])&set(groups[1]))
    def admit(n,q,new):
        n=list(n);q=list(q);h=len(q)
        if new is not None:q.append(new)
        a,b=n[0]+n[1],sum(n[2:])
        while q:
            ok0=(a+1,b) in allowed;ok1=(a,b+1) in allowed
            k=next((k for k,i in enumerate(q) if (ok0 if model[i]==0 else ok1)),None)
            if k is None:break
            i=q.pop(k);n[i]+=1
            if model[i]==0:a+=1
            else:b+=1
            if k<h:h-=1
        lost=False
        if new is not None and len(q)>h and sum(model[i]==model[new] for i in q)>R[model[new]]:
            q.pop();lost=True
        if dedicated:q.sort(key=lambda i:model[i])
        return (tuple(n),tuple(q)),lost
    def tail_bound(x):
        n,q=x
        N=sum(n)+len(q)
        w=sum(n[i]*v[i] for i in range(5))+sum(v[i] for i in q)
        t=w/drift
        return t,N+lam*t
    empty=((0,)*5,());init,_=admit(*empty,0)
    states=[init]; index={init:0}; indptr=[0];cols=[];vals=[]; rewards=[];tail=[]
    rates={}
    for x in states:
        n,q=x;N=sum(n)+len(q);a=n[0]+n[1];b=sum(n[2:]);key=(a,b)
        if key not in rates:
            ng=[sum((a,b)[m] for m in range(2) if g in groups[m]) for g in range(2)]
            rates[key]=tuple(len(groups[m])*min(s.C[g]/ng[g] for g in groups[m])/work[i] if (a,b)[m] else F(0) for i,m in enumerate(model))
        y,lost=admit(n,q,0);events=[(y,lam,not lost,lost)]
        for i,ni in enumerate(n):
            if not ni:continue
            nn=list(n);nn[i]-=1
            for j,p in routes[i]:
                y,lost=admit(nn,q,None if j==-1 else j)
                events.append((y,ni*rates[key][i]*p,False,lost))
        r=sum(e[1] for e in events)
        rA=rL=rOverflow=tailtime=tailloss=F(0);row={}
        for y,rate,adm,lost in events:
            z=rate/r;rA+=z*adm;rL+=z*lost
            if y==empty:continue
            if sum(y[0])+len(y[1])>cut:
                bt,bl=tail_bound(y)
                tailtime+=z*bt;tailloss+=z*bl;rOverflow+=z
            else:
                if y not in index:index[y]=len(states);states.append(y)
                j=index[y];row[j]=row.get(j,F(0))+z
        cols.extend(row);vals.extend(map(float,row.values()));indptr.append(len(cols))
        rewards.append(tuple(map(float,(1/r,N/r,rA,rL,lam/r,tailtime,tailloss,rOverflow))))
        tail.append(tuple(map(float,tail_bound(x))))
    ns=len(states)
    P=csr_matrix((np.array(vals),np.array(cols,dtype=np.int32),np.array(indptr,dtype=np.int32)),shape=(ns,ns)).T.tocsr()
    rewards=np.array(rewards);tail=np.array(tail)
    p=np.zeros(ns);p[0]=1;occup=np.zeros(ns);it=0
    while p.sum()>1e-13 and it<3000:
        occup+=p;p=P@p;it+=1
    # All coefficients are formed as exact fractions before conversion.
    # Enclose nonnegative floating-point path sums: at each matvec a term has
    # at most maxdegree+2 elementary rounded operations; occupation and dots
    # add at most it+2*ns operations. Use a conservative relative envelope.
    d=int(np.diff(P.indptr).max())
    opcount=(it+1)*(d+4)+2*ns+100
    eta=F(2*opcount,2**53)
    assert eta<F(1,100)
    tiny=F(1,10**100) # dominates possible binary64 subnormal absolute errors here
    def enclosure(z):
        f=F(float(z))
        return max(F(0),(f-tiny)/(1+eta)),(f+tiny)/(1-eta)
    t,n,a,l,o,bt,bl,ov=map(enclosure,occup@rewards)
    rt,rl=map(enclosure,p@tail)
    tailtime=bt[1]+rt[1];tailloss=bl[1]+rl[1]
    # One initial admitted/offered arrival per regenerative cycle.
    # Before absorption reward is a lower bound. After overflow or unfinished
    # paths, expected busy duration <= remaining work / drift.
    Tlo=n[0]/(1+a[1]+lam*tailtime)
    Thi=(n[1]+maxN*tailtime)/(1+a[0])
    Plo=l[0]/(1+o[1]+lam*tailtime)
    Phi=min(F(1),(l[1]+tailloss)/(1+o[0]))
    def lower(f):return float(np.nextafter(float(f),-np.inf)) if f else 0.
    def upper(f):return float(np.nextafter(float(f),np.inf))
    return dict(states=ns,cut=cut,iterations=it,max_population=maxN,
                T_lo=lower(Tlo),T_hi=upper(Thi),P_loss_lo=lower(Plo),P_loss_hi=upper(Phi),
                overflow_probability_upper=upper(ov[1]),tail_time_upper=upper(tailtime),
                roundoff_relative_bound=float(eta),
                status='feasible' if Phi<=s.epsilon else ('loss infeasible' if Plo>s.epsilon else 'undecided'))

def main():
    dest=Path(__file__).resolve().parent
    rows=[]
    for groups in product([(0,),(1,),(0,1)],repeat=2):
        name=' / '.join('{'+','.join(str(g+1) for g in sub)+'}' for sub in groups)
        r=evaluate(groups)
        row=dict(placement=name,states=0,status='memory infeasible') if r is None else dict(placement=name,**r)
        rows.append(row);print(row,flush=True)
    valid=[r for r in rows if r['states']]
    feasible=[r for r in valid if r['status']=='feasible']
    best=min(feasible,key=lambda r:r['T_hi'])
    certified=all(r is best or r['status']=='loss infeasible' or best['T_hi']<r['T_lo'] for r in valid)
    assert certified
    print('CERTIFIED GLOBAL OPTIMUM',best,flush=True)
    fields=['placement','states','cut','iterations','max_population','T_lo','T_hi','P_loss_lo','P_loss_hi','overflow_probability_upper','tail_time_upper','roundoff_relative_bound','status']
    with (dest/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    mid=[(r['T_lo']+r['T_hi'])/2 for r in valid]
    err=[(r['T_hi']-r['T_lo'])/2 for r in valid]
    fig,ax=plt.subplots(figsize=(8,4.7))
    bars=ax.bar([r['placement'] for r in valid],mid,yerr=err,capsize=4)
    for bar,r,t in zip(bars,valid,mid):
        if r is best:bar.set_edgecolor('black');bar.set_linewidth(2)
        ax.text(bar.get_x()+bar.get_width()/2,t+0.6,f"{t:.3f} s",ha='center')
    ax.set_ylabel('Mean sojourn time, s');ax.set_xlabel('GPU sets G1 / G2')
    ax.set_title('RTX 3090 + RTX 5090 | R1 = R2 = 5')
    ax.set_ylim(0,max(mid)*1.17);fig.tight_layout();fig.savefig(dest/'placement.png',dpi=180);plt.close(fig)

if __name__=='__main__':main()
