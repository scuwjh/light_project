def test_summarize_startup_failure_returns_oom_line(tmp_path):
    from benchmark_core.executor.log_diagnostics import summarize_startup_failure

    log_path = tmp_path / "server.log"
    log_path.write_text(
        "\n".join(
            [
                "INFO loading model",
                (
                    "torch.OutOfMemoryError: CUDA out of memory. "
                    "Tried to allocate 20.00 MiB."
                ),
                "INFO shutdown",
            ]
        ),
        encoding="utf-8",
    )

    summary = summarize_startup_failure(log_path)

    assert "out of memory" in summary.lower()


def test_summarize_startup_failure_returns_last_non_empty_line(tmp_path):
    from benchmark_core.executor.log_diagnostics import summarize_startup_failure

    log_path = tmp_path / "server.log"
    log_path.write_text(
        "\n".join(
            [
                "",
                "INFO loading model",
                "",
                "RuntimeError: Engine core initialization failed.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    summary = summarize_startup_failure(log_path)

    assert summary == "RuntimeError: Engine core initialization failed."
