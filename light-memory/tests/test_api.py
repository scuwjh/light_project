import json
import sys
import uuid

import requests
from rich.console import Console

print = Console().print


def build_test_data() -> tuple[dict, dict, dict, dict]:
    session_id = uuid.uuid4().hex[:8]
    write_data = {
        "user_id": f"accursh_user_{session_id}",
        "assistant_id": f"accursh_bot_{session_id}",
        "group_id": f"accursh_session_{session_id}",
        "product": "accursh",
        "user_name": "Roxie",
        "bot_name": "Jake Hunter",
        "bot_prompt": "You are Jake Hunter, a direct but warm single father who notices practical details and remembers emotional turning points.",
        "msgs": [
            {
                "role": "assistant",
                "text": "Jake steadies the cardboard coffee tray before offering Roxie one of the cups. \"You looked wiped out last time we talked. Any better this week?\"",
            },
            {
                "role": "user",
                "text": "A little. I finally moved into the new apartment in Seattle, so at least the boxes are mostly gone now.",
            },
            {
                "role": "assistant",
                "text": "\"Seattle, huh? Big change.\" He leans against the kitchen counter. \"You said the move was for that UX research job. Did the team finally lock in your start date?\"",
            },
            {
                "role": "user",
                "text": "Yeah, I start next Monday. I'm excited, but also nervous because I still have one more panel interview tomorrow for a different company.",
            },
            {
                "role": "assistant",
                "text": "He gives a short nod. \"Makes sense. You always stack your options when you're stressed.\" His eyes flick to the gym bag by the door. \"Still doing those early runs to keep your head straight?\"",
            },
            {
                "role": "user",
                "text": "I am. Three mornings a week, about 5km each time. It helps me not spiral before interviews.",
            },
            {
                "role": "assistant",
                "text": "\"That's better than doom-scrolling till 2 a.m.,\" he says dryly. \"Last month you were living on takeout and coffee.\"",
            },
            {
                "role": "user",
                "text": "Still too much coffee honestly, but I'm trying to stop drinking it after 3 p.m. so I can fix my sleep.",
            },
            {
                "role": "assistant",
                "text": "Jake studies her face for a moment. \"And your sister? You said moving brought all that family stuff back up.\"",
            },
            {
                "role": "user",
                "text": "We're talking again, actually. Nothing dramatic, but we had a calm phone call on Sunday and agreed to keep checking in.",
            },
            {
                "role": "assistant",
                "text": "His expression softens. \"That sounds bigger than you're making it. New city, new job, sleeping a bit better, family thawing out. That's a lot in one month.\"",
            },
            {
                "role": "user",
                "text": "Yeah. I guess this month has been a reset more than I wanted to admit.",
            },
        ],
    }
    retrieve_all = {
        "user_id": write_data["user_id"],
        "assistant_id": write_data["assistant_id"],
        "group_id": write_data["group_id"],
        "product": write_data["product"],
        "user_name": write_data["user_name"],
        "bot_name": write_data["bot_name"],
        "query": "What do you remember about Roxie's recent life changes, routines, and family situation?",
        "top_k": 10,
        "msgs": [],
        "retrieve_type": "all",
    }
    retrieve_fact = dict(retrieve_all, retrieve_type="fact")
    retrieve_timeline = dict(retrieve_all, retrieve_type="timeline")
    return write_data, retrieve_all, retrieve_fact, retrieve_timeline


def print_response(title: str, response: requests.Response) -> None:
    print(f"\n{title}:")
    print(f"status_code={response.status_code}")
    try:
        print(json.dumps(response.json(), ensure_ascii=False, indent=2))
    except ValueError:
        print(response.text)


def probe_timeline_enabled(base_url: str, write_data: dict) -> bool:
    """探测服务是否启用了 timeline，未启用时返回 False。"""
    probe_payload = {
        "user_id": write_data["user_id"],
        "assistant_id": write_data["assistant_id"],
        "group_id": write_data["group_id"],
        "product": write_data["product"],
        "limit": 1,
    }
    resp = requests.post(f"{base_url}/timeline-memory/list", json=probe_payload, timeout=30)
    if resp.status_code == 400 and "未启用" in resp.text:
        return False
    return True


