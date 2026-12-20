"""进项票费用科目映射规则引擎。

根据发票项目关键词、销售方与购买方的地域关系（本地/外地），
将进项发票映射到对应的费用科目。规则以声明式配置驱动（见 config.yaml
的 mapping_rules 段），按顺序匹配，首条命中即生效，未命中用兜底科目。

地域判断：从公司名称中提取「地域标识」——省份或城市。判断本地/外地时以
「是否同省」为准：例如购买方「湖北XX公司」与销售方「武汉XX公司」同属湖北，
视为本地。直辖市自身即省级单位，直接比较。无法判定时返回 None。
"""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

# 省份 → 下辖主要城市（含省会）。用于把城市归一到省份后比较。
# 直辖市作为省级单位，其"城市"即自身。可按客户所在地扩充。
PROVINCE_CITIES: Dict[str, List[str]] = {
    "北京": ["北京"], "上海": ["上海"], "天津": ["天津"], "重庆": ["重庆"],
    "广东": ["广州", "深圳", "珠海", "佛山", "东莞", "中山", "惠州", "汕头"],
    "江苏": ["南京", "苏州", "无锡", "常州", "南通", "徐州", "扬州"],
    "浙江": ["杭州", "宁波", "温州", "绍兴", "嘉兴", "金华", "台州"],
    "山东": ["济南", "青岛", "烟台", "潍坊", "临沂", "淄博"],
    "河南": ["郑州", "洛阳", "开封", "南阳", "新乡"],
    "河北": ["石家庄", "唐山", "保定", "廊坊", "秦皇岛"],
    "四川": ["成都", "绵阳", "德阳", "宜宾", "南充"],
    "湖北": ["武汉", "宜昌", "襄阳", "荆州", "黄石"],
    "湖南": ["长沙", "株洲", "湘潭", "衡阳", "岳阳"],
    "福建": ["福州", "厦门", "泉州", "漳州", "莆田"],
    "安徽": ["合肥", "芜湖", "蚌埠", "马鞍山"],
    "江西": ["南昌", "赣州", "九江", "景德镇"],
    "陕西": ["西安", "咸阳", "宝鸡", "渭南"],
    "山西": ["太原", "大同", "临汾", "运城"],
    "辽宁": ["沈阳", "大连", "鞍山", "抚顺"],
    "吉林": ["长春", "吉林", "四平"],
    "黑龙江": ["哈尔滨", "齐齐哈尔", "牡丹江"],
    "云南": ["昆明", "大理", "丽江", "曲靖"],
    "贵州": ["贵阳", "遵义", "六盘水"],
    "广西": ["南宁", "桂林", "柳州", "北海"],
    "海南": ["海口", "三亚"],
    "甘肃": ["兰州", "敦煌", "天水"],
    "青海": ["西宁"], "宁夏": ["银川"], "新疆": ["乌鲁木齐", "喀什"],
    "内蒙古": ["呼和浩特", "包头"], "西藏": ["拉萨"],
}

# 城市/省份 → 所属省份（含直辖市自映射），用于地域归一
_REGION_TO_PROVINCE: Dict[str, str] = {}
for _prov, _cities in PROVINCE_CITIES.items():
    _REGION_TO_PROVINCE[_prov] = _prov
    for _c in _cities:
        _REGION_TO_PROVINCE[_c] = _prov

# 所有地域标识（省+市），按长度倒序避免短名误匹配（"保定"vs"北京"）
_ALL_REGIONS_SORTED = sorted(_REGION_TO_PROVINCE.keys(), key=len, reverse=True)


def extract_region(name: Optional[str]) -> Optional[str]:
    """从公司名称中提取地域标识（省份或城市名）。

    扫描完整公司名，优先返回名称中出现位置最靠前的地域标识；同一位置
    优先返回更长的地名，减少短词误匹配。例如「中国石化销售股份有限公司
    湖北武汉分公司」仍可识别湖北，「湖北武汉某公司」优先识别湖北。
    无法识别时返回 None。
    """
    if not name:
        return None
    matches = []
    for region in _ALL_REGIONS_SORTED:
        position = name.find(region)
        if position >= 0:
            matches.append((position, -len(region), region))
    if matches:
        return min(matches)[2]
    return None


def to_province(region: str) -> Optional[str]:
    """把城市或省份归一到所属省份。未知地域返回 None。"""
    return _REGION_TO_PROVINCE.get(region)


def is_same_location(buyer: Optional[str], seller: Optional[str]) -> Optional[bool]:
    """判断购买方与销售方是否同省（视为本地）。

    例：购买方「湖北XX」与销售方「武汉XX」同属湖北 → True（本地）。
    任一方地域无法识别时返回 None，交由调用方按"无法判定"处理。
    """
    br, sr = extract_region(buyer), extract_region(seller)
    if br is None or sr is None:
        return None
    bp, sp = to_province(br), to_province(sr)
    if bp is None or sp is None:
        return None
    return bp == sp


@dataclass
class MappingRule:
    """一条映射规则：项目关键词 + 地域条件 → 目标科目。"""
    id: str
    description: str = ""
    item_keywords: List[str] = field(default_factory=list)
    seller_keywords: List[str] = field(default_factory=list)
    location: str = "anywhere"  # anywhere=不限 / local=同城 / remote=异地
    target_account: str = ""


@dataclass
class MappingConfig:
    """映射规则集合与兜底科目。"""
    rules: List[MappingRule] = field(default_factory=list)
    default_account: str = ""


class AccountMatcher:
    """按规则将发票映射到费用科目。"""

    def __init__(self, config: MappingConfig):
        self.config = config

    def _match_item(self, rule: MappingRule, items: List[str]) -> bool:
        if not rule.item_keywords:
            return True
        text = " ".join(items)
        return any(kw in text for kw in rule.item_keywords)

    def _match_seller(self, rule: MappingRule, seller: Optional[str]) -> bool:
        if not rule.seller_keywords:
            return True
        return any(kw in (seller or "") for kw in rule.seller_keywords)

    def _match_location(self, rule: MappingRule, buyer: Optional[str],
                        seller: Optional[str]) -> bool:
        if rule.location == "anywhere":
            return True
        same = is_same_location(buyer, seller)
        if same is None:
            # 地域无法判定时，local/remote 规则不匹配，避免误判
            return False
        return same if rule.location == "local" else (not same)

    def match(self, items: List[str], buyer: Optional[str],
              seller: Optional[str]) -> str:
        """返回匹配到的费用科目代码；未命中返回兜底科目。"""
        for rule in self.config.rules:
            if (self._match_item(rule, items)
                    and self._match_seller(rule, seller)
                    and self._match_location(rule, buyer, seller)):
                return rule.target_account
        return self.config.default_account
