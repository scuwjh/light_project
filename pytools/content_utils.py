
def check_question_sentence(string) -> bool:
    contains = [
        "why ", "who ", "what ", "when ", "where", "whose ", "how ", "?",
        "do we ", "do you ", "do they ", "does he ", "does she ",
        "did we ", "did you ", "did they ", "did he ", "did she ", "have we ", "have you ", "have they ",
        "has he ", "has she ", "had we ", "had they ", "had you ", "had he ", "had she ", "may i ",
        "are you ", "are they ", "is he ", "is she ", "was he ", "was she ", "should we ", "should they ", "should he ", "should she ",
    ]
    pattern = [
        "can ", "could ", "would ", "will ", "are ", "were ",
    ]
    lower_str = string.lower()
    for cot in contains:
        if cot in lower_str:
            return True
    for pat in pattern:
        if lower_str.startswith(pat):
            return True
    return False