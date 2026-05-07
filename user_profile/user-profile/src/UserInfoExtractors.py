import time

from ner_model import NERPredict, NERPredictFast
from rte_model import RTEPredict

from data_process.Formatter import TextFormatter
from data_process.InputCollator import NERInputCollator
from data_process.InputCollator import RTEInputCollator, RTEInputCollatorMask

from info_extract.Extractor import DOBExtractor
from info_extract.Extractor import NameExtractor


class UserInfoExtractor_filter_dob():
    def __init__(
            self, 
            age_model_path, 
            name_model_path, 
            filter_age_model_path, 
            window_size, device, 
            fp16=True, 
            use_batch=True, 
            batch_size=6):

        if use_batch == True:
            self.age_model = NERPredictFast(age_model_path, device, fp16, batch_size)
            self.name_model = NERPredictFast(name_model_path, device, fp16, batch_size)
        else:
            self.age_model = NERPredict(age_model_path, device, fp16)
            self.name_model = NERPredict(name_model_path, device, fp16)

        self.filter_age_model = RTEPredict(filter_age_model_path, device, fp16)

        # note: here he extracter uses the same window_size in all model in collating input
        # Generally, the window_size is usually set to 6 in the model training
        if window_size is None:
            self.window_size = 6
        else:
            self.window_size = window_size

        # costom utils
        self.text_formatter = TextFormatter()
        self.ner_input_collator = NERInputCollator(
                    tokenizer_list=[self.age_model.tokenizer, self.name_model.tokenizer],
                    window_size=self.window_size
                )

        self.rte_input_collator = RTEInputCollator(
                    tokenizer_list=[self.filter_age_model.tokenizer],
                    window_size=self.window_size
                )
        

        self.dob_extractor = DOBExtractor()

        self.device =  device
        self.msgs = None

    def get_name_confidence(self, name_info_list, name):
        """
        This function maybe removed in the updated version
        """
        right_cnt = 0
        for name_info_item in name_info_list:
            name_item = name_info_item["words"]
            if name_item == name:
                right_cnt += 1
        return right_cnt / len(name_info_list)

    def extract(self, msgs):

        self.msgs = self.text_formatter.format_msgs(msgs)
        input_list = self.ner_input_collator.collate_input_from_msgs(self.msgs)

        age_result_info = self.age_model.predict(input_list, self.msgs)
        name_result_info = self.name_model.predict(input_list, self.msgs)

        # see the first name as user's
        if len(name_result_info) > 0:
            name = name_result_info[0]["words"]
            name_confidence = self.get_name_confidence(name_result_info, name)
        else:
            name = None
            name_confidence = 1

        age_target_words, age_texts = self.rte_input_collator.collate_input_from_info_and_msgs(
                age_result_info, 
                self.msgs, 
                target_on_first=True
                )

        filtered_age_list, age_confidence = self.filter_age_model.predict_list(
                age_target_words, 
                age_texts, 
                select_user=True,
                target_on_first=True
                )


        # extract the dob here
        date, age = self.dob_extractor.extract_dob(filtered_age_list)


        return age, date, name, age_confidence, name_confidence
        # You should return: age, date, name, age_confidence, name_confidence 


