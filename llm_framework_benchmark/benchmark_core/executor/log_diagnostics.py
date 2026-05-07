import argparse
from pathlib import Path


OOM_PATTERNS = (
    "out of memory",
    "cuda out of memory",
    "torch.outofmemoryerror",
    "torch.acceleratorerror: cuda error: out of memory",
)


def summarize_startup_failure(log_file: str | Path) -> str:
    log_path = Path(log_file)
    if not log_path.exists():
        return "startup failed; log file not found"

    lines = [
        line.strip()
        for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        if line.strip()
    ]
    if not lines:
        return "startup failed; log file is empty"

    for line in reversed(lines):
        lowered = line.lower()
        if any(pattern in lowered for pattern in OOM_PATTERNS):
            return line

    for line in reversed(lines):
        lowered = line.lower()
        if "error" in lowered or "exception" in lowered or "runtimeerror" in lowered:
            return line

    return lines[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description="提取服务启动失败日志摘要")
    parser.add_argument("--log-file", required=True, help="服务日志文件路径")
    args = parser.parse_args()
    print(summarize_startup_failure(args.log_file))


if __name__ == "__main__":
    main()
