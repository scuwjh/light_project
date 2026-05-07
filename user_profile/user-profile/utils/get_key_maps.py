from rich.console import Console


class KeyMap():
    def __init__(self, target_dict):
        self.target_dict = target_dict
        self.key_maps = []
        self.console = Console()

    def is_value_type(self, key_chain, new_key):
        key_chain.append(new_key)
        item = self.target_dict
        for key in key_chain:
            item = item[key]
        if isinstance(item, str) or isinstance(item, int) or isinstance(item, float) or item is None:
            return True
        else:
            return False

    def expand_key(self, key_chain, key_to_expand, end=True):
        key_chain.append(key_to_expand)
        if end:
            key_chain.append("[END]")
        self.key_maps.append(key_chain)

    def _get_key_maps(self, target_dict, key_chain=[]):
        for key in target_dict:
            if self.is_value_type(key_chain.copy(), key):
                self.expand_key(key_chain.copy(), key, end=True)
            else:
                new_key_chain = key_chain.copy()
                new_key_chain.append(key)
                self._get_key_maps(target_dict[key], new_key_chain)

    def get_key_maps(self, target_dict, key_chain=[]):
        self._get_key_maps(target_dict, key_chain.copy())
        self.console.print("**"*20)
        self.console.print(self.key_maps)
        self.console.print("**"*20)
        return self.key_maps

test_metrics_dict = {
    "dob": {
        "year": 1999,
        "month": 10,
        "day": 10,
        "label": {
            "hah": 1
        }
    },
    "name": "Jacky",
    "age": 19
}

def test():
    keymap = KeyMap(test_metrics_dict)
    keymap.get_key_maps(test_metrics_dict, key_chain=[])


if __name__ == "__main__":
    test()
