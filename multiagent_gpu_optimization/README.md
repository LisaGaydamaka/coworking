# Exact GPU placement optimization

Eight agents, two models, two heterogeneous GPUs. Only the nonempty GPU sets G1 and G2 vary. Exhaustive search evaluates all nine configurations. Fixed illustrative inputs: GPU speeds (3,5) work units/s; VRAM (7,8) GiB; model weights (2,2) GiB; KV cache per request (4,4) GiB; agent-to-model mapping (1,1,2,1,1,2,1,1); mean work (1,1,4,1,1,4,1,1); queue limits (1,0); arrival rate 0.1/s; alpha=0.2, beta=0.6, delta1=delta2=0.2. No reserved overhead. Equal sharding, per-GPU PS and synchronized TP bottleneck. Loss limit 0.10 (including internal losses). Objective: mean sojourn of accepted requests, including internally lost requests.

Exact rational Schur elimination of the finite CTMC in descending occupancy order, with exact stationary balance and traffic conservation checks. No simulation or numerical tolerance is used to choose the optimum. Decimal outputs and plotting are rounded. Run `bash run.sh`. Outputs: results.csv (exact fractions and decimals), placement.png, run.log.

Local reference result: G1={2}, G2={1,2}; T=1.4150554950799439 s, loss=0.08574206615151116; 29 states. Five placements pass both memory and loss constraints. Unconstrained memory-feasible configurations are also reported.
