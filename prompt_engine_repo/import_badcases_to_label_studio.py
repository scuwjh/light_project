#!/usr/bin/env python3
"""
将转换后的 badcases 数据导入到 Label Studio
只需要一个备注说明输入框
"""
import sys
import json
import requests
from tqdm import tqdm

# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'e92459cdd68d7f0433082ba21210f0f2809126dd'

# Label Studio 标注配置 - 只有备注说明输入框
LABEL_CONFIG = """
<View>
  <Header value="Badcase 审查 - User Profile 提取验证"/>

  <!-- 显示差异摘要 -->
  <Header value="差异摘要:" size="4"/>
  <Text name="comparison_summary" value="$comparison_summary"/>

  <Header value="对话记录:" size="4"/>
  <!-- 对话显示 -->
  <Paragraphs name="conversation" value="$msc_list" layout="dialogue" textKey="text" nameKey="author"/>

  <Header value="提取结果对比:" size="4"/>

  <!-- Real Profile 结果 -->
  <View style="box-shadow: 2px 2px 5px #999; padding: 20px; margin-top: 2em; border-radius: 5px;">
    <Header value="Real Profile (真实标注)" size="5" style="color: #28a745;"/>
    <Text name="real_profile" value="$real_profile"/>
  </View>

  <!-- Qwen Profile 结果 -->
  <View style="box-shadow: 2px 2px 5px #999; padding: 20px; margin-top: 2em; border-radius: 5px;">
    <Header value="Qwen Profile (模型提取)" size="5" style="color: #dc3545;"/>
    <Text name="qwen_profile" value="$qwen_profile"/>
  </View>

  <Header value="备注说明:" size="4"/>
  <!-- 备注输入框 -->
  <TextArea name="notes" toName="conversation" placeholder="请输入备注说明，例如：问题分析、改进建议等..." maxSubmissions="1" editable="true" rows="5"/>
</View>
"""


def create_project(project_config):
    """创建 Label Studio 项目"""
    project_data = {
        "title": project_config['title'],
        "description": project_config['description'],
        "label_config": project_config['label_config'],
        "expert_instruction": project_config.get('expert_instruction', ''),
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": project_config.get('color', '#4CAF50')
    }

    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )

    if response.status_code == 201:
        project_id = response.json()['id']
        print(f"✅ 项目创建成功！项目ID: {project_id}")
        print(f"📋 项目标题: {project_config['title']}")
        print(f"🌐 访问地址: {LABEL_STUDIO_URL}/projects/{project_id}/")
        return project_id
    else:
        print(f"❌ 项目创建失败: {response.status_code} - {response.text}")
        return None


def import_tasks_to_project(project_id, data_path):
    """导入任务到项目"""
    print(f"📁 开始从 {data_path} 导入任务到项目 {project_id}")

    # 读取JSONL数据
    tasks = []
    try:
        with open(data_path, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    tasks.append(json.loads(line.strip()))
    except Exception as e:
        print(f"❌ 读取数据文件失败: {e}")
        return False

    if not tasks:
        print("⚠️ 数据文件为空，没有任务需要导入")
        return False

    print(f"📊 准备导入 {len(tasks)} 个任务")

    # 批量导入任务
    batch_size = 50
    success_count = 0
    total_batches = (len(tasks) + batch_size - 1) // batch_size

    for i in tqdm(range(0, len(tasks), batch_size), desc="导入任务进度", total=total_batches):
        batch = tasks[i:i+batch_size]

        response = requests.post(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
            headers={'Authorization': f'Token {API_KEY}'},
            json=batch
        )

        if response.status_code == 201:
            success_count += len(batch)
        else:
            print(f"⚠️  批次 {i//batch_size + 1} 导入失败: {response.status_code} - {response.text}")
            continue

    if success_count == len(tasks):
        print(f"🎉 任务导入完成！成功导入 {success_count}/{len(tasks)} 个任务")
        return True
    else:
        print(f"⚠️ 任务导入部分成功：成功导入 {success_count}/{len(tasks)} 个任务")
        return success_count > 0


def main():
    """主函数：创建项目并导入数据"""

    # 项目配置
    project_config = {
        'title': 'Badcase审查 - DOB提取验证 (v1 vs ckpt2300)',
        'description': '审查 badcases_full_v1_ckpt2300_dob 中的 User Profile 提取问题',
        'label_config': LABEL_CONFIG,
        'expert_instruction': """
## 标注说明

请仔细阅读对话内容，对比 Real Profile（真实标注）和 Qwen Profile（模型提取）的结果。

### 标注任务：

在备注说明中填写：
1. **问题分析**: 模型提取错误的原因是什么？
2. **改进建议**: 如何改进模型以避免此类错误？
3. **其他观察**: 任何值得注意的细节

### 评判字段：

- **name**: 用户名是否正确提取
- **dob**: 出生日期格式是否正确 (YYYY-MM-DD)
- **age**: 年龄是否计算正确
- **gender**: 性别是否判断正确

### 注意事项：

- 重点关注用户自己提到的个人信息（而非对方/第三方的信息）
- 如果 Qwen Profile 有 error 字段，说明模型输出了无效的 JSON
- 分析对话中可能导致模型混淆的因素
        """,
        'color': '#E91E63'
    }

    # 创建项目
    print("\n🚀 开始创建 Label Studio 项目...")
    project_id = create_project(project_config)

    if project_id is None:
        print("❌ 项目创建失败，退出")
        sys.exit(1)

    # 导入数据
    data_path = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcases_full_v1_ckpt2300_dob_label_studio.jsonl"

    print("\n📥 开始导入标注任务...")
    success = import_tasks_to_project(project_id, data_path)

    if success:
        print("\n✅ 全部完成！")
        print(f"🎯 项目ID: {project_id}")
        print(f"🌐 访问地址: {LABEL_STUDIO_URL}/projects/{project_id}/")
    else:
        print("\n⚠️ 导入过程中出现问题")
        sys.exit(1)


if __name__ == "__main__":
    main()
