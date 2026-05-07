
def build_content_prompt(msc, only_user_part=False):
    res = ""
    for ms in msc:
        prefix = "user:" if ms['from_user'] else "advisor:"
        text = ms.get('text', '') or ms.get('msg', '')
        res += prefix + text.replace("\n", " ").strip() + "\n"
    return res


def extract_struct_info(entry):
    entry = entry.replace("<pad>", "")
    # ss : '<name> jack<gender> None<dob> None<age> None<relation> unknown relationship'
    temp_dict = {}
    key_values = entry.split("<")
    key_values = [kv for kv in key_values if kv.strip()]
    for item in key_values:
        if not item or ">" not in item:
            continue
        k, v = item.split(">")
        if k == "/s":
            continue
        if not v:
            v = "None"
        temp_dict[k.strip()] = str(v.strip()).lower()
    return temp_dict


def extract_others_info(entry):
    # ss: <item>{struct_info}<item>...
    res = []
    others = entry.split("<item>")
    for other in others:
        if not other:
            continue
        res.append(extract_struct_info(other))
    res = [i for i in res if i]
    return res


user_profile_prefix = "extract user infomation:"
other_profile_prefix = "extract others information:"
