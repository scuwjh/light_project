import re
import time
import logging
from datetime import datetime
from typing import List, Optional, Tuple, Callable

import ctranslate2
from pydantic import BaseModel
from transformers import AutoTokenizer

from src import dataset


# ============================================================================
# 常量定义
# ============================================================================

MONTH_NAMES = {
    'january': 1, 'jan': 1,
    'february': 2, 'feb': 2,
    'march': 3, 'mar': 3,
    'april': 4, 'apr': 4,
    'may': 5,
    'june': 6, 'jun': 6,
    'july': 7, 'jul': 7,
    'august': 8, 'aug': 8,
    'september': 9, 'sep': 9, 'sept': 9,
    'october': 10, 'oct': 10,
    'november': 11, 'nov': 11,
    'december': 12, 'dec': 12
}

MONTH_NAMES_LIST = list(MONTH_NAMES.keys())

INVALID_NAMES = {'user', 'name', 'unknown', 'none', 'unknow', 'me', ''}
INVALID_DOB_VALUES = {'dob', 'unknown', 'none', 'unknow', ''}

GENDER_MAP = {
    'male': 'male', 'man': 'male', 'm': 'male', 'boy': 'male',
    'female': 'female', 'woman': 'female', 'f': 'female', 'girl': 'female', 'fem': 'female'
}

MIN_YEAR = 1900
MAX_NAME_LENGTH = 50


# ============================================================================
# Pydantic 模型
# ============================================================================

class Message(BaseModel):
    from_user: bool
    msg: str


class UserInfo(BaseModel):
    name: Optional[str] = ""
    dob: Optional[str] = ""
    age: Optional[int] = -1
    gender: Optional[str] = ""


class OtherInfo(UserInfo):
    relation: Optional[str] = ""


class StructReq(BaseModel):
    history: List[Message]
    log_id: Optional[str] = None
    order_id: Optional[str]


class info(BaseModel):
    user_info: UserInfo
    others_info: Optional[List[OtherInfo]] = []


class StructResp(info):
    duration: Optional[float] = 0.0


class BatchStructReq(BaseModel):
    historys: List[List[Message]]
    log_id: Optional[str] = None
    order_id: Optional[str]


class BatchStructResp(BaseModel):
    data: List[info]
    duration: float


class GenerateReq(BaseModel):
    prompts: List[str]


class GenerateResp(BaseModel):
    results: List[str]


def get_message_text(message):
    text = message.get("text")
    if text is None or text == "":
        text = message.get("msg")
    if text is None:
        return ""
    return text if isinstance(text, str) else str(text)


class T5UserProfile():
    def __init__(self, model_path, device="cuda:0"):
        pass