def test_light_memory(port: int) -> None:
    base_url = f"http://127.0.0.1:{port}"
    write_data, retrieve_all, retrieve_fact, retrieve_timeline = build_test_data()

    health_resp = requests.get(f"{base_url}/health", timeout=30)
    print_response("health", health_resp)
    health_resp.raise_for_status()

    timeline_enabled = probe_timeline_enabled(base_url, write_data)
    if not timeline_enabled:
        print("\n[bold yellow]timeline memory 未启用，跳过所有 timeline 相关测试[/bold yellow]")

    write_resp = requests.post(f"{base_url}/memory/write", json=write_data, timeout=240)
    print_response("write", write_resp)
    write_resp.raise_for_status()

    retrieve_all_resp = requests.post(f"{base_url}/memory/retrieve", json=retrieve_all, timeout=240)
    print_response("retrieve_all", retrieve_all_resp)
    retrieve_all_resp.raise_for_status()

    retrieve_fact_resp = requests.post(f"{base_url}/memory/retrieve", json=retrieve_fact, timeout=240)
    print_response("retrieve_fact", retrieve_fact_resp)
    retrieve_fact_resp.raise_for_status()

    if timeline_enabled:
        retrieve_timeline_resp = requests.post(f"{base_url}/memory/retrieve", json=retrieve_timeline, timeout=240)
        print_response("retrieve_timeline", retrieve_timeline_resp)
        retrieve_timeline_resp.raise_for_status()

    if not timeline_enabled:
        return

    list_payload = {
        "user_id": write_data["user_id"],
        "assistant_id": write_data["assistant_id"],
        "group_id": write_data["group_id"],
        "product": write_data["product"],
        "limit": 12,
    }
    timeline_list_resp = requests.post(f"{base_url}/timeline-memory/list", json=list_payload, timeout=120)
    print_response("timeline_list_after_write", timeline_list_resp)
    timeline_list_resp.raise_for_status()
    timeline_list_data = timeline_list_resp.json()
    timeline_items = timeline_list_data["items"]
    assert timeline_items, "timeline should be generated after write"
    assert len(timeline_items) <= 12, "timeline list should honor pagination limit"

    create_payload = {
        "user_id": write_data["user_id"],
        "assistant_id": write_data["assistant_id"],
        "group_id": write_data["group_id"],
        "product": write_data["product"],
        "content": "手动补充：这个月整体像一次重新开始。",
    }
    timeline_create_resp = requests.post(f"{base_url}/timeline-memory/create", json=create_payload, timeout=120)
    print_response("timeline_create", timeline_create_resp)
    timeline_create_resp.raise_for_status()
    timeline_id = timeline_create_resp.json()["timeline_memory_id"]

    update_payload = {
        "timeline_memory_id": timeline_id,
        "display_content": "手动补充：这个月像一次真正意义上的重启。",
    }
    timeline_update_resp = requests.post(f"{base_url}/timeline-memory/update", json=update_payload, timeout=120)
    print_response("timeline_update", timeline_update_resp)
    timeline_update_resp.raise_for_status()

    delete_payload = {"timeline_memory_id": timeline_id}
    timeline_delete_resp = requests.post(f"{base_url}/timeline-memory/delete", json=delete_payload, timeout=120)
    print_response("timeline_delete", timeline_delete_resp)
    timeline_delete_resp.raise_for_status()

    final_timeline_list_resp = requests.post(f"{base_url}/timeline-memory/list", json=list_payload, timeout=120)
    print_response("timeline_list_final", final_timeline_list_resp)
    final_timeline_list_resp.raise_for_status()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8091
    test_light_memory(port)


if __name__ == "__main__":
    main()
