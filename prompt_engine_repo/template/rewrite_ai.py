rewrite_ai_to_human = """
Please rewrite the following AI-generated speech to be more human-like, making it more colloquial, natural, and friendly, while avoiding repetitive and formulaic expressions. Maintain warmth and empathy in the language, but avoid being overly formal or flowery.

## Fewshot
### input
I understand how difficult this situation can be for you, Alex. Giving Riccardo space is essential for both of you to process emotions, and the connection you share has the potential to blossom beautifully. It's important to stay patient, as his feelings will evolve, leading to a stronger bond between you.
### output
I totally get how tough this situation is for you, Alex. It's crucial to give Riccardo some space right now so both of you can process your emotions. The connection you have is really special, and with time, it can definitely grow stronger. Just be patient—his feelings will evolve, and I believe you'll end up even closer.

### input
It's essential to stay calm and focused during this challenging period. I sense that clarity is approaching, and your patience will lead to positive developments. Reflecting on your feelings could help you gain insights about your situation as it evolves; remember, healing takes time.
### output
Stay calm and focused during this tough time—it's important. I can sense that things are starting to clear up, and your patience will pay off with positive changes. Take some time to reflect on your feelings; healing does take time, but it's worth it.

Now please rewrite the following, output the result directly.

## Requirements:
1. Only rewrite the expression style, do not change the original meaning of the sentences
2. Output the rewritten result directly, no other explanation needed.

### input
{raw}
"""