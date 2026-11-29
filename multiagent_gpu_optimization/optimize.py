from fractions import Fraction as F
from itertools import combinations, product
from pathlib import Path
import csv

# GPU numbers and agents are zero-based internally.
C = (F(3), F(5))
V_full = (F(7), F(8))
weights = (F(2), F(2))
cache = (F(4), F(4))  # total KV cache per request, by model
model = (0, 0, 1, 0, 0, 1, 0, 0)
work = tuple(map(F, (1, 1, 4, 1, 1, 4, 1, 1)))
R = (1, 0)
lam = F(1, 10)
epsilon = F(1, 10)
# -1 represents a normal exit, not a lost request.
routes = (((-1,F(1,5)),(1,F(4,5))), ((2,F(3,5)),(5,F(2,5))),
          ((3,F(1)),), ((4,F(1)),), ((2,F(1,5)),(-1,F(4,5))),
          ((6,F(1)),), ((7,F(1)),), ((5,F(1,5)),(-1,F(4,5))))


def evaluate(groups):
    V = tuple(V_full[g] - sum(weights[m]/len(groups[m]) for m in range(2) if g in groups[m]) for g in range(2))
    B = tuple(tuple(cache[model[i]]/len(groups[model[i]]) if g in groups[model[i]] else F(0) for g in range(2)) for i in range(8))
    if min(V)<0 or any(B[i][g]>V[g] for i in range(8) for g in range(2)):
        return None
    def admit(n,q,new):
        n=list(n); q=list(q); h=len(q)
        if new is not None: q.append(new)
        used=[sum(n[i]*B[i][g] for i in range(8)) for g in range(2)]
        while True:
            k=next((k for k,i in enumerate(q) if all(used[g]+B[i][g]<=V[g] for g in range(2))),None)
            if k is None: break
            i=q.pop(k); n[i]+=1
            for g in range(2): used[g]+=B[i][g]
            if k<h: h-=1
        lost=False
        if new is not None and len(q)>h and sum(model[i]==model[new] for i in q)>R[model[new]]:
            q.pop(); lost=True
        return (tuple(n),tuple(q)),lost
    empty=((0,)*8,()); states=[empty]; index={empty:0}; Q=[]; losses=[]
    for x in states:
        n,q=x; row={}; loss_in=F(0); loss_int=F(0); out=F(0)
        def add(y,r):
            if y not in index: index[y]=len(states); states.append(y)
            j=index[y]; k=index[x]
            if j!=k: row[j]=row.get(j,F(0))+r
        y,lost=admit(n,q,0); add(y,lam); loss_in=lam*lost
        ng=[sum(n[i] for i in range(8) if g in groups[model[i]]) for g in range(2)]
        for i,ni in enumerate(n):
            if not ni: continue
            rate=ni*len(groups[model[i]])*min(C[g]/ng[g] for g in groups[model[i]])/work[i]
            nn=list(n); nn[i]-=1
            for j,p in routes[i]:
                y,lost=admit(nn,q,None if j==-1 else j); add(y,rate*p)
                loss_int+=rate*p*lost
                if j==-1: out+=rate*p
        Q.append(row); losses.append((loss_in,loss_int,out))
    # Exact Schur elimination, descending number in system (block ordering).
    # Off-diagonal generator representation; diagonals are negative row sums.
    order=sorted(range(1,len(states)),key=lambda k:(sum(states[k][0])+len(states[k][1]),k),reverse=True)
    Q0=[row.copy() for row in Q]; remaining=set(range(len(states))); saved=[]
    for k in order:
        exit_rate=sum(Q[k].values(),F(0)); assert exit_rate>0
        incoming={i:Q[i].pop(k)/exit_rate for i in remaining if i!=k and k in Q[i]}
        for i,factor in incoming.items():
            for j,r in Q[k].items():
                if j!=i: Q[i][j]=Q[i].get(j,F(0))+factor*r
        remaining.remove(k); saved.append((k,incoming))
    p=[F(0)]*len(states); p[0]=F(1)
    for k,incoming in reversed(saved): p[k]=sum(p[i]*f for i,f in incoming.items())
    s=sum(p); p=[v/s for v in p]; assert all(v>=0 for v in p)
    balance=[-p[i]*sum(row.values(),F(0)) for i,row in enumerate(Q0)]
    for i,row in enumerate(Q0):
        for j,r in row.items(): balance[j]+=p[i]*r
    assert not any(balance) and sum(p)==1
    a,b,out=(sum(p[i]*losses[i][k] for i in range(len(p))) for k in range(3))
    assert a+b+out==lam
    N=sum(p[i]*(sum(n)+len(q)) for i,(n,q) in enumerate(states))
    return len(states),N/(lam-a),(a+b)/lam,a/lam


def main():
    subsets=[s for k in (1,2) for s in combinations(range(2),k)]
    rows=[]
    for groups in product(subsets,repeat=2):
        label=lambda s: '{'+','.join(str(g+1) for g in s)+'}'
        name=' / '.join(map(label,groups)); result=evaluate(groups)
        if result is None:
            rows.append(dict(placement=name,states=0,T='',P_loss='',P_in='',T_exact='',P_loss_exact='',status='memory infeasible')); continue
        n,T,P,Pin=result
        rows.append(dict(placement=name,states=n,T=float(T),P_loss=float(P),P_in=float(Pin),T_exact=str(T),P_loss_exact=str(P),status='feasible' if P<=epsilon else 'loss infeasible'))
    feasible=[r for r in rows if r['status']=='feasible']
    best=min(feasible,key=lambda r:F(r['T_exact'])) if feasible else None
    dest=Path(__file__).parent
    with (dest/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    for r in rows: print(r['placement'],r['states'],r['T'],r['P_loss'],r['status'],flush=True)
    print('BEST',best and {k:best[k] for k in ('placement','states','T','P_loss','P_in')},flush=True)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    valid=[r for r in rows if r['states']]
    fig,ax=plt.subplots(figsize=(9,4.8))
    bars=ax.bar([r['placement'] for r in valid],[r['T'] for r in valid])
    for bar,r in zip(bars,valid):
        if r['status']!='feasible': bar.set_hatch('//'); bar.set_alpha(.45)
        if r is best: bar.set_edgecolor('black'); bar.set_linewidth(2)
        ax.text(bar.get_x()+bar.get_width()/2,bar.get_height(),f"{r['T']:.3f}",ha='center',va='bottom',fontsize=8)
    ax.set_ylabel('Mean sojourn time, s'); ax.set_xlabel('GPU sets G1 / G2'); ax.set_title('Exhaustive search (hatching: loss > 10%; black outline: optimum)')
    ax.tick_params(axis='x',rotation=25); ax.set_ylim(0,max(r['T'] for r in valid)*1.15); fig.tight_layout(); fig.savefig(dest/'placement.png',dpi=180); plt.close(fig)

if __name__=='__main__': main()
