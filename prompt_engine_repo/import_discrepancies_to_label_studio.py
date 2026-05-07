#!/usr/bin/env python3
"""
将转换后的 discrepancies 数据导入到 Label Studio
"""
import sys
import json
import requests
from tqdm import tqdm

# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'e92459cdd68d7f0433082ba21210f0f2809126dd'

# Label Studio 标注配置 - 用于标注 others_info 提取的准确性
LABEL_CONFIG = """
<View>
  <Header value="对话内容审查 - Others Info 提取验证"/>

  <!-- 显示差异摘要 -->
  <Header value="差异摘要:" size="4"/>
  <Text name="info_summary" value="$info_summary"/>

  <Header value="对话记录:" size="4"/>
  <!-- 对话显示 -->
  <Paragraphs name="conversation" value="$msc_list" layout="dialogue" textKey="text" nameKey="author"/>

  <Header value="提取结果对比:" size="4"/>

  <!-- V1 结果 -->
  <View style="box-shadow: 2px 2px 5px #999; padding: 20px; margin-top: 2em; border-radius: 5px;">
    <Header value="V1 提取结果 (旧版本)" size="5" style="color: #666;"/>
    <Text name="v1_result" value="$v1_result"/>
  </View>

  <!-- LLM 结果 -->
  <View style="box-shadow: 2px 2px 5px #999; padding: 20px; margin-top: 2em; border-radius: 5px;">
    <Header value="LLM 提取结果 (新版本)" size="5" style="color: #0066cc;"/>
    <Text name="llm_result" value="$llm_result"/>
  </View>

  <Header value="标注任务:" size="4"/>

  <!-- 标注选项 -->
  <Choices name="extraction_quality" toName="conversation" choice="single" showInline="true">
    <Choice value="llm_correct" style="background-color: #90EE90;"/>
    <Choice value="v1_correct" style="background-color: #FFB6C1;"/>
    <Choice value="both_wrong" style="background-color: #FFD700;"/>
    <Choice value="both_correct" style="background-color: #87CEEB;"/>
    <Choice value="unclear" style="background-color: #D3D3D3;"/>
  </Choices>

  <!-- 备注 -->
  <Header value="备注说明:" size="5"/>
  <TextArea name="notes" toName="conversation" placeholder="请说明判断理由，特别是当两个版本都有问题时..." maxSubmissions="1" editable="true" rows="3"/>

  <!-- 正确的 others_info (如果两者都错) -->
  <Header value="正确答案 (可选，仅当两者都错时填写):" size="5"/>
  <TextArea name="correct_answer" toName="conversation" placeholder='请以 JSON 格式填写正确的 others_info，例如: [{"name": "张三", "dob": "1990-01-01", "relationship": "husband"}]' maxSubmissions="1" editable="true" rows="3"/>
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
        print("⚠️  数据文件为空，没有任务需要导入")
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
        print(f"⚠️  任务导入部分成功：成功导入 {success_count}/{len(tasks)} 个任务")
        return success_count > 0


def main():
    """主函数：创建项目并导入数据"""

    # 项目配置
    project_config = {
        'title': 'User Profile - Others Info 提取验证',
        'description': '验证 V1 和 LLM 版本对 others_info 的提取准确性，标注哪个版本提取更准确',
        'label_config': LABEL_CONFIG,
        'expert_instruction': """
## 标注说明

请仔细阅读对话内容，对比 V1 和 LLM 两个版本对 others_info 的提取结果，判断哪个版本更准确。

### 标注选项说明：

- **llm_correct (绿色)**: LLM 版本提取正确，V1 版本有遗漏或错误
- **v1_correct (粉色)**: V1 版本提取正确，LLM 版本有误
- **both_wrong (黄色)**: 两个版本都有问题
- **both_correct (蓝色)**: 两个版本都正确（罕见情况）
- **unclear (灰色)**: 对话信息不足，无法判断

### 评判标准：

1. **准确性**: 提取的姓名、生日、关系是否与对话内容一致
2. **完整性**: 是否遗漏了对话中提到的其他人信息
3. **关系判断**: relationship 字段是否准确（如 husband, partner, friend 等）

### 注意事项：

- 重点关注用户明确提到的其他人信息（姓名、生日）
- 如果对话中没有明确提到其他人，V1 返回空列表是正确的
- 如果两个版本都有问题，请在"正确答案"中填写正确的 JSON 格式数据
        """,
        'color': '#FF6B6B'
    }

    # 创建项目
    print("\n🚀 开始创建 Label Studio 项目...")
    project_id = create_project(project_config)

    if project_id is None:
        print("❌ 项目创建失败，退出")
        sys.exit(1)

    # 导入数据
    data_path = "/data/wangjiahao/wjh_project/user_profile/user-profile/tests/discrepancies_label_studio.jsonl"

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
