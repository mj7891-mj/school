"""把原始 JSON 数据（data/db_原始数据.json）导入 Django 数据库

用法：
    python manage.py import_json
    python manage.py import_json --path "data/db_原始数据.json"
    python manage.py import_json --flush     # 先清空业务表再导入
"""
import json
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from app01.models import (AuthToken, Claim, Goods, Item, Notification, Order,
                          Report, User)

DEFAULT_JSON = Path(__file__).resolve().parents[3] / 'data' / 'db_原始数据.json'


def parse_dt(text, fallback=None):
    """把 'YYYY-MM-DD HH:MM:SS' / 'YYYY-MM-DD' 解析为 datetime"""
    if not text:
        return fallback or datetime.now()
    text = str(text).strip()
    for pattern in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return fallback or datetime.now()


class Command(BaseCommand):
    help = '从原项目的 data/db.json 导入数据到 Django 数据库'

    def add_arguments(self, parser):
        parser.add_argument('--path', default=str(DEFAULT_JSON), help='db.json 路径')
        parser.add_argument('--flush', action='store_true', help='导入前清空业务表')

    def handle(self, *args, **options):
        path = Path(options['path'])
        if not path.exists():
            self.stderr.write('找不到数据文件：%s' % path)
            return
        raw = json.loads(path.read_text(encoding='utf-8'))

        if options['flush']:
            for model in (AuthToken, Notification, Report, Order, Claim, Goods, Item, User):
                model.objects.all().delete()
            self.stdout.write('已清空原有业务数据')

        # ---------------- 用户 ----------------
        for u in raw.get('users', []):
            User.objects.update_or_create(
                id=u['id'],
                defaults=dict(
                    name=u['name'], password=u['password'], role=u.get('role', 'user'),
                    campus=u.get('campus', ''), banned=bool(u.get('banned')),
                    phone=u.get('phone', ''), created_at=parse_dt(u.get('createdAt')),
                ),
            )
        self.stdout.write('用户 %d 条' % len(raw.get('users', [])))

        # ---------------- 失物信息 ----------------
        for it in raw.get('items', []):
            owner = User.objects.filter(id=it['ownerId']).first()
            if not owner:
                self.stderr.write('跳过信息 %s：发布者不存在' % it['id'])
                continue
            Item.objects.update_or_create(
                id=it['id'],
                defaults=dict(
                    type=it.get('type', 'lost'), title=it['title'], category=it['category'],
                    campus=it['campus'], place=it['place'], event_time=it.get('eventTime', ''),
                    description=it['description'], contact=it.get('contact', ''),
                    image=it.get('image', ''), reward=it.get('reward', ''), owner=owner,
                    status=it.get('status', 'open'), prev_status=it.get('prevStatus', ''),
                    views=it.get('views', 0), created_at=parse_dt(it.get('createdAt')),
                    logs=it.get('logs', []),
                ),
            )
        self.stdout.write('失物信息 %d 条' % len(raw.get('items', [])))

        # ---------------- 认领申请 ----------------
        for c in raw.get('claims', []):
            item = Item.objects.filter(id=c['itemId']).first()
            applicant = User.objects.filter(id=c['applicantId']).first()
            if not item or not applicant:
                self.stderr.write('跳过认领 %s：关联对象不存在' % c['id'])
                continue
            Claim.objects.update_or_create(
                id=c['id'],
                defaults=dict(item=item, applicant=applicant, message=c.get('message', ''),
                              status=c.get('status', 'pending'),
                              created_at=parse_dt(c.get('createdAt')), logs=c.get('logs', [])),
            )
        self.stdout.write('认领申请 %d 条' % len(raw.get('claims', [])))

        # ---------------- 二手商品 ----------------
        for g in raw.get('goods', []):
            owner = User.objects.filter(id=g['ownerId']).first()
            if not owner:
                self.stderr.write('跳过商品 %s：卖家不存在' % g['id'])
                continue
            Goods.objects.update_or_create(
                id=g['id'],
                defaults=dict(
                    title=g['title'], category=g['category'], campus=g['campus'],
                    price=float(g.get('price') or 0), condition=g.get('condition', ''),
                    description=g['description'], image=g.get('image', ''), owner=owner,
                    status=g.get('status', 'on_sale'), prev_status=g.get('prevStatus', ''),
                    views=g.get('views', 0), created_at=parse_dt(g.get('createdAt')),
                    logs=g.get('logs', []),
                ),
            )
        self.stdout.write('二手商品 %d 条' % len(raw.get('goods', [])))

        # ---------------- 订单 ----------------
        for o in raw.get('orders', []):
            goods = Goods.objects.filter(id=o['goodsId']).first()
            buyer = User.objects.filter(id=o['buyerId']).first()
            seller = User.objects.filter(id=o['sellerId']).first()
            if not goods or not buyer or not seller:
                self.stderr.write('跳过订单 %s：关联对象不存在' % o['id'])
                continue
            Order.objects.update_or_create(
                id=o['id'],
                defaults=dict(goods=goods, buyer=buyer, seller=seller,
                              price=float(o.get('price') or 0),
                              status=o.get('status', 'pending'),
                              created_at=parse_dt(o.get('createdAt')),
                              updated_at=parse_dt(o.get('updatedAt'), parse_dt(o.get('createdAt'))),
                              logs=o.get('logs', [])),
            )
        self.stdout.write('订单 %d 条' % len(raw.get('orders', [])))

        # ---------------- 举报 ----------------
        for r in raw.get('reports', []):
            reporter = User.objects.filter(id=r['reporterId']).first()
            if not reporter:
                self.stderr.write('跳过举报 %s：举报人不存在' % r['id'])
                continue
            handler = User.objects.filter(id=r.get('handlerId') or '').first()
            Report.objects.update_or_create(
                id=r['id'],
                defaults=dict(target_type=r['targetType'], target_id=r['targetId'],
                              reporter=reporter, reason=r.get('reason', ''),
                              detail=r.get('detail', ''), status=r.get('status', 'pending'),
                              created_at=parse_dt(r.get('createdAt')),
                              handled_at=parse_dt(r['handledAt']) if r.get('handledAt') else None,
                              handler=handler, action=r.get('action', ''),
                              note=r.get('note', '')),
            )
        self.stdout.write('举报 %d 条' % len(raw.get('reports', [])))

        # ---------------- 通知 ----------------
        for n in raw.get('notifications', []):
            user = User.objects.filter(id=n['userId']).first()
            if not user:
                continue
            Notification.objects.update_or_create(
                id=n['id'],
                defaults=dict(user=user, text=n.get('text', ''), kind=n.get('kind', 'system'),
                              read=bool(n.get('read')),
                              created_at=parse_dt(n.get('createdAt'))),
            )
        self.stdout.write('通知 %d 条' % len(raw.get('notifications', [])))

        self.stdout.write(self.style.SUCCESS(
            '导入完成：用户 %d / 信息 %d / 认领 %d / 商品 %d / 订单 %d / 举报 %d' % (
                User.objects.count(), Item.objects.count(), Claim.objects.count(),
                Goods.objects.count(), Order.objects.count(), Report.objects.count())))