class DateParser:
    """统一的日期解析器，支持多种日期格式"""

    def __init__(self):
        self.parsers: List[Tuple[Callable[[str], Optional[Tuple[int, int, int]]], str]] = [
            (self._parse_dd_month_yyyy, "DD Month YYYY"),
            (self._parse_month_dd_yyyy, "Month DD, YYYY"),
            (self._parse_yyyymmdd, "YYYY-MM-DD"),
            (self._parse_numeric_dob, "DD-MM-YYYY or MM-DD-YYYY"),
        ]

    def parse(self, raw_dob: str, force_dd_mm: bool = False) -> Optional[str]:
        """
        解析日期字符串，返回标准格式 YYYY-MM-DD 或 None

        Args:
            raw_dob: 原始日期字符串
            force_dd_mm: 是否强制按 DD-MM-YYYY 解析（用于模板数据）
        """
        if not raw_dob:
            return None

        date_str = raw_dob.strip()

        # 强制 DD-MM-YYYY 模式
        if force_dd_mm:
            result = self._parse_numeric_dob(date_str, force_dd_mm=True)
            return self._format_result(result)

        # 尝试所有解析器
        for parser, _ in self.parsers:
            result = parser(date_str)
            if result:
                return self._format_result(result)

        logging.warning(f"Unable to parse date: {raw_dob}")
        return None

    @staticmethod
    def _format_result(result: Optional[Tuple[int, int, int]]) -> Optional[str]:
        """将 (year, month, day) 格式化为 YYYY-MM-DD"""
        if not result:
            return None
        year, month, day = result
        return f"{year:04d}-{month:02d}-{day:02d}"

    @staticmethod
    def _validate_date(year: int, month: int, day: int) -> bool:
        """验证日期有效性，允许部分字段为0（表示未知）"""
        # 至少有一个字段是非0的
        if year == 0 and month == 0 and day == 0:
            logging.warning(f"All date fields are zero: {year}-{month}-{day}")
            return False

        current_year = datetime.now().year

        # 年份为0表示未知，跳过验证；否则验证范围
        if year != 0 and not (MIN_YEAR <= year <= current_year):
            logging.warning(f"Invalid year: {year}")
            return False

        # 月份为0表示未知，跳过验证；否则验证范围
        if month != 0 and not (1 <= month <= 12):
            logging.warning(f"Invalid month: {month}")
            return False

        # 日期为0表示未知，跳过验证；否则验证范围
        if day != 0 and not (1 <= day <= 31):
            logging.warning(f"Invalid day: {day}")
            return False

        # 只有当所有字段都非0时才进行完整日期验证
        if year != 0 and month != 0 and day != 0:
            try:
                datetime(year, month, day)
                return True
            except ValueError:
                logging.warning(f"Invalid date: {year}-{month}-{day}")
                return False

        return True

    def _parse_dd_month_yyyy(self, date_str: str) -> Optional[Tuple[int, int, int]]:
        """解析 '19 December 2004' 格式"""
        match = re.match(r'(\d{1,2})\s+([a-zA-Z]+)\s+(\d{4})', date_str, re.IGNORECASE)
        if not match:
            return None

        day, month_name, year = match.groups()
        day, year = int(day), int(year)
        month = MONTH_NAMES.get(month_name.lower())

        if not month:
            return None
        if not self._validate_date(year, month, day):
            return None

        return (year, month, day)

    def _parse_month_dd_yyyy(self, date_str: str) -> Optional[Tuple[int, int, int]]:
        """解析 'December 19, 2004' 或 'December 19 2004' 格式"""
        match = re.match(r'([a-zA-Z]+)\s+(\d{1,2}),?\s+(\d{4})', date_str, re.IGNORECASE)
        if not match:
            return None

        month_name, day, year = match.groups()
        day, year = int(day), int(year)
        month = MONTH_NAMES.get(month_name.lower())

        if not month:
            return None
        if not self._validate_date(year, month, day):
            return None

        return (year, month, day)

    def _parse_yyyymmdd(self, date_str: str) -> Optional[Tuple[int, int, int]]:
        """解析 '2004-12-19' 格式"""
        normalized = re.sub(r'[-/]', '-', date_str)
        match = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', normalized)
        if not match:
            return None

        year, month, day = map(int, match.groups())
        if not self._validate_date(year, month, day):
            return None

        return (year, month, day)

    def _parse_numeric_dob(self, date_str: str, force_dd_mm: bool = False) -> Optional[Tuple[int, int, int]]:
        """解析 'DD-MM-YYYY' 或 'MM-DD-YYYY' 格式"""
        normalized = re.sub(r'[-/]', '-', date_str)
        match = re.match(r'(\d{1,2})-(\d{1,2})-(\d{4})', normalized)
        if not match:
            return None

        first_num, second_num, year = map(int, match.groups())

        if not (MIN_YEAR <= year <= datetime.now().year):
            logging.warning(f"Invalid year: {year}")
            return None
        if first_num > 31 or second_num > 31:
            logging.warning(f"Invalid day: {first_num} or {second_num}")
            return None
        if first_num == 0 or second_num == 0:
            logging.warning(f"Invalid day/month: {first_num}-{second_num}")
            return None

        dd_mm_valid = first_num <= 31 and second_num <= 12
        mm_dd_valid = first_num <= 12 and second_num <= 31

        if force_dd_mm:
            if dd_mm_valid:
                return (year, second_num, first_num)  # YYYY-MM-DD
            return None

        if dd_mm_valid and mm_dd_valid:
            # 两种格式都有效，选择较晚的日期
            try:
                dd_mm_date = datetime(year, second_num, first_num)
                mm_dd_date = datetime(year, first_num, second_num)
                if dd_mm_date > mm_dd_date:
                    return (year, second_num, first_num)
                else:
                    return (year, first_num, second_num)
            except ValueError:
                return None
        elif dd_mm_valid:
            return (year, second_num, first_num)
        elif mm_dd_valid:
            return (year, first_num, second_num)

        return None


