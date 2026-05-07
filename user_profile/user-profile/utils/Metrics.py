import copy

from rich.console import Console
from tqdm import tqdm

from .type_check import is_comparable_item


class NameCompare():
    def name_is_same(self, name_a, name_b):
        name_a = name_a.lower()
        name_b = name_b.lower()
        if name_a == name_b:
            return True
        elif name_a in name_b or name_b in name_a:
            return True
        else:
            return False

    def name_in_list(self, name_a, name_list):
        if name_a in name_list:
            return True
        for name_b in name_list:
            if self.name_is_same(name_a, name_b):
                return True
        return False


class Metrics():
    def get_value_from_map(self, target_dict, key_map):
        value = target_dict
        for key in key_map:
            if isinstance(key, str):
                value = value[key]
        return value

    def key_map_to_metrics_key(self, key_map):
        return "-".join(key_map[:-1])

    def get_add_up_dict_value(self, pred, true):
        add_up_key = None
        add_up_dict = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
        if isinstance(pred, str) and pred is not None and true is not None and self.name_compare.name_is_same(pred, true):
            add_up_key = "TP"
        elif isinstance(pred, int) and isinstance(true, int) and true == pred:
            add_up_key = "TP"
        elif pred is not None and pred != true:
            add_up_key = "FP"
        elif pred is None and true is not None:
            add_up_key = "FN"
        elif pred is None and true is None:
            add_up_key = "TN"

        add_up_dict[add_up_key] = 1
        return add_up_dict
        
    def get_add_up_dict_dict(self, pred_dict, true_dict):
        true_list = []
        for true_key in true_dict:
            true_list.append(true_dict[true_key])

        add_up_dict = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}

        true_index_list = []

        for pred_key in pred_dict:
            pred = pred_dict[pred_key]
            found_flag = False
            for true_index, true in enumerate(true_list):
                if self.name_compare.name_is_same(pred, true):
                    if not found_flag:
                        add_up_dict["TP"] += 1
                    if (true_index not in true_index_list):
                        true_index_list.append(true_index)
                    found_flag = True
            if not found_flag:
                add_up_dict["FP"] += 1

        FN_cnt = len(true_list) - len(true_index_list)
        add_up_dict["FN"] += FN_cnt
        return add_up_dict


class MetricsUtil(Metrics):
    """
    The format of the two items for metrics must be type of dictionary.
    The endpoin of the items must be type: {int, str, list, dict with integer key}
    """
    def __init__(self, result_list, true_list, forbidden_list=None):
        self.name_compare = NameCompare()
        self.console = Console()
        self.result_list =  result_list
        self.true_list = true_list
        self.key_maps = []

        if forbidden_list is None:
            self.forbidden_list = []
        else:
            self.forbidden_list = forbidden_list

        self.get_key_maps(self.result_list[0], self.result_list[0])
        self.filter_key_maps()
        self.console.print(self.key_maps)

        self.metrics_dict = {}
        self.init_metrics_dict()

    def cut_diff(self, dict1, dict2):
        key_list1 = list(dict1.keys())
        key_list2 = list(dict2.keys())
        common_list = list(set(key_list1) & set(key_list2))
        for key in dict1:
            if not key in common_list:
                dict1.pop(key)
        for key in dict2:
            if not key in common_list:
                dict2.pop(key)
        return dict1, dict2

    def add_key(self, key_up, key):
        for key_map in self.key_maps:
            if key_up == key_map[-1]:
                new_key_map = copy.deepcopy(key_map)
                new_key_map.append(key)
                self.key_maps.append(new_key_map)

    def get_key_maps(self, result_dict, true_dict, key_up=None):
        comparable_item_type = is_comparable_item(result_dict, true_dict)
        if comparable_item_type:
            return comparable_item_type
        else:
            result_dict, true_dict = self.cut_diff(result_dict, true_dict)
            for key in result_dict:

                if key in self.forbidden_list:
                    continue

                if key_up is None and [key] not in self.key_maps:
                    self.key_maps.append([key])
                elif key_up is not None: 
                    self.add_key(key_up, key)

                map_type = self.get_key_maps(result_dict[key], true_dict[key], key)

                if map_type:
                    self.key_maps[-1].append(map_type)

    def filter_key_maps(self):
        new_key_maps = []
        for key_map in self.key_maps:
            if isinstance(key_map[-1], dict):
                new_key_maps.append(key_map)
        self.key_maps = new_key_maps

    def init_metrics_dict(self):
        empty_metrics = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
        for key_map in self.key_maps:
            metrics_key = self.key_map_to_metrics_key(key_map)
            self.metrics_dict[metrics_key] = copy.deepcopy(empty_metrics)

    def compute_metrics(self):
        for result_dict, true_dict in zip(self.result_list, self.true_list):
            for key_map in self.key_maps:
                metrics_key = self.key_map_to_metrics_key(key_map)

                pred = self.get_value_from_map(result_dict, key_map)
                true = self.get_value_from_map(true_dict, key_map)
                if key_map[-1]["compare_type"] == "value":
                    add_up_dict = self.get_add_up_dict_value(pred, true)
                else:
                    add_up_dict = self.get_add_up_dict_dict(pred, true)

                for key in add_up_dict:
                    add_up_value = add_up_dict[key]
                    self.metrics_dict[metrics_key][key] += add_up_value

        for key_map in self.key_maps:
            metrics_key = self.key_map_to_metrics_key(key_map)
            TP = self.metrics_dict[metrics_key]["TP"]
            FP = self.metrics_dict[metrics_key]["FP"]
            FN = self.metrics_dict[metrics_key]["FN"]
            TN = self.metrics_dict[metrics_key]["TN"]

            if (TP + FP) != 0:
                precision = TP / (TP + FP)
            else:
                precision = None

            if (TP + FN) != 0:
                recall = TP / (TP + FN)
            else:
                recall = None

            if precision is not None and recall is not None and (precision !=0 or recall != 0):
                F1 = (2 * precision * recall) / (precision + recall)
            else:
                F1 = None

            if (TP + FP + FN + TN) != 0:
                acc = (TP + TN) / (TP + FP + FN + TN)
            else:
                acc = None

            self.metrics_dict[metrics_key]["precision"] = precision
            self.metrics_dict[metrics_key]["recall"] = recall 
            self.metrics_dict[metrics_key]["F1"] = F1
            self.metrics_dict[metrics_key]["acc"] = acc

        return self.metrics_dict
