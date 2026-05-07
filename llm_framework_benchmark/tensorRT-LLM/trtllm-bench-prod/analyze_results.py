#!/usr/bin/env python3
import json
import os
from pathlib import Path
import pandas as pd

# Base directory
base_dir = Path("results/Qwen_Qwen2.5-7B-Instruct")

# Parse directory names to extract parameters
def parse_dir_name(dir_name):
    """Parse directory name like I32_M32_C1 to extract input, max, concurrency"""
    parts = dir_name.split('_')
    input_len = int(parts[0][1:])
    max_len = int(parts[1][1:])
    concurrency = int(parts[2][1:])
    return input_len, max_len, concurrency

# Collect all data
data = {
    'default': [],
    'max_batch_size': [],
    'tensor_parallel': [],
    'pipeline_parallel': [],
    'max_beam_width': [],
    'max_num_tokens': [],
    'max_seq_len': [],
    'kv_cache': []
}

for subdir in sorted(base_dir.iterdir()):
    if not subdir.is_dir():
        continue

    input_len, max_len, concurrency = parse_dir_name(subdir.name)

    # Read default_server.json
    default_file = subdir / "default_server.json"
    if default_file.exists():
        with open(default_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['default'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'config_name': result['config'].get('name', 'default'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read max_batch_size_server.json
    mbs_file = subdir / "max_batch_size_server.json"
    if mbs_file.exists():
        with open(mbs_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['max_batch_size'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'max_batch_size': result['config'].get('max_batch_size'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read max_num_tokens_server.json
    mnt_file = subdir / "max_num_tokens_server.json"
    if mnt_file.exists():
        with open(mnt_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['max_num_tokens'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'max_num_tokens': result['config'].get('max_num_tokens'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read max_seq_len_server.json
    msl_file = subdir / "max_seq_len_server.json"
    if msl_file.exists():
        with open(msl_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['max_seq_len'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'max_seq_len': result['config'].get('max_seq_len'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read kv_cache_config_server.json
    kv_file = subdir / "kv_cache_config_server.json"
    if kv_file.exists():
        with open(kv_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['kv_cache'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'kv_cache_fraction': result['config'].get('kv_cache_fraction'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read pipeline_parallel_size_server.json
    pp_file = subdir / "pipeline_parallel_size_server.json"
    if pp_file.exists():
        with open(pp_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['pipeline_parallel'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'pipeline_parallel_size': result['config'].get('pipeline_parallel_size'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read max_beam_width_server.json
    mbw_file = subdir / "max_beam_width_server.json"
    if mbw_file.exists():
        with open(mbw_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['max_beam_width'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'max_beam_width': result['config'].get('max_beam_width'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

    # Read tensor_parallel_size_server.json
    tp_file = subdir / "tensor_parallel_size_server.json"
    if tp_file.exists():
        with open(tp_file) as f:
            content = json.load(f)
            for result in content['results']:
                data['tensor_parallel'].append({
                    'input_len': input_len,
                    'max_len': max_len,
                    'concurrency': concurrency,
                    'tensor_parallel_size': result['config'].get('tensor_parallel_size'),
                    'avg_latency': result['avg_latency'],
                    'p50_latency': result['p50_latency'],
                    'p90_latency': result['p90_latency'],
                    'p99_latency': result['p99_latency'],
                    'throughput': result['throughput'],
                    'request_throughput': result['request_throughput'],
                    'ttft': result['time_to_first_token']
                })

# Convert to DataFrames
df_default = pd.DataFrame(data['default'])
df_mbs = pd.DataFrame(data['max_batch_size'])
df_tp = pd.DataFrame(data['tensor_parallel'])
df_pp = pd.DataFrame(data['pipeline_parallel'])
df_mbw = pd.DataFrame(data['max_beam_width'])
df_mnt = pd.DataFrame(data['max_num_tokens'])
df_msl = pd.DataFrame(data['max_seq_len'])
df_kv = pd.DataFrame(data['kv_cache'])

print("=" * 80)
print("DEFAULT CONFIGURATION ANALYSIS")
print("=" * 80)
print(f"\nTotal configurations tested: {len(df_default)}")
print(f"\nInput lengths tested: {sorted(df_default['input_len'].unique())}")
print(f"Concurrency levels tested: {sorted(df_default['concurrency'].unique())}")

print("\n--- Performance Summary by Input Length (averaged across all concurrency) ---")
summary_by_input = df_default.groupby('input_len').agg({
    'throughput': ['mean', 'std', 'min', 'max'],
    'avg_latency': ['mean', 'std', 'min', 'max'],
    'ttft': ['mean', 'std']
}).round(2)
print(summary_by_input)

print("\n--- Performance Summary by Concurrency (averaged across all input lengths) ---")
summary_by_concurrency = df_default.groupby('concurrency').agg({
    'throughput': ['mean', 'std', 'min', 'max'],
    'request_throughput': ['mean', 'std', 'min', 'max'],
    'avg_latency': ['mean', 'std', 'min', 'max']
}).round(2)
print(summary_by_concurrency)

print("\n--- Best Throughput Configurations ---")
best_throughput = df_default.nlargest(5, 'throughput')[['input_len', 'max_len', 'concurrency', 'throughput', 'avg_latency', 'ttft']]
print(best_throughput.to_string(index=False))

print("\n--- Lowest Latency Configurations ---")
best_latency = df_default.nsmallest(5, 'avg_latency')[['input_len', 'max_len', 'concurrency', 'throughput', 'avg_latency', 'ttft']]
print(best_latency.to_string(index=False))

print("\n" + "=" * 80)
print("MAX BATCH SIZE ANALYSIS")
print("=" * 80)
print(f"\nTotal configurations tested: {len(df_mbs)}")
print(f"Batch sizes tested: {sorted(df_mbs['max_batch_size'].unique())}")

print("\n--- Performance by Batch Size (C=1, I=32) ---")
sample_mbs = df_mbs[(df_mbs['concurrency'] == 1) & (df_mbs['input_len'] == 32)]
if not sample_mbs.empty:
    print(sample_mbs[['max_batch_size', 'throughput', 'avg_latency', 'ttft']].to_string(index=False))
else:
    print("No data available for this configuration")

print("\n--- Impact of Batch Size on Throughput ---")
mbs_impact = df_mbs.groupby('max_batch_size').agg({
    'throughput': ['mean', 'std'],
    'avg_latency': ['mean', 'std']
}).round(2)
print(mbs_impact)

print("\n" + "=" * 80)
print("TENSOR PARALLEL SIZE ANALYSIS")
print("=" * 80)
print(f"\nTotal configurations tested: {len(df_tp)}")
print(f"Tensor parallel sizes tested: {sorted(df_tp['tensor_parallel_size'].unique())}")

print("\n--- Performance by Tensor Parallel Size (C=1, I=32) ---")
sample_tp = df_tp[(df_tp['concurrency'] == 1) & (df_tp['input_len'] == 32)]
if not sample_tp.empty:
    print(sample_tp[['tensor_parallel_size', 'throughput', 'avg_latency', 'ttft']].to_string(index=False))
else:
    print("No data available for this configuration")

print("\n--- Impact of Tensor Parallelism on Performance ---")
tp_impact = df_tp.groupby('tensor_parallel_size').agg({
    'throughput': ['mean', 'std'],
    'avg_latency': ['mean', 'std'],
    'ttft': ['mean', 'std']
}).round(2)
print(tp_impact)

print("\n--- Speedup from Tensor Parallelism (TP=2 vs TP=1) ---")
tp1_data = df_tp[df_tp['tensor_parallel_size'] == 1]
tp2_data = df_tp[df_tp['tensor_parallel_size'] == 2]
if not tp1_data.empty and not tp2_data.empty:
    print(f"Average throughput with TP=1: {tp1_data['throughput'].mean():.2f} tokens/s")
    print(f"Average throughput with TP=2: {tp2_data['throughput'].mean():.2f} tokens/s")
    print(f"Speedup: {tp2_data['throughput'].mean() / tp1_data['throughput'].mean():.2f}x")
    print(f"\nAverage latency with TP=1: {tp1_data['avg_latency'].mean():.4f}s")
    print(f"Average latency with TP=2: {tp2_data['avg_latency'].mean():.4f}s")
    print(f"Latency reduction: {(1 - tp2_data['avg_latency'].mean() / tp1_data['avg_latency'].mean()) * 100:.1f}%")

print("\n" + "=" * 80)
print("PIPELINE PARALLEL SIZE ANALYSIS")
print("=" * 80)
print(f"\nTotal configurations tested: {len(df_pp)}")
if not df_pp.empty:
    print(f"Pipeline parallel sizes tested: {sorted(df_pp['pipeline_parallel_size'].unique())}")

    print("\n--- Performance by Pipeline Parallel Size (C=1, I=32) ---")
    sample_pp = df_pp[(df_pp['concurrency'] == 1) & (df_pp['input_len'] == 32)]
    if not sample_pp.empty:
        print(sample_pp[['pipeline_parallel_size', 'throughput', 'avg_latency', 'ttft']].to_string(index=False))
    else:
        print("No data available for this configuration")

    print("\n--- Impact of Pipeline Parallelism on Performance ---")
    pp_impact = df_pp.groupby('pipeline_parallel_size').agg({
        'throughput': ['mean', 'std'],
        'avg_latency': ['mean', 'std'],
        'ttft': ['mean', 'std']
    }).round(2)
    print(pp_impact)

    print("\n--- Speedup from Pipeline Parallelism (PP=2 vs PP=1) ---")
    pp1_data = df_pp[df_pp['pipeline_parallel_size'] == 1]
    pp2_data = df_pp[df_pp['pipeline_parallel_size'] == 2]
    if not pp1_data.empty and not pp2_data.empty:
        print(f"Average throughput with PP=1: {pp1_data['throughput'].mean():.2f} tokens/s")
        print(f"Average throughput with PP=2: {pp2_data['throughput'].mean():.2f} tokens/s")
        print(f"Speedup: {pp2_data['throughput'].mean() / pp1_data['throughput'].mean():.2f}x")
        print(f"\nAverage latency with PP=1: {pp1_data['avg_latency'].mean():.4f}s")
        print(f"Average latency with PP=2: {pp2_data['avg_latency'].mean():.4f}s")
        print(f"Latency reduction: {(1 - pp2_data['avg_latency'].mean() / pp1_data['avg_latency'].mean()) * 100:.1f}%")
else:
    print("\nNo pipeline parallel data available")

print("\n" + "=" * 80)
print("MAX BEAM WIDTH ANALYSIS")
print("=" * 80)
print(f"\nTotal configurations tested: {len(df_mbw)}")
if not df_mbw.empty:
    print(f"Beam widths tested: {sorted(df_mbw['max_beam_width'].unique())}")

    print("\n--- Performance by Beam Width (C=1, I=32) ---")
    sample_mbw = df_mbw[(df_mbw['concurrency'] == 1) & (df_mbw['input_len'] == 32)]
    if not sample_mbw.empty:
        print(sample_mbw[['max_beam_width', 'throughput', 'avg_latency', 'ttft']].to_string(index=False))
    else:
        print("No data available for this configuration")

    print("\n--- Impact of Beam Width on Performance ---")
    mbw_impact = df_mbw.groupby('max_beam_width').agg({
        'throughput': ['mean', 'std'],
        'avg_latency': ['mean', 'std']
    }).round(2)
    print(mbw_impact)
else:
    print("\nNo beam width data available")


print("\n" + "=" * 80)
print("KEY INSIGHTS")
print("=" * 80)

# Find optimal configurations
print("\n1. THROUGHPUT OPTIMIZATION:")
optimal_throughput = df_default.loc[df_default['throughput'].idxmax()]
print(f"   Best: {optimal_throughput['throughput']:.2f} tokens/s")
print(f"   Config: Input={optimal_throughput['input_len']}, Concurrency={optimal_throughput['concurrency']}")
print(f"   Latency: {optimal_throughput['avg_latency']:.4f}s, TTFT: {optimal_throughput['ttft']:.4f}s")

print("\n2. LATENCY OPTIMIZATION:")
optimal_latency = df_default.loc[df_default['avg_latency'].idxmin()]
print(f"   Best: {optimal_latency['avg_latency']:.4f}s")
print(f"   Config: Input={optimal_latency['input_len']}, Concurrency={optimal_latency['concurrency']}")
print(f"   Throughput: {optimal_latency['throughput']:.2f} tokens/s, TTFT: {optimal_latency['ttft']:.4f}s")

print("\n3. CONCURRENCY SCALING:")
concurrency_scaling = df_default.groupby('concurrency')['request_throughput'].mean()
print(f"   Request throughput scales from {concurrency_scaling.min():.2f} to {concurrency_scaling.max():.2f} req/s")
print(f"   Scaling factor: {concurrency_scaling.max() / concurrency_scaling.min():.2f}x")

print("\n4. INPUT LENGTH IMPACT:")
input_impact = df_default.groupby('input_len')['throughput'].mean()
print(f"   Throughput decreases as input length increases")
print(f"   I=32: {input_impact.get(32, 0):.2f} tokens/s")
print(f"   I=1024: {input_impact.get(1024, 0):.2f} tokens/s")
if 32 in input_impact.index and 1024 in input_impact.index:
    print(f"   Ratio: {input_impact[32] / input_impact[1024]:.2f}x")

print("\n" + "=" * 80)

# Additional analysis for new parameters
print("\n" + "=" * 80)
print("MAX NUM TOKENS ANALYSIS")
print("=" * 80)
if not df_mnt.empty:
    print(f"\nTotal configurations tested: {len(df_mnt)}")
    print(f"Max num tokens tested: {sorted(df_mnt['max_num_tokens'].unique())}")

    print("\n--- Performance by Max Num Tokens ---")
    mnt_impact = df_mnt.groupby('max_num_tokens').agg({
        'throughput': ['mean', 'std'],
        'avg_latency': ['mean', 'std']
    }).round(2)
    print(mnt_impact)
else:
    print("\nNo max_num_tokens data available")

print("\n" + "=" * 80)
print("MAX SEQ LEN ANALYSIS")
print("=" * 80)
if not df_msl.empty:
    print(f"\nTotal configurations tested: {len(df_msl)}")
    print(f"Max seq len tested: {sorted(df_msl['max_seq_len'].unique())}")

    print("\n--- Performance by Max Seq Len ---")
    msl_impact = df_msl.groupby('max_seq_len').agg({
        'throughput': ['mean', 'std'],
        'avg_latency': ['mean', 'std']
    }).round(2)
    print(msl_impact)
else:
    print("\nNo max_seq_len data available")

print("\n" + "=" * 80)
print("KV CACHE CONFIGURATION ANALYSIS")
print("=" * 80)
if not df_kv.empty:
    print(f"\nTotal configurations tested: {len(df_kv)}")
    print(f"KV cache fractions tested: {sorted(df_kv['kv_cache_fraction'].unique())}")

    print("\n--- Performance by KV Cache Fraction ---")
    kv_impact = df_kv.groupby('kv_cache_fraction').agg({
        'throughput': ['mean', 'std'],
        'avg_latency': ['mean', 'std']
    }).round(2)
    print(kv_impact)
else:
    print("\nNo KV cache data available")

print("\n" + "=" * 80)
print("COMPREHENSIVE SUMMARY")
print("=" * 80)
print("\n5. PIPELINE PARALLEL IMPACT:")
if not df_pp.empty:
    pp_perf = df_pp.groupby('pipeline_parallel_size')['throughput'].mean()
    print(f"   Throughput range: {pp_perf.min():.2f} - {pp_perf.max():.2f} tokens/s")
    print(f"   Optimal pipeline_parallel_size: {pp_perf.idxmax()}")

print("\n6. MAX BEAM WIDTH IMPACT:")
if not df_mbw.empty:
    mbw_perf = df_mbw.groupby('max_beam_width')['throughput'].mean()
    print(f"   Throughput range: {mbw_perf.min():.2f} - {mbw_perf.max():.2f} tokens/s")
    print(f"   Optimal max_beam_width: {mbw_perf.idxmax()}")

print("\n7. MAX NUM TOKENS IMPACT:")
if not df_mnt.empty:
    mnt_perf = df_mnt.groupby('max_num_tokens')['throughput'].mean()
    print(f"   Throughput range: {mnt_perf.min():.2f} - {mnt_perf.max():.2f} tokens/s")
    print(f"   Optimal max_num_tokens: {mnt_perf.idxmax()}")

print("\n8. MAX SEQ LEN IMPACT:")
if not df_msl.empty:
    msl_perf = df_msl.groupby('max_seq_len')['throughput'].mean()
    print(f"   Throughput range: {msl_perf.min():.2f} - {msl_perf.max():.2f} tokens/s")
    print(f"   Optimal max_seq_len: {msl_perf.idxmax()}")

print("\n9. KV CACHE IMPACT:")
if not df_kv.empty:
    kv_perf = df_kv.groupby('kv_cache_fraction')['throughput'].mean()
    print(f"   Throughput range: {kv_perf.min():.2f} - {kv_perf.max():.2f} tokens/s")
    print(f"   Optimal kv_cache_fraction: {kv_perf.idxmax()}")

print("\n" + "=" * 80)
