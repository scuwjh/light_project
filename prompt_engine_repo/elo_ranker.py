class EloRanker:
    def __init__(self, k_factor=32):
        self.ratings = {}  # 存储每个text的评分
        self.k_factor = k_factor  # 评分变化系数，默认32
        
    def add_text(self, text_id, initial_rating=1500):
        """初始化text的评分"""
        if text_id not in self.ratings:
            self.ratings[text_id] = initial_rating
            
    def expected_score(self, rating_a, rating_b):
        """计算预期得分"""
        return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))
    
    def update_rating(self, text_a, text_b, result):
        """
        更新评分
        result: 1 (a胜), 0.5 (平局), 0 (a负)
        """
        # 如果text不存在，先初始化
        self.add_text(text_a)
        self.add_text(text_b)
        
        # 计算预期得分
        expected_a = self.expected_score(self.ratings[text_a], self.ratings[text_b])
        expected_b = self.expected_score(self.ratings[text_b], self.ratings[text_a])
        
        # 更新评分
        self.ratings[text_a] += self.k_factor * (result - expected_a)
        self.ratings[text_b] += self.k_factor * ((1 - result) - expected_b)
    
    def get_rankings(self):
        """返回排序后的结果"""
        return sorted(self.ratings.items(), key=lambda x: x[1], reverse=True)

# 使用示例
def main():
    elo = EloRanker(k_factor=32)
    
    comparisons = [
        ("text1", "text2", 1),    # text1 胜 text2
        ("text2", "text3", 0.5),  # text2 平 text3
        ("text1", "text3", 0),    # text1 负 text3
    ]
    
    for text_a, text_b, result in comparisons:
        elo.update_rating(text_a, text_b, result)
    
    rankings = elo.get_rankings()
    
    print("最终排名和评分:")
    for text_id, rating in rankings:
        print(f"{text_id}: {rating:.2f}")

if __name__ == "__main__":
    main()