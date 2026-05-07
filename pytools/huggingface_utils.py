from copy import deepcopy
from collections import Counter

import torch
import logging
import numpy as np
from transformers import Trainer
from datasets import concatenate_datasets
from torch.utils.data import Dataset, DataLoader
from transformers.trainer_callback import TrainerCallback
from transformers.trainer_utils import IntervalStrategy
from transformers.data.data_collator import DataCollator, DataCollatorWithPadding, default_data_collator

from .tools import cprint

import os


class SamplerState:
    def __init__(self, dataset_size):
        self.reset(dataset_size)

    def reset(self, dataset_size):
        self.indices = list(range(dataset_size))
        self.used_indices = set()

    def sample(self, num_samples, replace):
        if replace or num_samples > len(self.indices) - len(self.used_indices):
            cprint("reset used indices")
            self.reset(len(self.indices))

        available_indices = list(set(self.indices) - self.used_indices)
        selected_indices = np.random.choice(available_indices, num_samples, replace=False)
        self.used_indices.update(selected_indices)
        return selected_indices

    def __len__(self):
        return len(self.indices)


class MyTrainerGpt2(Trainer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sampler_states = {}
        self.data_collator = DataCollatorWithPadding(self.tokenizer, padding=False, return_tensors="pt")

    def select_data_by_label(self, epoch, label2max_samples: dict, not_repeat_column: list = []):
        np.random.seed(epoch)

        selected_datasets = []
        for label, max_samples in label2max_samples.items():
            if label not in self.sampler_states:
                # 过滤出当前标签的数据
                label_dataset_lens = sum([label == i for i in self.train_dataset['label']])
                # 初始化状态
                self.sampler_states[label] = SamplerState(label_dataset_lens)

            # 选择是否重复采样
            replace = label in not_repeat_column
            # 获取选中的样本索引
            selected_indices = self.sampler_states[label].sample(max_samples, replace)
            # 选择数据
            selected_dataset = self.train_dataset.filter(lambda item: item['label'] == label).select(selected_indices)
            selected_datasets.append(selected_dataset)

        # 合并选中的数据集
        combined_dataset = concatenate_datasets(selected_datasets)
        # 打乱数据集
        shuffled_dataset = combined_dataset.shuffle(seed=epoch)

        logging.info("epoch dataset shuffle ")
        cprint("eeeeeeeeeeeeeeeeeepoch shuffle!")
        return shuffled_dataset

    def get_train_dataloader(self):
        epoch = self.state.epoch or 0
        epoch = int(epoch)

        self.label_name2max_samples = {"bad": 2000, "normal": 8000, "request": 4000}
        label2max_samples = {
            self.model.config.label2id[key]: value for key, value in self.label_name2max_samples.items()
        }
        selected_train_dataset = self.select_data_by_label(
            epoch, label2max_samples
        )
        selected_train_dataset = self._remove_unused_columns(selected_train_dataset, description="training")
        return DataLoader(
            selected_train_dataset,
            batch_size=self.args.train_batch_size,
            collate_fn=self.data_collator,
            shuffle=False, # keep index
        )


class MyTrainer(Trainer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sampler_states = {}
        self.data_collator = DataCollatorWithPadding(self.tokenizer, padding=True, max_length=512, return_tensors="pt")

    def select_data_by_label(self, epoch, label2max_samples: dict, not_repeat_column: list = []):
        epoch = int(epoch)
        np.random.seed(epoch)

        selected_datasets = []
        for label, max_samples in label2max_samples.items():
            if label not in self.sampler_states:
                # 过滤出当前标签的数据
                label_dataset_lens = sum([label == i for i in self.train_dataset['label']])
                # 初始化状态
                self.sampler_states[label] = SamplerState(label_dataset_lens)

            # 选择是否重复采样
            replace = label in not_repeat_column
            # 获取选中的样本索引
            selected_indices = self.sampler_states[label].sample(
                min(max_samples, len(self.sampler_states[label])),
                replace
            )
            # 选择数据
            selected_dataset = self.train_dataset.filter(lambda item: item['label'] == label).select(selected_indices)
            selected_datasets.append(selected_dataset)

        # 合并选中的数据集
        combined_dataset = concatenate_datasets(selected_datasets)
        # 打乱数据集
        shuffled_dataset = combined_dataset.shuffle(seed=epoch)
        shuffled_dataset = self._remove_unused_columns(shuffled_dataset, description="training")
        logging.info("epoch %s dataset shuffle ", epoch)
        return shuffled_dataset

    def get_train_dataloader(self):
        epoch = self.state.epoch or 0
        epoch = int(epoch)

        # self.label_name2max_samples = {'other': 3000, 'bad': 1203, 'urging': 2121, 'negative': 1500, 'interrogation': 1121}
        # self.label_name2max_samples = {'other': 10000, 'negative': 3211, 'urging': 5304, 'bad': 1526, 'interrogation': 2000}
        
        diy_args = os.environ['dynamic_dataset_dis']
        if diy_args:
            self.label_name2max_samples = eval(diy_args)
        else:
            self.label_name2max_samples = {'other': 20000, 'interrogation': 8000, 'bad': 8000}
        cprint("self.label_name2max_samples: ", self.label_name2max_samples)

        label2max_samples = {
            self.model.config.label2id[key]: value for key, value in self.label_name2max_samples.items()
        }
        selected_train_dataset = self.select_data_by_label(
            epoch, label2max_samples
        )
        return DataLoader(
            selected_train_dataset,
            batch_size=self.args.train_batch_size,
            collate_fn=self.data_collator,
            shuffle=False, # keep index
        )


class DynamicDatasetCallback(TrainerCallback):

    def __init__(self, trainer) -> None:
        super().__init__()
        self.trainer = trainer

    def on_epoch_end(self, args, state, control, **kwargs):
        # if state.epoch % 2 != 0:
        #     # 每个epoch数据训练两次
        #     return
        new_train_dataset = self.trainer.get_train_dataloader()
        self.trainer.epoch_dataset = new_train_dataset


class ComputerTrainDatasetMetricCallback(TrainerCallback):

    def __init__(self, trainer) -> None:
        super().__init__()
        self._trainer = trainer

    def on_epoch_end(self, args, state, control, **kwargs):

        control_copy = deepcopy(control)
        self._trainer.evaluate(eval_dataset=self._trainer.train_dataset, metric_key_prefix="train")
        return control_copy

""" useage
trainer.add_callback(CustomCallback(trainer)) 
"""
