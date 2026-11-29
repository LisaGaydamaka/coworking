# Two-GPU placement: hardware-grounded example

Two real GPUs, two real model architectures, hypothetical document-processing workload. This is a calculation with the exact stationary CTMC, NOT a measured inference benchmark.

## Hardware and model parameters
- GPU 1: RTX 3090, nominal 24 GiB VRAM, 936 GB/s peak memory bandwidth.
- GPU 2: RTX 5090, nominal 32 GiB VRAM, 1792 GB/s peak memory bandwidth.
- Reserve 2 GiB per GPU for non-KV runtime overhead (assumed). We use 70% of peak DRAM bandwidth as an effective rate in the memory-traffic-equivalent work model (assumed).
- Qwen2.5-7B-Instruct: 7.61 billion parameters, 28 layers, 4 KV heads, head size 128.
- Qwen2.5-14B-Instruct: 14.7 billion parameters, 48 layers, 8 KV heads, head size 128.
- BF16 weights and KV: two bytes per scalar. Approximate full weight size: 15.22 and 29.4 decimal GB. KV bytes per token: 57344 and 196608, respectively.
- Equal TP sharding of weights, KV and work. No interconnect costs, replication, dynamic batching or unused compute redistribution are modeled.

## Workload assumptions
Agents 1,2 use the 7B model with 32768 reserved context tokens (long-document filtering and routing); agents 3–8 use 14B with 12288 tokens (condensed analysis and response). KV per request is 1.75 / 2.25 GiB. Generated token counts by agent: (64,64,512,256,64,512,256,64). Prefill assumed equivalent to 256 weight reads for 7B and 128 for 14B. Mean effective work = (weight GiB + reserved KV GiB) * output tokens + weight GiB * prefill equivalents. This is a simplified proxy for memory traffic and prefill, not FLOPs nor a measured speed. Actual throughput/latency needs calibration on the hardware and serving engine. Arrival rate 1/300 s^-1 (12 requests/hour), queue limits (1,0) for small no-backlog scenario, alpha=0.2, beta=0.6, delta1=delta2=0.2. Loss threshold 10% at any stage. Minimize mean residence time of admitted requests, including those lost internally. Only placements vary.

## Reproducibility
Run bash run.sh. Reuses the parent exact rational CTMC solver, which checks normalization, balance and traffic conservation. results.csv includes all 9 placements, free VRAM after weights and reserve, and exact rational metrics. placement.png and run.log are generated in this folder. Previous experiment unchanged.

## Sources
- https://www.nvidia.com/en-us/geforce/graphics-cards/30-series/rtx-3090-3090ti/
- https://www.nvidia.com/en-us/geforce/graphics-cards/50-series/rtx-5090/
- https://www.tomshardware.com/pc-components/gpus/nvidia-geforce-rtx-5090-review
- https://huggingface.co/Qwen/Qwen2.5-7B-Instruct
- https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/blob/main/config.json
- https://huggingface.co/Qwen/Qwen2.5-14B-Instruct
- https://huggingface.co/Qwen/Qwen2.5-14B-Instruct/blob/main/config.json
