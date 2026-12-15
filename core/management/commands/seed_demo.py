"""一键生成可演示数据：校区、分类、配置、账号、内容、订单、举报与通知。"""
import io
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone
from PIL import Image, ImageDraw

from accounts.models import StudentVerification, User
from accounts.services import ensure_groups
from core.models import Announcement, Campus, Category, SystemConfig
from lostfound.models import ClaimApplication, LostFoundItem
from market.models import Product, ProductReview
from moderation.models import Report, SensitiveWord
from notifications.models import Notification
from orders.models import Order, OrderLog, PaymentRecord


def make_image(text, color):
    image = Image.new('RGB', (640, 420), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle([24, 24, 616, 396], outline=(255, 255, 255), width=3)
    draw.text((60, 180), text, fill=(255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=82)
    return ContentFile(buffer.getvalue(), name='demo.jpg')


class Command(BaseCommand):
    help = '生成演示数据（校区/分类/账号/内容/订单/举报/通知）'

    def handle(self, *args, **options):
        ensure_groups()

        campuses = []
        for index, (name, code) in enumerate([
            ('东校区', 'EAST'), ('西校区', 'WEST'), ('南校区', 'SOUTH'),
        ]):
            campus, _ = Campus.objects.update_or_create(
                code=code, defaults={'name': name, 'is_active': True, 'sort': index,
                                     'address': '%s 教学区' % name})
            campuses.append(campus)

        lost_categories = ['证件卡类', '电子设备', '书籍资料', '衣物饰品', '钥匙钱包', '其他']
        market_categories = ['教材资料', '数码产品', '生活用品', '运动器材', '服饰鞋包', '其他']
        for index, name in enumerate(lost_categories):
            Category.objects.get_or_create(scope='lostfound', parent=None, name=name,
                                           defaults={'sort': index})
        for index, name in enumerate(market_categories):
            Category.objects.get_or_create(scope='market', parent=None, name=name,
                                           defaults={'sort': index})

        SystemConfig.set('REVIEW_BEFORE_PUBLISH', 'true', '发布内容是否需要先审后发')
        SystemConfig.set('CLAIM_TIMEOUT_DAYS', '7', '认领申请超时天数')
        SystemConfig.set('PRODUCT_EXPIRE_DAYS', '30', '商品有效期（天）')
        SystemConfig.set('CONTACT_EMAIL', 'support@campus-loop.local', '平台联系邮箱')

        Announcement.objects.get_or_create(
            title='欢迎使用拾光平台',
            defaults={
                'content': '失物招领与二手交易均需实名校园认证；线下交易请选择校内公共区域。',
                'is_active': True,
            },
        )

        admin = self._user('第五个季节', '9178666', '第五个季节', campuses[0], '信息中心',
                           verified=True, groups=['admin', 'auditor'], superuser=True)
        auditor = self._user('王俊杰', '123456', '王俊杰', campuses[0], '学工处',
                             verified=True, groups=['auditor'])
        students = [
            self._user('陈思远', '123456', '陈思远', campuses[0], '计算机学院',
                       verified=True, credit=100),
            self._user('李若彤', '123456', '李若彤', campuses[1], '外国语学院',
                       verified=True, credit=96),
            self._user('王浩然', '123456', '王浩然', campuses[2], '机械工程学院',
                       verified=True, credit=88),
        ]
        pending_user = self._user('赵一鸣', '123456', '赵一鸣', campuses[0], '艺术学院',
                                  verified=False, credit=100)

        StudentVerification.objects.get_or_create(
            user=pending_user, student_no=pending_user.student_no,
            defaults={'real_name': '赵一鸣', 'status': 'pending'},
        )

        if LostFoundItem.objects.exists():
            self.stdout.write(self.style.WARNING('已存在业务数据，跳过示例内容生成'))
            return

        lost_category = Category.objects.filter(scope='lostfound').first()
        market_category = Category.objects.filter(scope='market').first()
        now = timezone.now()

        item_rows = [
            ('found', '图书馆三楼捡到一张校园卡', '实体校园卡，姓名陈*，请失主描述学号后四位',
             lost_categories[0], campuses[0], '图书馆三楼自习区', '宿管值班室', 1, 'active', 128),
            ('lost', '丢失黑色蓝牙耳机一副', '耳机盒有磨损，右耳偶尔断连，望拾到联系',
             lost_categories[1], campuses[0], '三食堂二楼', '', 0, 'active', 96),
            ('lost', '寻找《数据结构》教材', '书内有大量笔记，扉页写了名字缩写 C.H.',
             lost_categories[2], campuses[1], '西区教学楼 B203', '', 1, 'claiming', 74),
            ('found', '拾到一串宿舍钥匙', '钥匙扣是蓝色小鲸鱼，共三把钥匙',
             lost_categories[4], campuses[2], '南校区操场看台', '南门保安亭', 0, 'handover', 55),
            ('found', '捡到学生证一张', '已交至学工处，请携带证明领取',
             lost_categories[0], campuses[1], '西区食堂门口', '学工处', 0, 'returned', 210),
            ('lost', '丢失粉色保温杯', '杯身有卡通贴纸，杯盖为白色',
             lost_categories[5], campuses[0], '东区实验楼 401', '', 0, 'closed', 43),
        ]
        items = []
        for idx, (type_, title, desc, category, campus, location, storage, visibility,
                  status, views) in enumerate(item_rows):
            publisher = students[idx % len(students)]
            item = LostFoundItem.objects.create(
                type=type_, title=title, description=desc,
                category=Category.objects.filter(scope='lostfound', name=category).first() or lost_category,
                campus=campus.name, location=location, storage_place=storage,
                happened_at=now - timedelta(days=idx + 1),
                contact='1380000%04d' % (1000 + idx),
                contact_visibility='after_claim' if visibility else 'public',
                publisher=publisher, status=status,
                review_status='approved' if status != 'pending' else 'pending',
                view_count=views,
                expires_at=now + timedelta(days=60),
            )
            item.images.create(image=make_image('拾光 · %s' % title[:8], (79, 70, 229)), sort=0)
            items.append(item)

        LostFoundItem.objects.create(
            type='lost', title='待审核：丢失一卡通', description='用于演示审核队列的待审核内容',
            category=lost_category, campus=campuses[0].name, location='一食堂',
            happened_at=now, publisher=students[2], status='pending', review_status='pending',
            expires_at=now + timedelta(days=60),
        )

        claim_item = items[2]
        claim = ClaimApplication.objects.create(
            item=claim_item, applicant=students[0], status='approved',
            proof_text='书内扉页写着 C.H.，第三章有我用荧光笔标记的重点，可以拍照核对。',
            reviewed_by=claim_item.publisher, reviewed_at=now - timedelta(hours=5),
            handover_location='西区图书馆一楼',
        )
        claim.evidences.create(image=make_image('凭证 1', (13, 148, 136)), sort=0)
        claim_item.claim_count = 1
        claim_item.save(update_fields=['claim_count'])

        ClaimApplication.objects.create(
            item=items[3], applicant=students[1], status='pending',
            proof_text='钥匙扣是蓝色小鲸鱼，我可以描述另外两把钥匙的颜色和挂件。',
        )
        items[3].claim_count = 1
        items[3].save(update_fields=['claim_count'])

        product_rows = [
            ('九成新 iPad 2021 64G', '考研自用，屏幕无划痕，配原装充电器', 1699, 2499, 'like_new',
             market_categories[1], campuses[0], 'active', 320),
            ('考研数学全套资料', '张宇基础+强化，含真题册，笔记完整', 60, 180, 'good',
             market_categories[0], campuses[0], 'active', 258),
            ('捷安特山地车', '骑了一年，刹车与变速正常，送车锁', 480, 1299, 'good',
             market_categories[3], campuses[1], 'active', 405),
            ('宿舍小冰箱 50L', '毕业转让，制冷正常，需自提', 260, 599, 'fair',
             market_categories[2], campuses[2], 'active', 132),
            ('全新四六级真题册', '买重了，未拆封', 25, 45, 'new',
             market_categories[0], campuses[1], 'sold', 188),
            ('可折叠书桌', '桌面有轻微使用痕迹，可折叠收纳', 80, 199, 'good',
             market_categories[2], campuses[0], 'offline', 76),
        ]
        products = []
        for idx, (title, desc, price, original, condition, category, campus, status,
                  views) in enumerate(product_rows):
            seller = students[(idx + 1) % len(students)]
            product = Product.objects.create(
                title=title, description=desc, price=Decimal(price),
                original_price=Decimal(original), condition=condition,
                category=Category.objects.filter(scope='market', name=category).first() or market_category,
                campus=campus.name, trade_location='%s 快递驿站门口' % campus.name,
                seller=seller, status=status,
                review_status='approved' if status != 'pending' else 'pending',
                view_count=views,
                expires_at=now + timedelta(days=30),
            )
            product.images.create(image=make_image('拾光市集 · %s' % title[:6], (217, 119, 6)), sort=0)
            products.append(product)

        Product.objects.create(
            title='待审核：宿舍台灯', description='用于演示审核队列的待审核商品',
            price=Decimal('35.00'), condition='good', category=market_category,
            campus=campuses[0].name, seller=students[0], status='pending',
            review_status='pending', expires_at=now + timedelta(days=30),
        )

        sold_product = products[4]
        buyer = students[0] if sold_product.seller_id != students[0].pk else students[1]
        order = Order.objects.create(
            order_no='ODDEMO202601010001', product=sold_product, buyer=buyer,
            seller=sold_product.seller, amount=sold_product.price,
            status='completed', trade_method='meetup',
            trade_location='东校区图书馆一楼', trade_time='1 月 1 日 15:00',
            confirmed_at=now - timedelta(days=3), delivered_at=now - timedelta(days=2),
            completed_at=now - timedelta(days=1),
        )
        OrderLog.objects.create(order=order, from_status='', to_status='pending',
                                operator=buyer, role='buyer', remark='买家提交订单')
        OrderLog.objects.create(order=order, from_status='pending', to_status='awaiting_trade',
                                operator=sold_product.seller, role='seller', remark='卖家确认订单')
        OrderLog.objects.create(order=order, from_status='awaiting_trade', to_status='trading',
                                operator=sold_product.seller, role='seller', remark='卖家已交付商品')
        OrderLog.objects.create(order=order, from_status='trading', to_status='completed',
                                operator=buyer, role='buyer', remark='买家确认收货')
        PaymentRecord.objects.create(order=order, method='mock', amount=order.amount,
                                     status='paid', paid_at=order.completed_at,
                                     transaction_no='PAY%s001' % order.order_no)
        sold_product.status = 'sold'
        sold_product.sold_at = order.completed_at
        sold_product.save(update_fields=['status', 'sold_at'])
        ProductReview.objects.create(
            order=order, rater=buyer, ratee=sold_product.seller, score=5,
            tags='描述相符,沟通顺畅', content='书很新，学长人很好，推荐。',
            is_anonymous=False,
        )

        pending_order = Order.objects.create(
            order_no='ODDEMO202601020002', product=products[0], buyer=students[2],
            seller=products[0].seller, amount=products[0].price, status='pending',
            trade_method='meetup', trade_location='东校区快递驿站',
            trade_time='本周三下午', remark='希望当面验机',
        )
        PaymentRecord.objects.create(order=pending_order, method='mock',
                                     amount=pending_order.amount, status='unpaid',
                                     transaction_no='PAY%s002' % pending_order.order_no)
        OrderLog.objects.create(order=pending_order, from_status='', to_status='pending',
                                operator=students[2], role='buyer', remark='买家提交订单')
        products[0].status = 'reserved'
        products[0].save(update_fields=['status'])

        Report.objects.create(
            reporter=students[1], target_type='product', target_id=str(products[5].pk),
            reason_type='fake', description='商品描述与实物不符，疑似虚假信息',
            status='pending',
        )
        Report.objects.create(
            reporter=students[0], target_type='item', target_id=str(items[0].pk),
            reason_type='other', description='联系方式疑似营销号，请核实',
            status='resolved', handler=auditor, handled_at=now - timedelta(hours=2),
            result_action='dismiss', result_remark='核实为正常信息',
        )

        for word, level in [('代考', 'block'), ('刷单', 'block'), ('加微信', 'warn')]:
            SensitiveWord.objects.get_or_create(word=word, defaults={'level': level})

        Notification.objects.create(
            recipient=students[0], title='欢迎加入拾光',
            content='完成校园认证后即可发布失物信息与二手商品。',
            url='/', verb='system',
        )
        Notification.objects.create(
            recipient=students[1], actor=students[2], title='收到新的认领申请',
            content='王同学申请认领《丢失黑色蓝牙耳机一副》', url='/my/claims/', verb='claim',
        )
        Notification.objects.create(
            recipient=students[2], title='订单已创建',
            content='你在拾光市集提交的订单等待卖家确认', url='/my/orders/', verb='order',
        )

        self.stdout.write(self.style.SUCCESS(
            '演示数据生成完成：管理员 第五个季节/9178666、审核员 王俊杰/123456、'
            '学生 陈思远、李若彤、王浩然/123456'))

    def _user(self, username, password, nickname, campus, college, verified=False,
              groups=None, credit=100, superuser=False):
        user = User.objects.filter(username=username).first()
        if user is None:
            user = User.objects.create_user(username=username, password=password,
                                            nickname=nickname, campus=campus.name,
                                            college=college, phone='1380000%04d' % random.randint(0, 9999),
                                            student_no='S%s' % (1000 + User.objects.count()))
        user.nickname = nickname
        user.campus = campus.name
        user.college = college
        user.is_student_verified = verified
        user.credit_score = credit
        if superuser:
            user.is_staff = True
            user.is_superuser = True
        user.set_password(password)
        user.save()
        for name in groups or ['student']:
            group, _ = Group.objects.get_or_create(name=name)
            user.groups.add(group)
        return user
