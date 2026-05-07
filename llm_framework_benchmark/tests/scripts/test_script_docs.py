import subprocess
from pathlib import Path


def test_vllm_script_files_exist():
    expected_paths = [
        Path("scripts/prepare/generate_mixed_ws11_ws101.sh"),
        Path("scripts/prepare/generate_fixed_concurrency_plans.sh"),
        Path("scripts/vllm/create_vllm_env.sh"),
        Path("scripts/vllm/find_available_port.sh"),
        Path("scripts/vllm/probe_data_parallel_balancing.py"),
        Path("scripts/vllm/run_experiment_matrix.sh"),
        Path("scripts/vllm/run_experiment_matrix_compressor_models.sh"),
        Path("configs/datasets/default_matrix.txt"),
        Path("configs/serve/default_matrix.txt"),
        Path("configs/serve/compressor_models_matrix.txt"),
        Path("configs/serve/tp2.args"),
        Path("configs/serve/pp2.args"),
        Path("configs/serve/fsft_tp2.args"),
        Path("configs/serve/fsft_pp2.args"),
        Path("configs/serve/fsft_tp2_fp8.args"),
        Path("configs/serve/fsft_pp2_fp8.args"),
        Path("configs/serve/sft24b_tp2.args"),
        Path("configs/serve/sft24b_pp2.args"),
        Path("configs/serve/sft24b_tp2_fp8.args"),
        Path("configs/serve/sft24b_pp2_fp8.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_single.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_dp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_pp2.args"),
        Path("configs/plans/default_matrix.txt"),
    ]

    for path in expected_paths:
        assert path.exists(), f"Missing script: {path}"


def test_vllm_run_scripts_have_valid_bash_syntax():
    script_paths = [
        Path("scripts/prepare/generate_mixed_ws11_ws101.sh"),
        Path("scripts/prepare/generate_fixed_concurrency_plans.sh"),
        Path("scripts/vllm/find_available_port.sh"),
        Path("scripts/vllm/run_experiment_matrix.sh"),
        Path("scripts/vllm/run_experiment_matrix_compressor_models.sh"),
    ]

    for path in script_paths:
        subprocess.run(["bash", "-n", str(path)], check=True)


def test_matrix_script_passes_gpu_metrics_to_analysis():
    script_path = Path("scripts/vllm/run_experiment_matrix.sh")

    content = script_path.read_text(encoding="utf-8")

    assert "--gpu-metrics-jsonl" in content
    assert "--dataset-jsonl" in content
    assert "DATASET_LIST_FILE" in content
    assert "SERVE_LIST_FILE" in content
    assert "benchmark_core.executor.log_diagnostics" in content


def test_dp_probe_script_hits_completions_and_metrics():
    script_path = Path("scripts/vllm/probe_data_parallel_balancing.py")

    content = script_path.read_text(encoding="utf-8")

    assert "/completions" in content
    assert "/metrics" in content
    assert "ThreadPoolExecutor" in content


