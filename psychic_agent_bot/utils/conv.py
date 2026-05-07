import xml.etree.ElementTree as ET


def build_xml_data(history, bot_prefix="Advisor", user_prefix="User", add_index=True):
    conversation = ET.Element("conversation")
    for idx, msc in enumerate(history, start=1):
        if isinstance(msc, dict):
            role = msc.get("role")
            from_user = msc.get("from_user", False)
            text = str(msc.get("text", "")).replace("\n", " ")
        else:
            role = getattr(msc, "role", None)
            from_user = getattr(msc, "from_user", False)
            text = str(getattr(msc, "text", "")).replace("\n", " ")

        if not role:
            role = user_prefix if from_user else bot_prefix

        if not text:
            continue

        attrs = {"role": role}
        if add_index:
            attrs["index"] = str(idx)
        message = ET.SubElement(conversation, "message", **attrs)
        message.text = text

    xml_string = ET.tostring(conversation, encoding="unicode")
    xml_string = xml_string.replace("><", ">\n<")
    if xml_string.startswith("<?xml"):
        xml_string = xml_string.split(">", 1)[1]
    return xml_string
