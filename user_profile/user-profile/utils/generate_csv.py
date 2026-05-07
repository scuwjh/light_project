class CSVGenerator():
    def get_value_from_dict(self, key_map, target_dict):
        item = target_dict
        for key in key_map:
            if key == "[END]":
                break
            else:
                item = item[key]
        return item

    def get_csv_from_metrics_mode(self, key_maps, target_dict):
        api_info_discription_dict = {
            "eval": ["eval"],
            "main": ["main"],
        }
        api_info_value_dict = {
            "eval": ["eval"],
            "main": ["main"],
        }
        metrics_discription = {
            "version_info": ["version-info"],
            "target_value": ["target_value"],
        }
        metrics_dict = {
            "TP": ["TP"],
            "FP": ["FP"],
            "FN": ["FN"],
            "TN": ["TN"],
            "precision": ["precision"],
            "recall": ["recall"],
            "F1": ["F1"],
            "acc": ["acc"],
        }

        for key_map in key_maps:
            item_value = self.get_value_from_dict(key_map, target_dict)

            if key_map[0] == "metrics":
                if metrics_discription["target_value"][-1] != key_map[-3]:
                    metrics_discription["version_info"].append(key_map[-4])
                    metrics_discription["target_value"].append(key_map[-3])
                metrics_dict[key_map[-2]].append(item_value)
            elif key_map[0] == "conf":
                api_info_discription_dict[key_map[1]].append(key_map[2])
                api_info_value_dict[key_map[1]].append(item_value)
        return api_info_discription_dict, api_info_value_dict, metrics_discription, metrics_dict
            

    def generate_from_key_maps(self, key_maps, target_dict, mode="metrics"):
        if mode == "metrics":
            return self.get_csv_from_metrics_mode(key_maps, target_dict)
