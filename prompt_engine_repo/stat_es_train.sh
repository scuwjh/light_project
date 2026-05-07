poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.4.1.jsonl --eval_path  ""
poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.4.jsonl --eval_path  ""
poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.3.4.jsonl --eval_path  ""
poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.3.3.jsonl --eval_path  ""
poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.3.1.jsonl --eval_path  ""
poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.3.2.jsonl --eval_path  ""

poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.3.jsonl --eval_path ./es_data/es_predict_eval_data/es_predict_2.3_eval_temperature_0.9.jsonl.done

poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v2.2.fmtv2.jsonl --eval_path ./es_data/es_predict_eval_data/es_predict_2.2_eval_temperature_0.9.jsonl.done

poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.sft.v1.1.jsonl --eval_path  ""

poetry run python predict_script.py stat_sft_data --path ./release_data/es_predict.dedup.v1.jsonl --eval_path  ""