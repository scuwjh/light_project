import os
from nanovllm import LLM, SamplingParams
from transformers import AutoTokenizer


def main():
    # 模型路径，expanduser()将~展开为绝对路径
    path = "/data/public/models/Qwen3-0.6B"
    # 加载分词器，用于应用chat_template
    tokenizer = AutoTokenizer.from_pretrained(path)
    # 初始化推理引擎。禁用CUDA graph, 以eager模式运行。张量并行度为1，只用一张GPU
    llm = LLM(path, enforce_eager=True, tensor_parallel_size=1)

    sampling_params = SamplingParams(temperature=0.6, max_tokens=256)
    # 定义原始用户输入str，尚未格式化为chat格式
    prompts = [
        "introduce yourself",
        "list all prime numbers within 100",
    ]
    # 对每条prompt应用chat template
    prompts = [
        tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
        )
        for prompt in prompts
    ]
    # llm批量推理
    outputs = llm.generate(prompts, sampling_params)
    # 遍历输入和输出，!r调用repr()，显示转移字符
    for prompt, output in zip(prompts, outputs):
        print("\n")
        print(f"Prompt: {prompt!r}")
        print(f"Completion: {output['text']!r}")


if __name__ == "__main__":
    main()
