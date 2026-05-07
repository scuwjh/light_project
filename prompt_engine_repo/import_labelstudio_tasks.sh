if false; then
python labels/generic_label_studio.py create_project ./tmp/es_testset_run_for_label.jsonl.1118 \
    --path-list 'badcase_info,label_0,label_1,label_2,label_3,label_4,label_5,label_6,label_7,label_8,label_9' \
    --label-choices 'label0,label1,label2,label3,label4,label5,label6,label7,label8,label9,其他' \
    --multi-select \
    --max-size 1000 \
    --title 'es 测试集标注' \
    --description '' \
    --format-json
python labels/generic_label_studio.py create_project ./tmp/yes_begin_need_filter.jsonl \
    --path-list 'text,res' \
    --label-choices '需要过滤,不需要过滤,其他' \
    --multi-select \
    --max-size 1000 \
    --title 'yes 开头句子过滤' \
    --description '' \
    --format-json

python labels/generic_label_studio.py create_project ./tmp/yes_begin_need_filter.reasoner.jsonl \
    --path-list 'text,res,think' \
    --label-choices '需要过滤,不需要过滤,其他' \
    --multi-select \
    --max-size 1000 \
    --title 'yes 开头句子过滤 (reasoner)' \
    --description '' \
    --format-json

python labels/generic_label_studio.py create_project ./tmp/es_predict.sft_check.advisor_continue_speak_beforeA3_1.jsonl \
    --path-list 'predicts' \
    --label-choices '是badcase,不是badcase,其他' \
    --multi-select \
    --max-size 1000 \
    --title 'es predict sft 数据中顾问连续多句之后的策略检查' \
    --description '' \
    --format-json
python labels/generic_label_studio.py create_project ./tmp/es_predict_A3.1_for_label.jsonl \
    --path-list 'now_predict,reply' \
    --label-choices 'is_badcase,not_badcase,other' \
    --when-tag-choices 'is_badcase:重复回复|回复非最新问题|其他错误' \
    --map-val \
    --max-size 1000 \
    --title 'es A3.1 重复回复标注' \
    --description '' \
    --format-json
python labels/generic_label_studio.py create_project ./tmp/es_testset_run_for_label.jsonl.1127 \
    --path-list 'badcase_info,label_0,label_1,label_2,label_3,label_4,label_5,label_6,label_7,label_8,label_9' \
    --label-choices 'label0,label1,label2,label3,label4,label5,label6,label7,label8,label9,其他' \
    --when-tag-choices '[field_name]:重复回复|回复非最新问题|未回应用户问题|A|B|C|D|E' \
    --multi-select \
    --max-size 1000 \
    --title 'es 测试集标注' \
    --description '' \
    --format-json
python labels/generic_label_studio.py create_project /data/shi/gen/detect_es_A3_1_repeat_strategy.jsonl.done \
    --path-list 'now_predict,reply,res' \
    --label-choices 'predict_badcase,badcase,not_badcase,other' \
    --when-tag-choices '[field_name]:重复回复|回复非最新问题|其他错误' \
    --map-val \
    --max-size 1000 \
    --title 'es A3.1 重复回复标注 | round2' \
    --description '' \
    --format-json
python labels/generic_label_studio.py create_project /data/shi/repos/light-reward/data/pvp_fewshot.jsonl.1212 \
    --path-list 'prompt,id' \
    --label-choices '已标注,未标注' \
    --max-size 1000 \
    --title 'reward pvp fewshot 人工编写' \
    --description '' \
    --format-json

# 对比不同的reply模型在同一个predict下的效果
python labels/generic_label_studio.py create_project ./tmp/es_rerun_for_label.jsonl.1229  \
    --path-list 'predicts,label_0,label_1,label_2,label_3,label_4,label_5,label_6,label_7,label_8,label_9' \
    --label-choices 'label0,label1,label2,label3,label4,label5,label6,label7,label8,label9,其他' \
    --when-tag-choices '[field_name]:重复回复|时间框架问题|逻辑问题|内容重复|性别错误|F|G|H|I|J' \
    --multi-select \
    --max-size 1000 \
    --title 'es 测试集标注 (对比不同的reply模型)' \
    --description '' \
    --format-json
fi
# 上面是注释

# es reply badcase 专项对比
python labels/generic_label_studio.py create_project ./tmp/es_testset_run_for_label.jsonl.1229 \
    --path-list 'badcase_info,label_0' \
    --label-choices 'label0,better_than_origin' \
    --when-tag-choices 'label0:重复回复|回复非最新问题|未回应用户问题|A|B|C|D|E' \
    --multi-select \
    --max-size 1000 \
    --title 'es 测试集标注' \
    --description '' \
    --format-json