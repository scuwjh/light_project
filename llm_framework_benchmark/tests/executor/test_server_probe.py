def test_server_probe_parses_models_response():
    from benchmark_core.executor.server_probe import parse_models_response

    payload = {"data": [{"id": "/models/demo"}]}
    result = parse_models_response(payload)

    assert result[0]["id"] == "/models/demo"