# ============================================================================
# 全局日期解析器实例
# ============================================================================

date_parser = DateParser()


# ============================================================================
# T5 用户画像提取器
# ============================================================================

class T5UserProfile:
    def __init__(self, model_path, device="cuda:0"):
        self.model = ctranslate2.Translator(
            model_path,
            device="cuda",
            device_index=int(device.split(":")[-1]) if ":" in device else 0,
            compute_type="int8_float32",
        )
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.date_parser = date_parser

    def _tokenize_and_translate(self, prompts: List[str]) -> List[str]:
        """公共的 tokenization 和推理逻辑"""
        input_tokens = [
            self.tokenizer.convert_ids_to_tokens(self.tokenizer.encode(i)) for i in prompts
        ]
        results = self.model.translate_batch(input_tokens)
        output_tokens = [i.hypotheses[0] for i in results]
        output_text = self.tokenizer.batch_decode(
            [self.tokenizer.convert_tokens_to_ids(each) for each in output_tokens]
        )
        return output_text

    def batch_struct(self, historys):
        """批量处理"""
        prompts = []
        for his in historys:
            content = dataset.build_content_prompt(his)
            prompts += [
                dataset.user_profile_prefix + content,
                dataset.other_profile_prefix + content,
            ]

        output_text = self._tokenize_and_translate(prompts)

        data = []
        for idx in range(0, len(output_text), 2):
            user_info = dataset.extract_struct_info(output_text[idx])
            others_info = dataset.extract_others_info(output_text[idx + 1])

            # 使用统一的验证方法
            user_profile = self._build_user_profile(user_info)
            others_profile = self._build_others_profiles(others_info)

            data.append(info(user_info=user_profile, others_info=others_profile))

        return data

    def struct(self, history, reference_ts_ms=None):
        """单条处理"""
        prompt = dataset.build_content_prompt(history)
        prompts = [
            dataset.user_profile_prefix + prompt,
            dataset.other_profile_prefix + prompt,
        ]

        output_text = self._tokenize_and_translate(prompts)
        user_info = dataset.extract_struct_info(output_text[0])
        others_info = dataset.extract_others_info(output_text[1])

        all_text = "\n".join(get_message_text(i) for i in history if i['from_user'])
        try:
            match_name, match_gender, match_dob = re_match_profile(all_text)
        except:
            match_name, match_gender, match_dob = None, None, None

        # 计算参考日期
        ref_date = None
        if reference_ts_ms:
            try:
                ref_date = datetime.fromtimestamp(reference_ts_ms / 1000)
            except Exception:
                pass

        user_name = user_info.get("name", "")
        user_dob = match_dob if match_dob else user_info.get("dob", "")

        if user_name in ["user", "name", "unknow", "none", ""]:
            user_name = None
        if user_dob in ["dob", "unknow", "none", ""]:
            user_dob = None

        # 结构化模板数据处理：若第一条用户消息匹配模板，直接从模板解析 dob
        first_user_msg = next((get_message_text(m) for m in history if m.get('from_user')), '')
        template_pattern = r'(?i)Name\s*:.*?Date of Birth\s*:.*?(?:Time of Birth|Birth Place)\s*:'
        if re.search(template_pattern, first_user_msg, re.DOTALL):
            dob_match = re.search(
                r'Date of Birth\s*:\s*([^\n\r]+)',
                first_user_msg, re.IGNORECASE
            )
            if dob_match:
                raw_dob_str = dob_match.group(1).strip()
                # 含字母（月份名称）的日期无歧义，直接解析；纯数字日期强制 DD-MM 解析
                has_letters = bool(re.search(r'[a-zA-Z]', raw_dob_str))
                template_dob = parse_and_validate_dob(raw_dob_str, force_dd_mm=not has_letters)
                if template_dob:
                    user_dob = template_dob
                else:
                    # 模板日期无效（如年份笔误），回退到模型输出的 DOB
                    user_dob = parse_and_validate_dob(user_dob) if user_dob else None
        elif user_dob:
            # 非模板数据：先验证日期有效性，再进行歧义消解
            validated_dob = parse_and_validate_dob(user_dob)
            if validated_dob:
                msc_dict_for_resolve = [{'text': get_message_text(m), 'from_user': m.get('from_user', False)} for m in history]
                user_dob = _resolve_dob_ambiguity(validated_dob, msc_dict_for_resolve)
            else:
                user_dob = None

        user_profile = UserInfo(
            name=user_name,
            dob=user_dob,
            gender=user_info.get("gender", ""),
            age=calculate_age(user_dob, ref_date) or 0,
        )

        # 处理 others 信息
        others_profile = self._build_others_profiles(others_info, ref_date)

        logging.debug("user_profile: %s, others_profile:%s", user_profile, others_profile)
        return user_profile, others_profile

    def _build_user_profile(self, user_info: dict) -> UserInfo:
        """构建用户画像（统一验证入口）"""
        name = self._clean_name(user_info.get("name", ""))
        dob = self._validate_dob(user_info.get("dob", ""))
        return UserInfo(
            name=name,
            dob=dob,
            gender=user_info.get("gender", ""),
            age=calculate_age(dob) or 0,
        )

    def _build_others_profiles(self, others_info: List[dict], ref_date=None) -> List[OtherInfo]:
        """构建他人画像列表（统一验证入口）"""
        profiles = []
        for each in others_info:
            name = self._clean_name(each.get("name", ""))
            dob = self._validate_dob(each.get("dob", ""))
            profiles.append(OtherInfo(
                name=name,
                dob=dob,
                gender=each.get("gender", ""),
                age=calculate_age(dob, ref_date) or 0,
                relation=each.get("relation", ""),
            ))
        return profiles

    def _validate_dob(self, dob: str) -> Optional[str]:
        """统一的 DOB 验证入口"""
        if dob in INVALID_DOB_VALUES:
            return None
        return self.date_parser.parse(dob)

    def _process_user_dob(self, user_dob: str, match_dob: Optional[str], history) -> Optional[str]:
        """处理用户 DOB（考虑模板匹配和歧义消解）"""
        dob = match_dob if match_dob else user_dob

        if dob in INVALID_DOB_VALUES:
            return None

        # 检查是否为模板格式
        first_user_msg = next((m.get('text', m.get('msg', '')) for m in history if m.get('from_user')), '')
        template_pattern = r'(?i)Name\s*:.*?Date of Birth\s*:.*?(?:Time of Birth|Birth Place)\s*:'

        if re.search(template_pattern, first_user_msg, re.DOTALL):
            # 模板数据：优先从模板中直接提取 DOB
            dob_match = re.search(r'Date of Birth\s*:\s*([^\n\r]+)', first_user_msg, re.IGNORECASE)
            if dob_match:
                raw_dob_str = dob_match.group(1).strip()
                # 含字母（月份名称）的日期无歧义，直接解析；纯数字日期强制 DD-MM 解析
                has_letters = bool(re.search(r'[a-zA-Z]', raw_dob_str))
                template_dob = self.date_parser.parse(raw_dob_str, force_dd_mm=not has_letters)
                if template_dob:
                    return template_dob
                # 模板中的日期无效（如年份超出范围），回退到模型输出的 DOB
                logging.warning(f"Template DOB invalid: {raw_dob_str}, falling back to model output: {dob}")

        # 非模板数据或模板解析失败：先验证，再歧义消解
        validated_dob = self.date_parser.parse(dob)
        if validated_dob:
            msc_dict = [{'text': m.get('text', m.get('msg', '')), 'from_user': m.get('from_user', False)} for m in history]
            return resolve_dob_ambiguity(validated_dob, msc_dict)

        return None

    @staticmethod
    def _clean_name(name: str) -> Optional[str]:
        """清理和验证姓名"""
        if not name:
            return None

        name = re.sub(r'^\s*[:\-\s]*|[:\-\s]*$', '', name.strip())

        if name.lower() in INVALID_NAMES:
            return None

        if name.startswith('User_'):
            if re.match(r'User_\d+$', name) or re.match(r'User_[a-zA-Z0-9_]+$', name):
                return name
            return None

        if len(name) > MAX_NAME_LENGTH:
            return None

        name = re.sub(r'[^\w\s.-]', '', name).strip()
        return name if name else None

    @staticmethod
    def _extract_from_template(text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """从模板格式文本中提取姓名、性别、DOB"""
        text = re.sub(r'\r\n|\r|\n', '\n', text.strip())
        text = re.sub(r'\s+', ' ', text)

        patterns = [
            (r'Me\s+Name:\s*([^\n]+?)(?:\s+Date of Birth:\s*([^\n]+?))?(?:\s+Gender:\s*([^\s\n]+?))?(?=\s+(?:Ex|Name:|$))', False),
            (r'Name:\s*([^\n]+?)(?:\s*\n?\s*Gender:\s*([^\n]+?))?(?:\s*\n?\s*Date of Birth:\s*([^\n]+?))?(?=\s*\n?\s*(?:Time of Birth|Birth Place|$))', True),
            (r'Name:\s*([^\n]+?)(?:\s*\n?\s*Date of Birth:\s*([^\n]+?))?(?:\s*\n?\s*Gender:\s*([^\n]+?))?(?=\s*\n?\s*(?:Time of Birth|Birth Place|$))', False),
        ]

        name, gender, dob = None, None, None

        for pattern, is_gender_first in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if not match:
                continue

            raw_name = match.group(1).strip() if match.group(1) else None
            name = T5UserProfile._clean_name(raw_name) if raw_name else None

            if is_gender_first:
                raw_gender = match.group(2).strip() if match.group(2) else None
                raw_dob = match.group(3).strip() if match.group(3) else None
            else:
                raw_dob = match.group(2).strip() if match.group(2) else None
                raw_gender = match.group(3).strip() if match.group(3) else None

            if raw_dob:
                dob = date_parser.parse(raw_dob)
            if raw_gender:
                gender = normalize_gender(raw_gender)

            break

        # 单独提取缺失的字段
        if not name:
            name = T5UserProfile._extract_name_fallback(text)
        if not dob:
            dob = T5UserProfile._extract_dob_fallback(text)
        if not gender:
            gender = T5UserProfile._extract_gender_fallback(text)

        return name, gender, dob

    @staticmethod
    def _extract_name_fallback(text: str) -> Optional[str]:
        """备用姓名提取"""
        patterns = [
            r'(?:Me\s+)?Name:\s*([^\n\r,]+)',
            r'^([^\n\r,]+?)(?:\s*\n|\s+Date|\s+Gender)',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                name = T5UserProfile._clean_name(match.group(1))
                if name:
                    return name
        return None

    @staticmethod
    def _extract_dob_fallback(text: str) -> Optional[str]:
        """备用 DOB 提取"""
        patterns = [
            r'Date of Birth:\s*(\d{1,2}[-/]\d{1,2}[-/]\d{4})',
            r'Date of Birth:\s*(\d{1,2}\s+[a-zA-Z]+\s+\d{4})',
            r'Date of Birth:\s*([a-zA-Z]+\s+\d{1,2},?\s+\d{4})',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                dob = date_parser.parse(match.group(1))
                if dob:
                    return dob
        return None

    @staticmethod
    def _extract_gender_fallback(text: str) -> Optional[str]:
        """备用性别提取"""
        match = re.search(r'Gender:\s*([^\n\r,\s]+)', text, re.IGNORECASE)
        if match:
            return normalize_gender(match.group(1))
        return None


# ============================================================================
# 工具函数
# ============================================================================

def normalize_gender(raw_gender: str) -> Optional[str]:
    """标准化性别"""
    if not raw_gender:
        return None
    gender = re.sub(r'[^\w]', '', raw_gender.strip().lower())
    return GENDER_MAP.get(gender)


def calculate_age(date_string: str, reference_date: datetime = None) -> Optional[int]:
    """根据出生日期计算年龄"""
    ref_date = reference_date if reference_date else datetime.now()

    if not date_string or date_string == "none":
        return None

    try:
        birthday = datetime.strptime(date_string, "%Y-%m-%d")
    except ValueError:
        logging.error(f"Invalid date format for age calculation: {date_string}")
        return None

    age = ref_date.year - birthday.year
    if ref_date.month < birthday.month or (ref_date.month == birthday.month and ref_date.day < birthday.day):
        age -= 1
    return age


def resolve_dob_ambiguity(model_dob: str, msc_dict: List[dict]) -> str:
    """
    DOB 歧义消解：当月份和日期都 <=12 时，通过对话上下文推断正确格式
    """
    if not model_dob or '-' not in model_dob:
        return model_dob

    try:
        year, month, day = map(int, model_dob.split('-'))
    except Exception:
        return model_dob

    if month >= 13 or day >= 13 or month == 0 or day == 0:
        return model_dob

    all_text = " ".join(m['text'] for m in msc_dict if m.get('from_user', False))
    all_text_lower = all_text.lower()

    month_to_names = {
        1: ['january', 'jan'], 2: ['february', 'feb'], 3: ['march', 'mar'],
        4: ['april', 'apr'], 5: ['may'], 6: ['june', 'jun'],
        7: ['july', 'jul'], 8: ['august', 'aug'], 9: ['september', 'sep', 'sept'],
        10: ['october', 'oct'], 11: ['november', 'nov'], 12: ['december', 'dec'],
    }

    for name in month_to_names.get(month, []):
        if name in all_text_lower:
            return model_dob

    # 提取所有日期进行格式推断
    fmt_is_dd_mm = _infer_date_format_from_context(all_text, year)
    if fmt_is_dd_mm is None:
        return model_dob

    # 应用推断的格式
    raw_first, raw_second = _find_matching_date_parts(all_text, year)
    if raw_first is None:
        return model_dob

    # 只有当找到的日期包含与模型输出相同的月/日数字时，才应用格式推断
    # 避免将其他人的日期（如 "His birthday is 12/21/2001"）误用为格式参考
    if sorted([raw_first, raw_second]) != sorted([month, day]):
        return model_dob

    if fmt_is_dd_mm:
        raw_day, raw_month = raw_first, raw_second
    else:
        raw_day, raw_month = raw_second, raw_first

    if raw_month == month and raw_day == day:
        return model_dob
    return f"{year:04d}-{raw_month:02d}-{raw_day:02d}"


def _infer_date_format_from_context(text: str, target_year: int) -> Optional[bool]:
    """从上下文中推断日期格式（True=DD-MM, False=MM-DD, None=无法推断）"""
    dobs = extract_dobs_from_text(text)

    for dob_str, has_month_name in dobs:
        if has_month_name:
            continue

        parsed = parse_numeric_dob_parts(dob_str)
        for d_, m_, y_ in parsed:
            if y_ != target_year:
                continue
            if d_ > 12 and m_ <= 12:
                return True
            elif m_ > 12 and d_ <= 12:
                return False

    return None


def _find_matching_date_parts(text: str, target_year: int) -> Tuple[Optional[int], Optional[int]]:
    """找到与目标年份匹配的日期部分"""
    dobs = extract_dobs_from_text(text)

    for dob_str, has_month_name in dobs:
        if has_month_name:
            continue

        parsed = parse_numeric_dob_parts(dob_str)
        for d_, m_, y_ in parsed:
            if y_ == target_year:
                return d_, m_

    return None, None


def extract_dobs_from_text(text: str) -> List[Tuple[str, bool]]:
    """从文本中提取所有可能的 DOB"""
    dobs = []

    month_patterns = [
        rf'(\d{{1,2}})\s+({"|".join(MONTH_NAMES_LIST)})\s+(\d{{2,4}})',
        rf'({"|".join(MONTH_NAMES_LIST)})\s+(\d{{1,2}})[,\s]+(\d{{2,4}})',
    ]
    for pattern in month_patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            dobs.append((match.group(0), True))

    numeric_patterns = [
        r'\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b',
        r'\b(\d{8})\b',
    ]
    for pattern in numeric_patterns:
        for match in re.finditer(pattern, text):
            dobs.append((match.group(0), False))

    return dobs


def parse_numeric_dob_parts(dob_str: str) -> List[Tuple[int, int, int]]:
    """解析纯数字 DOB 为可能的 (day, month, year) 组合"""
    cleaned = re.sub(r'[-/\s]', '', dob_str)

    if len(cleaned) == 8:
        return [
            (int(cleaned[0:2]), int(cleaned[2:4]), int(cleaned[4:8])),
            (int(cleaned[2:4]), int(cleaned[0:2]), int(cleaned[4:8])),
        ]

    parts = re.split(r'[-/]', dob_str)
    if len(parts) == 3:
        first, second, year = int(parts[0]), int(parts[1]), int(parts[2])
        if year < 100:
            year = 1900 + year if year >= 20 else 2000 + year
        return [(first, second, year), (second, first, year)]

    return []


# ============================================================================
# 向后兼容的别名
# ============================================================================

# 保持向后兼容的函数别名
parse_and_validate_dob = date_parser.parse
re_match_profile = T5UserProfile._extract_from_template
clean_name = T5UserProfile._clean_name
validate_gender = normalize_gender
_extract_dobs_from_text = extract_dobs_from_text
_parse_numeric_dob = parse_numeric_dob_parts
_resolve_dob_ambiguity = resolve_dob_ambiguity


# ============================================================================
# 主程序入口（测试用）
# ============================================================================

if __name__ == "__main__":
    texts = [
        "Me Name: Mya Parker Date of Birth: 5-25-2005 Gender: female Ex boyfriend Name: Miles Murray Date of Birth: 8-12-2004 Gender: male",
        "Me Name: Mya Parker Date of Birth: January 15, 2000 Gender: female Ex boyfriend Name: Miles Murray Date of Birth: 8-12-2004 Gender: male",
        "Me Name: Mya Parker \nDate of Birth: 5-25-2005 \nGender: female Ex boyfriend \nName: Miles Murray \nDate of Birth: 8-12-2004\nGender: male",
        "Name: User_415992388\nGender: Female\nDate of Birth: 12-11-2006\nTime of Birth: 8:30 AM\nBirth Place: rairkalan, panipat",
        "Name: User_415992388\nGender: Female\nDate of Birth: 19 December 2004\nTime of Birth: 8:30 AM\nBirth Place: rairkalan, panipat",
        "Name: Shatakshi Chaturvedi\nGender: Female\nDate of Birth: January 10, 2000\nTime of Birth: 8:15 PM\nBirth Place: Varanasi",
    ]
    for text in texts:
        print(re_match_profile(text))
