# Benchmark Prompts

This directory contains prompt files used for benchmarking TensorRT-LLM server performance.

## File Format

Prompts should be in ChatML format (`.chatml`) or plain text (`.txt`) files.

### ChatML Format Example

```
<|im_start|>system
You are a helpful AI assistant.<|im_end|>
<|im_start|>user
What is the capital of France?<|im_end|>
<|im_start|>assistant
```

## Usage

The benchmark scripts will automatically:
1. Load all `.chatml` and `.txt` files from this directory
2. Tokenize them using the specified tokenizer
3. Cycle through the prompts for concurrent requests

## Adding Custom Prompts

Simply add your `.chatml` or `.txt` files to this directory. The scripts will automatically discover and use them.

## Sample Prompts

- `sample_short.chatml` - Short conversation (< 50 tokens)
- `sample_medium.chatml` - Medium conversation (50-200 tokens)
- `sample_long.chatml` - Long conversation (> 200 tokens)
