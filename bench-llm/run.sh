python src/dataset_factory.py baseline -o data/datasets/d1_baseline.jsonl
python src/dataset_factory.py sweep -o data/datasets/d2_length_sweep.jsonl
python src/dataset_factory.py roleplay -o data/datasets/d4_roleplay_prefix.jsonl
python src/dataset_factory.py manifest --data-dir data/datasets/
python src/log_converter.py analyze --input ../flip_data/pk.dpo.n5.fsft.24b.6k.nischay.s50w_175.120w_pk175.2603.v1.5.s1m.r1.wsft.3.e1.jsonl
python src/log_converter.py roleplay --input ../flip_data/pk.dpo.n5.fsft.24b.6k.nischay.s50w_175.120w_pk175.2603.v1.5.s1m.r1.wsft.3.e1.jsonl --output data/datasets/pk.dpo.n5.fsft.24b.6k.nischay.s50w_175.120w_pk175.2603.v1.5.s1m.r1.wsft.3.e1.jsonl --max-output-tokens 72
python src/orchestrator.py --plan configs/flip_12b_plan.yaml 
python dashboard/server.py  --results-dir results/
