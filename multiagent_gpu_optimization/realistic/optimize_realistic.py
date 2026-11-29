"""Real-hardware illustrative example; reuse the parent exact CTMC solver."""
from fractions import Fraction as F
from pathlib import Path
from itertools import product
import sys
import csv
sys.set_int_max_str_digits(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import optimize as solver

# All memory and effective work in GiB; speeds in GiB/s.
# 3090, 5090; 70% of published DRAM bandwidth (a scenario assumption).
solver.C = tuple(F(b * 10**9, 2**30) * F(7, 10) for b in (936, 1792))
solver.V_full = (F(24)-2, F(32)-2)  # usable before loading weights
solver.weights = tuple(F(p*2, 2**30) for p in (7610000000, 14700000000))
# BF16 KV bytes/token = 2(K,V)*layers*KV heads*head dimension*2 bytes.
L = (32768, 12288)
omega = (2*28*4*128*2, 2*48*8*128*2)
solver.cache = tuple(F(l*w, 2**30) for l,w in zip(L,omega))
solver.model = (0,0,1,1,1,1,1,1)
output = (64,64,512,256,64,512,256,64)
prefill_equivalent = (256,256,128,128,128,128,128,128)
# Approximate effective memory traffic: weight + reserved KV read per
# generated token, plus prefill expressed as weight-read equivalents.
solver.work = tuple((solver.weights[m]+solver.cache[m])*o+solver.weights[m]*e
                    for m,o,e in zip(solver.model,output,prefill_equivalent))
solver.R = (1,0)
solver.lam = F(1,300)
solver.epsilon = F(1,10)
solver.routes = (((-1,F(1,5)),(1,F(4,5))), ((2,F(3,5)),(5,F(2,5))),
                 ((3,F(1)),), ((4,F(1)),), ((2,F(1,5)),(-1,F(4,5))),
                 ((6,F(1)),), ((7,F(1)),), ((5,F(1,5)),(-1,F(4,5))))
# Explicitly check route probabilities and resource dimensions.
assert all(sum(p for _,p in row)==1 for row in solver.routes)

def main():
    dest=Path(__file__).resolve().parent
    rows=[]
    for groups in product([(0,),(1,),(0,1)],repeat=2):
        label=lambda s: '{'+','.join(str(g+1) for g in s)+'}'
        name=' / '.join(map(label,groups))
        V=tuple(solver.V_full[g]-sum(solver.weights[m]/len(groups[m])
                 for m in range(2) if g in groups[m]) for g in range(2))
        r=solver.evaluate(groups)
        row=dict(placement=name,free_GPU1_GiB=float(V[0]),free_GPU2_GiB=float(V[1]),
                 states=0,T='',P_loss='',P_in='',T_exact='',P_loss_exact='',status='memory infeasible')
        if r is not None:
            n,T,P,Pin=r
            row.update(states=n,T=float(T),P_loss=float(P),P_in=float(Pin),
                       T_exact=str(T),P_loss_exact=str(P),status='feasible' if P<=solver.epsilon else 'loss infeasible')
        rows.append(row)
        print(name,row['states'],row['T'],row['P_loss'],row['status'],flush=True)
    valid=[r for r in rows if r['states']]
    feasible=[r for r in valid if r['status']=='feasible']
    best=min(feasible,key=lambda r:F(r['T_exact'])) if feasible else None
    with (dest/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    print('BEST',best and {k:best[k] for k in ('placement','states','T','P_loss','P_in')},flush=True)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,4.7))
    bars=ax.bar([r['placement'] for r in valid],[r['T'] for r in valid])
    for bar,r in zip(bars,valid):
        if r['status']!='feasible': bar.set_hatch('//'); bar.set_alpha(.45)
        if r is best: bar.set_edgecolor('black'); bar.set_linewidth(2)
        ax.text(bar.get_x()+bar.get_width()/2,bar.get_height(),
                f"{r['T']:.2f} s\nLoss {100*r['P_loss']:.2f}%",ha='center',va='bottom',fontsize=10)
    ax.set_ylabel('Mean sojourn time, s'); ax.set_xlabel('GPU sets G1 / G2')
    ax.set_title('RTX 3090 + RTX 5090 | Qwen2.5 7B + 14B')
    ax.set_ylim(0,max(r['T'] for r in valid)*1.23)
    fig.tight_layout(); fig.savefig(dest/'placement.png',dpi=180); plt.close(fig)
if __name__=='__main__': main()
