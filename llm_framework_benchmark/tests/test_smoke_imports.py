def test_benchmark_core_importable():
    import benchmark_core

    assert benchmark_core is not None


def test_progress_module_importable():
    from benchmark_core.executor.progress import TerminalProgressBar

    assert TerminalProgressBar is not None
