"""测试 LLM 调用日志记录功能"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory


from relic_backend.llm.logger import LLMCallLogger


def test_llm_call_logger_basic():
    """测试基本的日志记录功能"""
    with TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "test_llm_calls.jsonl"
        logger = LLMCallLogger(log_file)

        # 记录一次成功的调用
        logger.log_call(
            call_type="complete",
            gpt_type=1,
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.7,
            max_tokens=100,
            response_format=None,
            api_version="v1",
            enable_search=False,
            response_content="Hi there!",
            reasoning_content=None,
            raw_response={"choices": [{"message": {"content": "Hi there!"}}]},
        )

        # 验证日志文件存在
        assert log_file.exists()

        # 读取并验证日志内容
        with log_file.open("r", encoding="utf-8") as f:
            lines = f.readlines()
            assert len(lines) == 1

            log_entry = json.loads(lines[0])
            assert log_entry["call_type"] == "complete"
            assert log_entry["request"]["gpt_type"] == 1
            assert log_entry["request"]["messages"][0]["content"] == "Hello"
            assert log_entry["response"]["content"] == "Hi there!"
            assert log_entry["error"] is None


def test_llm_call_logger_stream():
    """测试流式调用的日志记录"""
    with TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "test_llm_calls.jsonl"
        logger = LLMCallLogger(log_file)

        # 记录一次流式调用
        logger.log_call(
            call_type="stream_complete",
            gpt_type=2,
            messages=[{"role": "user", "content": "Tell me a story"}],
            temperature=0.9,
            max_tokens=500,
            response_format=None,
            api_version="v1",
            enable_search=True,
            response_content="Once upon a time...",
        )

        # 验证日志内容
        with log_file.open("r", encoding="utf-8") as f:
            log_entry = json.loads(f.readline())
            assert log_entry["call_type"] == "stream_complete"
            assert log_entry["request"]["enable_search"] is True
            assert log_entry["response"]["content"] == "Once upon a time..."


def test_llm_call_logger_error():
    """测试错误情况的日志记录"""
    with TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "test_llm_calls.jsonl"
        logger = LLMCallLogger(log_file)

        # 记录一次失败的调用
        logger.log_call(
            call_type="complete",
            gpt_type=1,
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.7,
            max_tokens=100,
            response_format=None,
            api_version="v1",
            enable_search=False,
            response_content="",
            error="Connection timeout",
        )

        # 验证错误信息被记录
        with log_file.open("r", encoding="utf-8") as f:
            log_entry = json.loads(f.readline())
            assert log_entry["error"] == "Connection timeout"
            assert log_entry["response"]["content"] == ""


def test_llm_call_logger_multiple_calls():
    """测试多次调用的日志记录"""
    with TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "test_llm_calls.jsonl"
        logger = LLMCallLogger(log_file)

        # 记录多次调用
        for i in range(3):
            logger.log_call(
                call_type="complete",
                gpt_type=1,
                messages=[{"role": "user", "content": f"Message {i}"}],
                temperature=0.7,
                max_tokens=100,
                response_format=None,
                api_version="v1",
                enable_search=False,
                response_content=f"Response {i}",
            )

        # 验证所有调用都被记录
        with log_file.open("r", encoding="utf-8") as f:
            lines = f.readlines()
            assert len(lines) == 3

            for i, line in enumerate(lines):
                log_entry = json.loads(line)
                assert log_entry["request"]["messages"][0]["content"] == f"Message {i}"
                assert log_entry["response"]["content"] == f"Response {i}"
