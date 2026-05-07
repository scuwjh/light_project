"""Zodiac sign detection utilities"""

import re


def contains_zodiac(text: str) -> bool:
    """
    检测文本中是否包含星座名称

    Args:
        text: 待检测的文本

    Returns:
        bool: 如果包含星座名称返回True，否则返回False
    """
    signs = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
    ]
    # 常用简写
    abbrevs = ["Ari", "Tau", "Gem", "Can", "Leo", "Vir",
               "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis"]

    pattern = r'\b(?:' + '|'.join(map(re.escape, signs + abbrevs)) + r')\b'
    return bool(re.search(pattern, text, flags=re.I))
