"""进项票费用科目映射规则引擎测试。"""
from invoice2kingdee.matcher import (
    extract_region, to_province, is_same_location,
    AccountMatcher, MappingConfig, MappingRule,
)


def test_extract_region():
    assert extract_region("湖北华中和科技有限公司") == "湖北"
    assert extract_region("武汉浙三爷文化创意有限公司") == "武汉"
    assert extract_region("成都蛮又多信息科技有限公司") == "成都"
    assert extract_region("北京XX公司") == "北京"
    assert extract_region("中国石化销售股份有限公司湖北武汉分公司") == "湖北"
    assert extract_region("湖北武汉某服务有限公司") == "湖北"
    assert extract_region(None) is None
    assert extract_region("无地域公司") is None


def test_to_province():
    assert to_province("武汉") == "湖北"
    assert to_province("湖北") == "湖北"
    assert to_province("深圳") == "广东"
    assert to_province("北京") == "北京"  # 直辖市自映射
    assert to_province("未知") is None


def test_is_same_location_province_city():
    # 省名 vs 同省下城市 → 同省
    assert is_same_location("湖北华中和科技有限公司", "武汉浙三爷文化创意有限公司") is True
    assert is_same_location(
        "中国石化销售股份有限公司湖北武汉分公司",
        "中国铁路武汉局集团有限公司",
    ) is True
    assert is_same_location("湖北武汉某服务有限公司", "武汉甲公司") is True
    # 城市 vs 同省另一城市 → 同省
    assert is_same_location("深圳XX公司", "广州XX公司") is True
    # 不同省 → 异省
    assert is_same_location("成都蛮又多信息科技有限公司", "武汉浙三爷文化创意有限公司") is False
    # 直辖市各自独立
    assert is_same_location("北京XX公司", "天津XX公司") is False
    # 无法判定
    assert is_same_location("无地域公司", "武汉XX公司") is None


def _cfg():
    return MappingConfig(
        rules=[
            MappingRule(id="accommodation", item_keywords=["住宿", "酒店"],
                        target_account="6602.01"),
            MappingRule(id="remote_dining", item_keywords=["餐饮", "餐费"],
                        location="remote", target_account="6602.01"),
            MappingRule(id="local_dining", item_keywords=["餐饮", "餐费"],
                        location="local", target_account="6602.04"),
        ],
        default_account="6602.08",
    )


def test_match_by_item_keyword():
    m = AccountMatcher(_cfg())
    assert m.match(["*住宿服务*住宿费"], "成都A公司", "武汉B公司") == "6602.01"


def test_match_dining_local_vs_remote():
    m = AccountMatcher(_cfg())
    # 同省餐饮 → 招待费
    assert m.match(["*餐饮服务*餐费"], "湖北A公司", "武汉B公司") == "6602.04"
    # 异省餐饮 → 差旅费
    assert m.match(["*餐饮服务*餐费"], "成都A公司", "武汉B公司") == "6602.01"


def test_match_location_undetermined_falls_to_default():
    m = AccountMatcher(_cfg())
    # 餐饮但地域无法判定 → local/remote 规则都不匹配 → 兜底
    assert m.match(["*餐饮服务*餐费"], "无地域A公司", "无地域B公司") == "6602.08"


def test_match_default_account():
    m = AccountMatcher(_cfg())
    # 无关键词命中 → 兜底
    assert m.match(["*信息技术服务*技术服务费"], "成都A公司", "武汉B公司") == "6602.08"
