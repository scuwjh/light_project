## label studio 通用导入
  python generic_label_studio.py create_project /data/shi/gen/reject_easy_tasks.jsonl.done \
    --path-list 'res,origin_resp.response,think' \
    --label-choices '新的私信更好,旧的私信更好,新的私信有badcase' \
    --multi-select \
    --max-size 1000 \
    --title '私信输出对比标注' \
    --description '对比新旧私信输出质量，标注优劣和badcase'

  交互式使用（带字段映射）：

  python generic_label_studio.py create_project /data/shi/gen/reject_easy_tasks.jsonl.done \
    --path-list 'res,origin_resp.response,think' \
    --label-choices '新的私信更好,旧的私信更好,新的私信有badcase' \
    --multi-select \
    --max-size 1000 \
    --map-val

  当启用--map-val时，脚本会交互式询问每个字段的显示名称：
  字段 'res' 的显示名称: 新的私信输出
  字段 'origin_resp.response' 的显示名称: 旧的私信输出
  字段 'think' 的显示名称: 模型思考过程

  参数说明

  - --path-list, -p: 字段路径列表，逗号分隔
  - --map-val: 启用交互式字段映射
  - --label-choices, -l: 标注选项，逗号分隔
  - --multi-select: 启用多选标注
  - --max-size, -m: 最大导入数据量
  - --title, -t: 项目标题
  - --description, -d: 项目描述

  脚本位置：/data/shi/repos/prompt_engine/labels/generic_label_studio.py