def test_default_serve_matrix_contains_eight_configs():
    serve_list_path = Path("configs/serve/default_matrix.txt")

    lines = [
        line.strip()
        for line in serve_list_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    assert len(lines) == 8
    assert "configs/serve/fsft_tp2.args" in lines
    assert "configs/serve/fsft_pp2.args" in lines
    assert "configs/serve/fsft_tp2_fp8.args" in lines
    assert "configs/serve/fsft_pp2_fp8.args" in lines
    assert "configs/serve/sft24b_tp2.args" in lines
    assert "configs/serve/sft24b_pp2.args" in lines
    assert "configs/serve/sft24b_tp2_fp8.args" in lines
    assert "configs/serve/sft24b_pp2_fp8.args" in lines


def test_compressor_serve_matrix_contains_eighteen_configs():
    serve_list_path = Path("configs/serve/compressor_models_matrix.txt")

    lines = [
        line.strip()
        for line in serve_list_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    assert len(lines) == 18
    assert "configs/serve/compressor_fsft_w4a16_awq_tp2.args" in lines
    assert "configs/serve/compressor_fsft_w4a16_awq_pp2.args" in lines
    assert "configs/serve/compressor_fsft_w4a16_awq_single.args" in lines
    assert "configs/serve/compressor_fsft_w4a16_awq_dp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_fp8_tp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_fp8_pp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_fp8_single.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_fp8_dp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_int8_tp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_int8_pp2.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_int8_single.args" in lines
    assert "configs/serve/compressor_fsft_w8a8_int8_dp2.args" in lines
    assert "configs/serve/compressor_sft24b_w4a16_awq_tp2.args" in lines
    assert "configs/serve/compressor_sft24b_w4a16_awq_pp2.args" in lines
    assert "configs/serve/compressor_sft24b_w8a8_fp8_tp2.args" in lines
    assert "configs/serve/compressor_sft24b_w8a8_fp8_pp2.args" in lines
    assert "configs/serve/compressor_sft24b_w8a8_int8_tp2.args" in lines
    assert "configs/serve/compressor_sft24b_w8a8_int8_pp2.args" in lines


def test_compressor_serve_args_do_not_force_quantization():
    serve_paths = [
        Path("configs/serve/compressor_fsft_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_single.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_dp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_pp2.args"),
    ]

    for path in serve_paths:
        content = path.read_text(encoding="utf-8")
        assert "--quantization" not in content


def test_compressor_single_serve_args_do_not_set_tp_or_pp():
    serve_paths = [
        Path("configs/serve/compressor_fsft_w4a16_awq_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_single.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_single.args"),
    ]

    for path in serve_paths:
        content = path.read_text(encoding="utf-8")
        assert "--tensor-parallel-size" not in content
        assert "--pipeline-parallel-size" not in content


def test_compressor_dp2_serve_args_use_data_parallel_only():
    serve_paths = [
        Path("configs/serve/compressor_fsft_w4a16_awq_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_dp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_dp2.args"),
    ]

    for path in serve_paths:
        content = path.read_text(encoding="utf-8")
        assert "--data-parallel-size 2" in content
        assert "--tensor-parallel-size" not in content
        assert "--pipeline-parallel-size" not in content


def test_compressor_tp_pp_serve_args_keep_parallel_flags():
    serve_paths = [
        Path("configs/serve/compressor_fsft_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_fsft_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_fsft_w8a8_int8_pp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_tp2.args"),
        Path("configs/serve/compressor_sft24b_w4a16_awq_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_fp8_pp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_tp2.args"),
        Path("configs/serve/compressor_sft24b_w8a8_int8_pp2.args"),
    ]

    for path in serve_paths:
        content = path.read_text(encoding="utf-8")
        assert (
            "--pipeline-parallel-size 2" in content
            or "--tensor-parallel-size 2" in content
        )


def test_compressor_matrix_script_reuses_default_dataset_and_plan_lists():
    script_path = Path("scripts/vllm/run_experiment_matrix_compressor_models.sh")

    content = script_path.read_text(encoding="utf-8")

    assert 'SERVE_LIST_FILE="configs/serve/compressor_models_matrix.txt"' in content
    assert 'DATASET_LIST_FILE="configs/datasets/default_matrix.txt"' in content
    assert 'PLAN_LIST_FILE="configs/plans/default_matrix.txt"' in content
    assert 'run_experiment_matrix.sh' not in content


def test_prepare_mix_script_contains_default_ratios():
    script_path = Path("scripts/prepare/generate_mixed_ws11_ws101.sh")

    content = script_path.read_text(encoding="utf-8")

    assert "--mix 8:2" in content
    assert "--mix 7:3" in content
    assert "--mix 5:5" in content
    assert "--request-count 5000" in content
    assert "--request-count 50000" not in content
    assert 'REQUEST_COUNT="${REQUEST_COUNT:-50000}"' not in content
    command = "poetry run python -m benchmark_core.prepare.mix_window_sources"
    assert content.count(command) == 3


def test_prepare_fixed_plan_script_contains_four_concurrency_values():
    script_path = Path("scripts/prepare/generate_fixed_concurrency_plans.sh")

    content = script_path.read_text(encoding="utf-8")

    assert "--fixed-concurrency 8" in content
    assert "--fixed-concurrency 16" in content
    assert "--fixed-concurrency 32" in content
    assert "--fixed-concurrency 64" in content


def test_default_dataset_matrix_contains_n5000_entries():
    dataset_list_path = Path("configs/datasets/default_matrix.txt")

    lines = [
        line.strip()
        for line in dataset_list_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    assert lines == [
        "ws11_ws101_r8_2_n5000",
        "ws11_ws101_r7_3_n5000",
        "ws11_ws101_r5_5_n5000",
    ]