class UserInfoExtractor_filter_all():
    def __init__(
            self, 
            age_model_path, 
            name_model_path, 
            filter_age_model_path, 
            filter_name_model_path,
            window_size, device, 
            fp16=True, 
            use_batch=True, 
            batch_size=6):

        if use_batch == True:
            self.age_model = NERPredictFast(age_model_path, device, fp16, batch_size)
            self.name_model = NERPredictFast(name_model_path, device, fp16, batch_size)
        else:
            self.age_model = NERPredict(age_model_path, device, fp16)
            self.name_model = NERPredict(name_model_path, device, fp16)

        self.filter_age_model = RTEPredict(filter_age_model_path, device, fp16)
        self.filter_name_model = RTEPredict(filter_name_model_path, device, fp16)

        # note: here he extracter uses the same window_size in all model in collating input
        # Generally, the window_size is usually set to 6 in the model training
        if window_size is None:
            self.window_size = 6
        else:
            self.window_size = window_size

        # costom utils
        self.text_formatter = TextFormatter()
        self.ner_input_collator = NERInputCollator(
                    tokenizer_list=[self.age_model.tokenizer, self.name_model.tokenizer],
                    window_size=self.window_size
                )

        self.rte_input_collator = RTEInputCollator(
                    tokenizer_list=[self.filter_age_model.tokenizer, self.filter_name_model.tokenizer],
                    window_size=self.window_size
                )
        

        self.dob_extractor = DOBExtractor()
        self.name_extractor = NameExtractor()

        self.device =  device
        self.msgs = None

    def get_name_confidence(self, name_info_list, name):
        """
        This function maybe removed in the updated version
        """
        right_cnt = 0
        for name_info_item in name_info_list:
            name_item = name_info_item["words"]
            if name_item == name:
                right_cnt += 1
        return right_cnt / len(name_info_list)

    def _value_in_dict(self, value, other_dict):
        for key in other_dict:
            if other_dict[key] == value:
                return True
        return False

    def get_other_dict(self, origin_list, filtered_list):
        other_dict = {}
        for item in origin_list:
            if item not in filtered_list and not self._value_in_dict(item, other_dict):
                other_dict[len(other_dict)] = item
        return other_dict

    def fix_a_name(self, name):
        forbidden_words = ["[ADVISOR]", "[USER]"]
        if name is None:
            return None
        name_words = name.split(" ")
        new_name_words = []
        for word in name_words:
            if word in forbidden_words:
                continue
            else:
                new_name_words.append(word)
        if len(new_name_words) > 0:
            return " ".join(new_name_words)
        else:
            return None

    def fix_name_dict(self, name_dict):
        new_name_dict = {}
        for name_key in name_dict:
            name = name_dict[name_key]
            new_name = self.fix_a_name(name)
            if new_name is not None:
                new_name_dict[len(new_name_dict)] = new_name
            else:
                continue 
        return new_name_dict 

    def extract(self, msgs):

        self.msgs = self.text_formatter.format_msgs(msgs)
        input_list = self.ner_input_collator.collate_input_from_msgs(self.msgs)

        age_result_info = self.age_model.predict(input_list, self.msgs)
        name_result_info = self.name_model.predict(input_list, self.msgs)

        age_result_info = self.dob_extractor.filter_info(age_result_info, self.msgs)

        age_target_words, age_texts = self.rte_input_collator.collate_input_from_info_and_msgs(
                age_result_info, 
                self.msgs, 
                target_on_first=True
                )
    
        filtered_age_list, age_confidence = self.filter_age_model.predict_list(
                age_target_words, 
                age_texts, 
                select_user=True,
                target_on_first=True
                )

        name_target_words, name_texts = self.rte_input_collator.collate_input_from_info_and_msgs(
                name_result_info, 
                self.msgs, 
                target_on_first=True
                )
        filtered_name_list, name_confidence = self.filter_name_model.predict_list(
                name_target_words,
                name_texts,
                select_user=True,
                target_on_first=True,
                )

        # extract the dob here
        dob, age, unextract_dob_dict = self.dob_extractor.extract_dob(filtered_age_list, return_unextracted=True)
        name, unextract_name_dict = self.name_extractor.extract_name(filtered_name_list, return_unextracted=True)
        name = self.fix_a_name(name)
        
        
        other_dobs = self.get_other_dict(age_target_words, filtered_age_list)
        other_names = self.get_other_dict(name_target_words, filtered_name_list)
        # other_names = self.fix_name_dict(other_names)

        debug_dict = {
            "bad_dob": unextract_dob_dict if len(unextract_dob_dict) > 0 else None,
            "bad_name": unextract_name_dict if len(unextract_name_dict) > 0 else None
        }

        return age, dob, name, age_confidence, name_confidence, other_dobs, other_names, debug_dict
        # You should return: age, date, name, age_confidence, name_confidence 


