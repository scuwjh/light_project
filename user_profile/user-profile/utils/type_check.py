"""
for the metrics computation type checking
"""
from typing import Dict, List


def legal_dict(instance: dict):
    key_list = list(instance.keys())
    if len(instance) == 0:
        return True
    if all([(isinstance(key, int) and isinstance(instance[key], str)) for key in key_list]):
        return True
    if all([(isinstance(key, str) and key.isdigit() and isinstance(instance[key], str)) for key in key_list]):
        return True
    return False


def is_comparable_value(value1, value2):
    if isinstance(value1, str) and isinstance(value2, str):
        return True
    elif isinstance(value1, int) and isinstance(value2, int):
        return True
    elif isinstance(value1, float) and isinstance(value2, float):
        return True
    elif value1 is None and value2 is None:
        return True
    else:
        return False


def is_comparable_dict(instance1: dict, instance2: dict):
    # enum compare
    instance_list = [instance1, instance2]
    if not all([isinstance(instance, Dict) for instance in instance_list]):
        return False
    elif not all([legal_dict(instance) for instance in instance_list]):
        return False
    else:
        return True

def is_comparable_item(item1, item2):
    if is_comparable_value(item1, item2):
        return {"compare_type": "value"}
    elif is_comparable_dict(item1, item2):
        return {"compare_type": "dict"}
    else:
        return False

def test():
    pass


if __name__ == "__main__":
    test()
