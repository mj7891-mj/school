"""业务常量：与前端约定的下拉项与状态文案"""

META = {
    'lostCategories': ['证件卡片', '电子设备', '钥匙门禁', '书包背包', '书籍资料',
                       '衣物饰品', '雨伞水杯', '其他'],
    'goodsCategories': ['教材书籍', '数码电子', '生活用品', '运动器材', '服饰鞋包',
                        '美妆个护', '票券卡券', '其他'],
    'campuses': ['主校区', '东校区', '西校区', '南校区', '研究生院区'],
    'conditions': ['全新', '几乎全新', '轻微使用痕迹', '明显使用痕迹'],
    'reportReasons': ['虚假信息', '违禁物品', '价格欺诈', '骚扰辱骂', '涉嫌诈骗', '其他违规'],
}

# 信息 / 商品 / 订单状态
STATUS_TEXT = {
    'open': '寻找中', 'claimed': '认领处理中', 'completed': '已完成', 'removed': '已下架',
    'on_sale': '在售', 'locked': '交易中', 'sold': '已售出',
    'pending': '待确认', 'confirmed': '待完成', 'cancelled': '已取消',
    'approved': '已通过', 'rejected': '已驳回',
    'resolved': '已处理', 'dismissed': '已驳回',
}

# 认领申请状态
CLAIM_STATUS_TEXT = {
    'pending': '待审批', 'approved': '已通过', 'rejected': '已驳回', 'completed': '已完成',
}

# 举报状态
REPORT_STATUS_TEXT = {'pending': '待审核', 'resolved': '已处理', 'dismissed': '已驳回'}