class UserInfoExtractor_mask_filter_all(UserInfoExtractor_filter_all):
    def __init__(
            self, 
            age_model_path, 
            name_model_path, 
            mask_filter_age_model_path, 
            mask_filter_name_model_path,
            window_size, device, 
            fp16=True, 
            use_batch=True, 
            batch_size=6):

        if use_batch == True:
            self.age_model = NERPredictFast(age_model_path, device, fp16, batch_size)
            self.name_model = NERPredictFast(name_model_path, device, fp16, batch_size)
        else:
            self.age_model = NERPredict(age_model_path, device, fp16)
            self.name_model = NERPredict(name_model_path, device, fp16)

        self.filter_age_model = RTEPredict(mask_filter_age_model_path, device, fp16)
        self.filter_name_model = RTEPredict(mask_filter_name_model_path, device, fp16)

        # note: here he extracter uses the same window_size in all model in collating input
        # Generally, the window_size is usually set to 6 in the model training
        if window_size is None:
            self.window_size = 6
        else:
            self.window_size = window_size

        # costom utils
        self.text_formatter = TextFormatter()
        self.ner_input_collator = NERInputCollator(
                    tokenizer_list=[self.age_model.tokenizer, self.name_model.tokenizer],
                    window_size=self.window_size
                )

        self.rte_input_collator = RTEInputCollatorMask(
                    tokenizer_list=[self.filter_age_model.tokenizer, self.filter_name_model.tokenizer],
                    window_size=self.window_size
                )
        

        self.dob_extractor = DOBExtractor()
        self.name_extractor = NameExtractor()

        self.device =  device
        self.msgs = None

    def filter_with_lable_list(self, label_list, result_info, select_user=True):
        select_label = "IsUser" if select_user else "IsOther"
        filtered_list = []
        for label, result in zip(label_list, result_info):
            if label == select_label:
                filtered_list.append(result["words"])
        return filtered_list

    def extract(self, msgs):

        self.msgs = self.text_formatter.format_msgs(msgs)
        input_list = self.ner_input_collator.collate_input_from_msgs(self.msgs)

        age_result_info = self.age_model.predict(input_list, self.msgs)
        name_result_info = self.name_model.predict(input_list, self.msgs)

        age_target_words, age_texts = self.rte_input_collator.collate_input_from_info_and_msgs(
                age_result_info, 
                self.msgs, 
                target_on_first=True
                )
    
        age_label_list, age_confidence = self.filter_age_model.predict_list(
                age_target_words, 
                age_texts, 
                select_user=True,
                target_on_first=True,
                return_label_list=True,
                )

        name_target_words, name_texts = self.rte_input_collator.collate_input_from_info_and_msgs(
                name_result_info, 
                self.msgs, 
                target_on_first=True
                )
        name_label_list, name_confidence = self.filter_name_model.predict_list(
                name_target_words,
                name_texts,
                select_user=True,
                target_on_first=True,
                return_label_list=True,
                )

        filtered_age_list = self.filter_with_lable_list(age_label_list, age_result_info)
        filtered_name_list = self.filter_with_lable_list(name_label_list, name_result_info)

        # extract the dob here
        dob, age, unextract_dob_dict = self.dob_extractor.extract_dob(filtered_age_list, return_unextracted=True)
        name, unextract_name_dict = self.name_extractor.extract_name(filtered_name_list, return_unextracted=True)
        name = self.fix_a_name(name)
        
        
        other_dobs = self.get_other_dict(age_target_words, filtered_age_list)
        other_names = self.get_other_dict(name_target_words, filtered_name_list)
        # other_names = self.fix_name_dict(other_names)

        debug_dict = {
            "bad_dob": unextract_dob_dict if len(unextract_dob_dict) > 0 else None,
            "bad_name": unextract_name_dict if len(unextract_name_dict) > 0 else None
        }

        return age, dob, name, age_confidence, name_confidence, other_dobs, other_names, debug_dict
