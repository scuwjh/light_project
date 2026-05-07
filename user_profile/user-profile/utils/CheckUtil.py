class CheckNameUtil():
    def name_in_order(self, order, name):
        for line in order:
            if name in line[1]:
                return True
            else:
                continue
        return False
