"""服务端渲染视图：每个页面对应一个模板，表单 POST 后重定向（PRG 模式）

页面与模板对应关系见 urls.py 与 templates/ 目录。
"""
import base64
from datetime import datetime, timedelta

from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .auth import admin_required, current_user, login_required
from .constants import META
from .forms import (ClaimForm, GoodsForm, ItemForm, LoginForm, OrderForm,
                    RegisterForm, ReportForm)
from .models import Claim, Goods, Item, Notification, Order, Report, User

# ------------------------------------------------------------------ 工具


def now():
    return datetime.now()


def fmt(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S') if dt else ''


def hash_pwd(pwd):
    import hashlib
    return hashlib.sha256(('campus-lost::' + str(pwd)).encode('utf-8')).hexdigest()


def gen_notice_id():
    import random
    import time
    return 'n%d%s' % (int(time.time() * 1000) % 100000000,
                      ''.join(random.choice('0123456789abcdef') for _ in range(4)))


def next_id(model, prefix):
    last = model.objects.filter(id__startswith=prefix).order_by('-id').first()
    if not last:
        return '%s%04d' % (prefix, 1)
    try:
        n = int(last.id[len(prefix):]) + 1
    except ValueError:
        n = model.objects.count() + 1
    return '%s%04d' % (prefix, n)


def push_log(obj, user, action, note=''):
    logs = list(obj.logs or [])
    logs.append({'at': fmt(now()), 'by': user.name, 'byId': user.id,
                 'action': action, 'note': note})
    obj.logs = logs
    obj.save(update_fields=['logs'])


def notify(user_id, text, kind='system'):
    uid = user_id.id if isinstance(user_id, User) else user_id
    Notification.objects.create(id=gen_notice_id(), user_id=uid,
                                text=text[:255], kind=kind, read=False)


def save_image(upload):
    """上传图片转 base64 data URL，直接存库，免配媒体目录"""
    if not upload:
        return ''
    if upload.size > 2 * 1024 * 1024:
        raise ValueError('图片不能超过 2MB')
    mime = upload.content_type or 'image/png'
    if not mime.startswith('image/'):
        raise ValueError('只能上传图片文件')
    data = base64.b64encode(upload.read()).decode('ascii')
    return 'data:%s;base64,%s' % (mime, data)


# ------------------------------------------------------------------ 登录注册
def login_view(request):
    if current_user(request):
        return redirect('dashboard')
    form = LoginForm(request.POST or None)
    reg_form = RegisterForm()
    if request.method == 'POST':
        if form.is_valid():
            name = form.cleaned_data['username'].strip()
            user = User.objects.filter(name=name).first()
            if not user or user.password != hash_pwd(form.cleaned_data['password']):
                form.add_error(None, '用户名或密码不正确')
            elif user.banned:
                form.add_error(None, '该账号已被封禁，如有疑问请联系管理员')
            else:
                request.session.flush()
                request.session['uid'] = user.id
                request.session.set_expiry(0)
                messages.success(request, '欢迎回来，%s' % user.name)
                return redirect('dashboard')
    return render(request, 'auth/login.html', {
        'form': form, 'reg_form': reg_form, 'mode': 'login',
        'stat_users': User.objects.count(),
        'stat_posts': Item.objects.count() + Goods.objects.count(),
    })


def register_view(request):
    if current_user(request):
        return redirect('dashboard')
    form = LoginForm()
    reg_form = RegisterForm(request.POST or None)
    if request.method == 'POST' and reg_form.is_valid():
        data = reg_form.cleaned_data
        name = data['username'].strip()
        if User.objects.filter(name=name).exists():
            reg_form.add_error('username', '该用户名已被注册')
        else:
            uid = 'u%d' % (User.objects.count() + 1)
            while User.objects.filter(id=uid).exists():
                uid = 'u%d' % (int(uid[1:]) + 1)
            user = User.objects.create(id=uid, name=name, password=hash_pwd(data['password']),
                                       role='user', campus=data['campus'], banned=False,
                                       phone='', created_at=now())
            request.session.flush()
            request.session['uid'] = user.id
            messages.success(request, '注册成功，已自动登录')
            return redirect('dashboard')
    return render(request, 'auth/login.html', {
        'form': form, 'reg_form': reg_form, 'mode': 'register',
        'stat_users': User.objects.count(),
        'stat_posts': Item.objects.count() + Goods.objects.count(),
    })


def logout_view(request):
    request.session.flush()
    messages.info(request, '已退出登录')
    return redirect('login')


# ------------------------------------------------------------------ 数据看板
@login_required
def dashboard(request):
    user = request.app_user
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)

    trend = []
    for i in range(13, -1, -1):
        d = today - timedelta(days=i)
        trend.append({
            'label': d.strftime('%m-%d'),
            'items': Item.objects.filter(created_at__date=d.date()).count(),
            'goods': Goods.objects.filter(created_at__date=d.date()).count(),
        })
    peak = max([t['items'] + t['goods'] for t in trend] + [1])
    for t in trend:
        t['h_items'] = round(t['items'] * 100.0 / peak, 1)
        t['h_goods'] = round(t['goods'] * 100.0 / peak, 1)

    week_start = today - timedelta(days=6)
    claims_total = Claim.objects.count()
    claims_done = Claim.objects.filter(status='completed').count()
    completed_orders = Order.objects.filter(status='completed')

    kpi = {
        'total_posts': Item.objects.count() + Goods.objects.count(),
        'week_posts': Item.objects.filter(created_at__gte=week_start).count() +
                      Goods.objects.filter(created_at__gte=week_start).count(),
        'open_items': Item.objects.filter(status='open').count(),
        'claim_rate': round(claims_done * 100.0 / claims_total, 1) if claims_total else 0,
        'turnover': round(float(completed_orders.aggregate(s=Sum('price'))['s'] or 0), 2),
        'sold_goods': Goods.objects.filter(status='sold').count(),
        'on_sale': Goods.objects.filter(status='on_sale').count(),
        'orders_completed': completed_orders.count(),
        'pending_reports': Report.objects.filter(status='pending').count(),
    }

    cat_counter = {}
    for cat in Item.objects.values_list('category', flat=True):
        cat_counter[cat] = cat_counter.get(cat, 0) + 1
    for cat in Goods.objects.values_list('category', flat=True):
        cat_counter[cat] = cat_counter.get(cat, 0) + 1
    categories = sorted(cat_counter.items(), key=lambda kv: kv[1], reverse=True)[:6]
    cat_peak = max([v for _, v in categories] + [1])
    categories = [{'label': k, 'value': v, 'pct': round(v * 100.0 / cat_peak, 1)}
                  for k, v in categories]

    funnel = [
        {'label': '认领申请', 'value': claims_total, 'pct': 100},
        {'label': '审核通过',
         'value': Claim.objects.filter(status__in=('approved', 'completed')).count(),
         'pct': round(Claim.objects.filter(status__in=('approved', 'completed')).count() * 100.0 / claims_total, 1) if claims_total else 0},
        {'label': '完成交接', 'value': claims_done,
         'pct': round(claims_done * 100.0 / claims_total, 1) if claims_total else 0},
    ]

    activities = []
    for it in Item.objects.select_related('owner')[:30]:
        activities.append({'text': '%s 发布%s：%s' % (
            it.owner.name, it.get_type_display(), it.title),
            'at': it.created_at, 'kind': 'item'})
    for g in Goods.objects.select_related('owner')[:30]:
        activities.append({'text': '%s 上架二手：%s' % (g.owner.name, g.title),
                           'at': g.created_at, 'kind': 'goods'})
    for o in completed_orders.select_related('goods')[:10]:
        activities.append({'text': '成交：%s（¥%s）' % (
            o.goods.title if o.goods else '', o.price),
            'at': o.updated_at, 'kind': 'order'})
    activities.sort(key=lambda a: a['at'], reverse=True)

    if user.role != 'admin':
        kpi['pending_reports'] = None

    return render(request, 'dashboard.html', {
        'nav': 'dashboard', 'kpi': kpi, 'trend': trend,
        'categories': categories, 'funnel': funnel,
        'activities': activities[:8],
    })


# ------------------------------------------------------------------ 失物招领
@login_required
def items_list(request):
    user = request.app_user
    rows = Item.objects.select_related('owner').exclude(status='removed')
    if user.role == 'admin' and request.GET.get('show_removed') == '1':
        rows = Item.objects.select_related('owner').all()

    kw = (request.GET.get('q') or '').strip()
    if kw:
        rows = rows.filter(Q(title__icontains=kw) | Q(description__icontains=kw) |
                           Q(place__icontains=kw) | Q(category__icontains=kw))
    for key in ('category', 'campus', 'type', 'status'):
        val = request.GET.get(key)
        if val and val != 'all':
            rows = rows.filter(**{key: val})
    days = request.GET.get('days')
    if days and days != 'all':
        rows = rows.filter(created_at__gte=now() - timedelta(days=int(days)))
    sort = request.GET.get('sort') or 'latest'
    rows = rows.order_by('created_at' if sort == 'oldest' else '-views' if sort == 'hot' else '-created_at')

    return render(request, 'items/list.html', {
        'nav': 'items', 'rows': rows,
        'total': rows.count(),
        'q': kw,
        'cur': {
            'category': request.GET.get('category', 'all'),
            'campus': request.GET.get('campus', 'all'),
            'type': request.GET.get('type', 'all'),
            'status': request.GET.get('status', 'all'),
            'days': request.GET.get('days', 'all'),
            'sort': sort,
        },
    })


@login_required
def item_detail(request, iid):
    user = request.app_user
    item = Item.objects.filter(id=iid).select_related('owner').first()
    if not item:
        messages.error(request, '该信息不存在')
        return redirect('items')
    if item.status == 'removed' and user.role != 'admin' and item.owner_id != user.id:
        messages.error(request, '该信息已被下架')
        return redirect('items')

    can_manage = user.id == item.owner_id or user.role == 'admin'
    claims = item.claims.select_related('applicant').order_by('created_at') if can_manage else []
    my_claim = item.claims.filter(applicant=user).order_by('-created_at').first()
    return render(request, 'items/detail.html', {
        'nav': 'items', 'item': item, 'can_manage': can_manage,
        'claims': claims, 'my_claim': my_claim,
        'claim_form': ClaimForm(), 'report_form': ReportForm(),
        'can_claim': (not can_manage) and item.status == 'open',
    })


@login_required
@require_POST
def claim_create(request, iid):
    user = request.app_user
    item = Item.objects.filter(id=iid).select_related('owner').first()
    if not item:
        messages.error(request, '该信息不存在')
        return redirect('items')
    if item.status == 'removed':
        messages.error(request, '该信息已下架')
    elif item.status == 'claimed':
        messages.error(request, '该信息已进入认领流程，暂不接受新的申请')
    elif item.status == 'completed':
        messages.error(request, '该信息已完成认领，无法再申请')
    elif item.owner_id == user.id:
        messages.error(request, '不能认领自己发布的信息')
    elif item.claims.filter(applicant=user, status='pending').exists():
        messages.error(request, '你已提交过申请，请等待处理')
    else:
        form = ClaimForm(request.POST)
        if form.is_valid():
            c = Claim.objects.create(id=next_id(Claim, 'c'), item=item, applicant=user,
                                     message=form.cleaned_data['message'][:400],
                                     status='pending', created_at=now(), logs=[])
            push_log(c, user, '提交认领申请', c.message[:24])
            notify(item.owner_id, '%s 申请认领你发布的“%s”，请及时处理' % (user.name, item.title), 'claim')
            messages.success(request, '认领申请已提交，等待发布者处理')
        else:
            messages.error(request, '认领说明至少 5 个字')
    return redirect('item_detail', iid=iid)


@login_required
@require_POST
def claim_action(request, cid):
    user = request.app_user
    c = Claim.objects.filter(id=cid).select_related('item', 'applicant').first()
    if not c:
        messages.error(request, '认领申请不存在')
        return redirect('claims_mine')
    item = c.item
    if user.id != item.owner_id and user.role != 'admin':
        messages.error(request, '只有发布者可以处理认领申请')
        return redirect('items')
    if item.status in ('completed', 'removed'):
        messages.error(request, '该信息已结束或已下架，无法继续处理')
        return redirect('item_detail', iid=item.id)

    action = request.POST.get('action')
    note = (request.POST.get('note') or '').strip()[:120]
    transitions = {'pending': {'approve': 'approved', 'reject': 'rejected'},
                   'approved': {'complete': 'completed'}}
    nxt = transitions.get(c.status, {}).get(action)
    if not nxt:
        messages.error(request, '当前状态无法执行该操作')
        return redirect('item_detail', iid=item.id)

    c.status = nxt
    c.save(update_fields=['status'])
    if action == 'approve':
        push_log(c, user, '通过申请', note or '物品信息核对一致')
        item.status = 'claimed'
        item.save(update_fields=['status'])
        push_log(item, user, '通过认领申请', '认领人：%s' % c.applicant.name)
        for other in item.claims.filter(status='pending').exclude(id=c.id):
            other.status = 'rejected'
            other.save(update_fields=['status'])
            push_log(other, user, '系统驳回', '该物品已确定认领人')
            notify(other.applicant_id, '你申请的“%s”已由他人认领' % item.title, 'claim')
        notify(c.applicant_id, '你的认领申请已通过，请与发布者联系交接“%s”' % item.title, 'claim')
        messages.success(request, '已通过 %s 的认领申请' % c.applicant.name)
    elif action == 'reject':
        push_log(c, user, '驳回申请', note or '描述与物品不符')
        if item.status == 'claimed' and not item.claims.filter(status='approved').exists():
            item.status = 'open'
            item.save(update_fields=['status'])
        notify(c.applicant_id,
               '你对“%s”的认领申请被驳回%s' % (item.title, ('：' + note) if note else ''), 'claim')
        messages.success(request, '已驳回该申请')
    else:
        push_log(c, user, '确认完成', note or '物品已交接')
        item.status = 'completed'
        item.save(update_fields=['status'])
        push_log(item, user, '确认完成', '物品已归还/领取')
        notify(c.applicant_id, '“%s”已完成认领，感谢使用平台' % item.title, 'claim')
        messages.success(request, '已确认完成认领')
    return redirect('item_detail', iid=item.id)


@login_required
def claims_mine(request):
    user = request.app_user
    submitted = Claim.objects.filter(applicant=user).select_related('item', 'applicant') \
        .order_by('-created_at')
    inbox = Claim.objects.filter(item__owner=user).select_related('item', 'applicant') \
        .order_by('status', '-created_at')
    return render(request, 'items/my_claims.html', {
        'nav': 'myclaims', 'submitted': submitted, 'inbox': inbox,
        'pending_count': inbox.filter(status='pending').count(),
    })


# ------------------------------------------------------------------ 二手市集
@login_required
def goods_list(request):
    user = request.app_user
    rows = Goods.objects.select_related('owner').exclude(status='removed')
    if user.role == 'admin' and request.GET.get('show_removed') == '1':
        rows = Goods.objects.select_related('owner').all()

    kw = (request.GET.get('q') or '').strip()
    if kw:
        rows = rows.filter(Q(title__icontains=kw) | Q(description__icontains=kw))
    for key in ('category', 'campus', 'condition', 'status'):
        val = request.GET.get(key)
        if val and val != 'all':
            rows = rows.filter(**{key: val})
    sort = request.GET.get('sort') or 'latest'
    order_map = {'priceAsc': 'price', 'priceDesc': '-price',
                 'hot': '-views', 'latest': '-created_at'}
    rows = rows.order_by(order_map.get(sort, '-created_at'))

    return render(request, 'goods/list.html', {
        'nav': 'goods', 'rows': rows, 'total': rows.count(), 'q': kw,
        'cur': {
            'category': request.GET.get('category', 'all'),
            'campus': request.GET.get('campus', 'all'),
            'condition': request.GET.get('condition', 'all'),
            'status': request.GET.get('status', 'all'),
            'sort': sort,
        },
    })


@login_required
def goods_detail(request, gid):
    user = request.app_user
    g = Goods.objects.filter(id=gid).select_related('owner').first()
    if not g:
        messages.error(request, '商品不存在')
        return redirect('goods')
    if g.status == 'removed' and user.role != 'admin' and g.owner_id != user.id:
        messages.error(request, '商品已被下架')
        return redirect('goods')

    active_order = g.orders.filter(status__in=('pending', 'confirmed')).order_by('created_at').last()
    my_order = g.orders.filter(buyer=user, status__in=('pending', 'confirmed')).order_by('created_at').last()
    can_manage = user.id == g.owner_id or user.role == 'admin'
    return render(request, 'goods/detail.html', {
        'nav': 'goods', 'g': g, 'can_manage': can_manage,
        'is_owner': user.id == g.owner_id,
        'active_order': active_order, 'my_order': my_order,
        'order_form': OrderForm(), 'report_form': ReportForm(),
        'logs': g.logs or [],
    })


@login_required
@require_POST
def order_create(request, gid):
    user = request.app_user
    g = Goods.objects.filter(id=gid).select_related('owner').first()
    if not g:
        messages.error(request, '商品不存在')
        return redirect('goods')
    if g.status != 'on_sale':
        messages.error(request, '该商品当前不可下单')
        return redirect('goods_detail', gid=gid)
    if g.owner_id == user.id:
        messages.error(request, '不能购买自己发布的商品')
        return redirect('goods_detail', gid=gid)
    note = (request.POST.get('note') or '约定当面交易')[:60]
    o = Order.objects.create(id=next_id(Order, 'o'), goods=g, buyer=user, seller=g.owner,
                             price=g.price, status='pending',
                             created_at=now(), updated_at=now(), logs=[])
    push_log(o, user, '提交订单', note)
    g.status = 'locked'
    g.save(update_fields=['status'])
    push_log(g, user, '生成订单', '买家：%s' % user.name)
    notify(g.owner_id, '%s 下单了你的商品“%s”，请确认交易' % (user.name, g.title), 'order')
    messages.success(request, '下单成功，等待卖家确认')
    return redirect('orders_mine')


@login_required
@require_POST
def order_action(request, oid):
    user = request.app_user
    o = Order.objects.filter(id=oid).select_related('goods', 'buyer', 'seller').first()
    if not o:
        messages.error(request, '订单不存在')
        return redirect('orders_mine')
    if user.id not in (o.buyer_id, o.seller_id) and user.role != 'admin':
        messages.error(request, '无权操作该订单')
        return redirect('orders_mine')

    action = request.POST.get('action')
    note = (request.POST.get('note') or '').strip()[:120]
    g = o.goods

    if action == 'confirm' and o.status == 'pending':
        if user.id != o.seller_id and user.role != 'admin':
            messages.error(request, '只有卖家可以确认订单')
            return redirect('orders_mine')
        o.status = 'confirmed'
        o.save(update_fields=['status'])
        push_log(o, user, '卖家确认', note or '同意按约定时间交易')
        notify(o.buyer_id, '卖家已确认你的订单“%s”，请按约定完成交易' % (g.title if g else ''), 'order')
        messages.success(request, '已确认订单，请与买家约定交接')
    elif action == 'complete' and o.status == 'confirmed':
        o.status = 'completed'
        o.save(update_fields=['status'])
        push_log(o, user, '完成交易', note or '已验货，交易完成')
        if g:
            g.status = 'sold'
            g.save(update_fields=['status'])
            push_log(g, user, '确认成交', '订单 %s' % o.id)
        notify(o.seller_id if user.id == o.buyer_id else o.buyer_id,
               '订单“%s”已完成交易' % (g.title if g else ''), 'order')
        messages.success(request, '交易已完成')
    elif action == 'cancel' and o.status in ('pending', 'confirmed'):
        if o.status == 'confirmed' and user.id == o.buyer_id:
            messages.error(request, '卖家已确认的订单需联系卖家或管理员取消')
            return redirect('orders_mine')
        o.status = 'cancelled'
        o.save(update_fields=['status'])
        push_log(o, user, '取消订单', note or '交易取消')
        if g and g.status == 'locked':
            g.status = 'on_sale'
            g.save(update_fields=['status'])
            push_log(g, user, '恢复在售', '订单取消')
        notify(o.seller_id if user.id == o.buyer_id else o.buyer_id,
               '订单“%s”已取消' % (g.title if g else ''), 'order')
        messages.success(request, '订单已取消')
    else:
        messages.error(request, '当前状态无法执行该操作')
    o.updated_at = now()
    o.save(update_fields=['updated_at'])
    return redirect('orders_mine')


@login_required
def orders_mine(request):
    user = request.app_user
    rows = Order.objects.filter(Q(buyer=user) | Q(seller=user)) \
        .select_related('goods', 'buyer', 'seller').order_by('-created_at')
    data = []
    for o in rows:
        data.append({'o': o, 'is_buyer': o.buyer_id == user.id})
    return render(request, 'goods/my_orders.html', {'nav': 'myorders', 'rows': data})


# ------------------------------------------------------------------ 发布
@login_required
def publish(request):
    tab = request.GET.get('tab', 'item')
    return render(request, 'publish.html', {
        'nav': 'publish', 'tab': tab,
        'item_form': ItemForm(), 'goods_form': GoodsForm(),
    })


@login_required
@require_POST
def publish_item(request):
    user = request.app_user
    form = ItemForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, 'publish.html', {
            'nav': 'publish', 'tab': 'item',
            'item_form': form, 'goods_form': GoodsForm(),
        })
    d = form.cleaned_data
    try:
        image = save_image(d.get('image'))
    except ValueError as e:
        form.add_error('image', str(e))
        return render(request, 'publish.html', {
            'nav': 'publish', 'tab': 'item',
            'item_form': form, 'goods_form': GoodsForm(),
        })
    it = Item.objects.create(
        id=next_id(Item, 'i'), type=d['type'], title=d['title'], category=d['category'],
        campus=d['campus'], place=d['place'],
        event_time=(d.get('event_time') or fmt(now()))[:20],
        description=d['description'], contact=d.get('contact', ''),
        image=image, reward=d.get('reward', ''), owner=user, status='open',
        views=0, created_at=now(), logs=[], prev_status='',
    )
    push_log(it, user, '发布信息', '提交%s登记' % it.get_type_display())
    messages.success(request, '发布成功')
    return redirect('item_detail', iid=it.id)


@login_required
@require_POST
def publish_goods(request):
    user = request.app_user
    form = GoodsForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, 'publish.html', {
            'nav': 'publish', 'tab': 'goods',
            'item_form': ItemForm(), 'goods_form': form,
        })
    d = form.cleaned_data
    try:
        image = save_image(d.get('image'))
    except ValueError as e:
        form.add_error('image', str(e))
        return render(request, 'publish.html', {
            'nav': 'publish', 'tab': 'goods',
            'item_form': ItemForm(), 'goods_form': form,
        })
    g = Goods.objects.create(
        id=next_id(Goods, 'g'), title=d['title'], category=d['category'],
        campus=d['campus'], price=d['price'], condition=d['condition'],
        description=d['description'], image=image, owner=user, status='on_sale',
        views=0, created_at=now(), logs=[], prev_status='',
    )
    push_log(g, user, '发布商品', '提交二手商品登记')
    messages.success(request, '商品已上架')
    return redirect('goods_detail', gid=g.id)


@login_required
def my_posts(request):
    user = request.app_user
    return render(request, 'my_posts.html', {
        'nav': 'myposts',
        'items': Item.objects.filter(owner=user).order_by('-created_at'),
        'goods': Goods.objects.filter(owner=user).order_by('-created_at'),
    })


@login_required
@require_POST
def post_close(request, kind, cid):
    user = request.app_user
    model = Item if kind == 'item' else Goods
    target = model.objects.filter(id=cid).first()
    if not target:
        messages.error(request, '内容不存在')
        return redirect('my_posts')
    if target.owner_id != user.id and user.role != 'admin':
        messages.error(request, '无权操作')
        return redirect('my_posts')

    if kind == 'item':
        target.status = 'completed'
        target.save(update_fields=['status'])
        push_log(target, user, '标记完成', '发布者手动关闭')
        for c in target.claims.filter(status='approved'):
            c.status = 'completed'
            c.save(update_fields=['status'])
            push_log(c, user, '确认完成', '发布者关闭信息时一并完成')
            notify(c.applicant_id, '“%s”已由发布者标记完成' % target.title, 'claim')
        for c in target.claims.filter(status='pending'):
            c.status = 'rejected'
            c.save(update_fields=['status'])
            push_log(c, user, '系统驳回', '信息已关闭，申请自动驳回')
            notify(c.applicant_id, '“%s”已关闭，你的认领申请已自动驳回' % target.title, 'claim')
        messages.success(request, '已标记完成')
    else:
        if target.orders.filter(status__in=('pending', 'confirmed')).exists():
            messages.error(request, '该商品存在进行中的订单，请先在订单页完成或取消')
            return redirect('my_posts')
        target.status = 'sold'
        target.save(update_fields=['status'])
        push_log(target, user, '标记已售出', '发布者手动关闭')
        messages.success(request, '已标记售出')
    return redirect('my_posts')


# ------------------------------------------------------------------ 通知 / 举报
@login_required
def notifications(request):
    user = request.app_user
    rows = Notification.objects.filter(user=user).order_by('-created_at')[:50]
    return render(request, 'notifications.html', {'nav': 'notifications', 'rows': rows})


@login_required
@require_POST
def notifications_read(request):
    Notification.objects.filter(user=request.app_user, read=False).update(read=True)
    messages.success(request, '已全部标记为已读')
    return redirect('notifications')


@login_required
@require_POST
def report_create(request):
    user = request.app_user
    ttype = request.POST.get('target_type')
    tid = request.POST.get('target_id')
    if ttype not in ('item', 'goods'):
        messages.error(request, '举报对象不合法')
        return redirect('dashboard')
    model = Item if ttype == 'item' else Goods
    target = model.objects.filter(id=tid).first()
    if not target:
        messages.error(request, '举报对象不存在')
        return redirect('dashboard')
    if target.owner_id == user.id:
        messages.error(request, '不能举报自己发布的内容')
        return redirect('dashboard')

    form = ReportForm(request.POST)
    if not form.is_valid():
        messages.error(request, '请填写举报原因，补充说明至少 5 个字')
        return redirect('item_detail', iid=tid) if ttype == 'item' else redirect('goods_detail', gid=tid)

    r = Report.objects.create(id=next_id(Report, 'r'), target_type=ttype, target_id=tid,
                              reporter=user, reason=form.cleaned_data['reason'],
                              detail=form.cleaned_data['detail'][:400], status='pending',
                              created_at=now(), action='', note='')
    for admin in User.objects.filter(role='admin'):
        notify(admin.id, '收到新的举报：%s（%s）' % (target.title, r.reason), 'report')
    messages.success(request, '举报已提交，管理员会尽快核实')
    return redirect('item_detail', iid=tid) if ttype == 'item' else redirect('goods_detail', gid=tid)


# ------------------------------------------------------------------ 管理端
@admin_required
def admin_reports(request):
    status = request.GET.get('status', 'all')
    rows = Report.objects.select_related('reporter').all()
    if status != 'all':
        rows = rows.filter(status=status)
    rows = list(rows.order_by('created_at'))
    rows.sort(key=lambda r: (r.status != 'pending', r.created_at))
    return render(request, 'admin/reports.html', {
        'nav': 'admin_reports', 'rows': rows, 'cur_status': status,
        'pending_count': Report.objects.filter(status='pending').count(),
    })


@admin_required
@require_POST
def admin_report_handle(request, rid):
    user = request.app_user
    r = Report.objects.filter(id=rid).first()
    if not r:
        messages.error(request, '举报不存在')
        return redirect('admin_reports')
    if r.status != 'pending':
        messages.error(request, '该举报已处理')
        return redirect('admin_reports')

    action = request.POST.get('action')
    note = (request.POST.get('note') or '').strip()[:200]
    model = Item if r.target_type == 'item' else Goods
    target = model.objects.filter(id=r.target_id).first()

    if action == 'takedown':
        if target:
            take_down(target, r.target_type, user, note or ('举报原因：' + r.reason))
            notify(target.owner_id,
                   '你发布的“%s”因违规已被下架，原因：%s' % (target.title, r.reason), 'report')
            if request.POST.get('banUser'):
                owner = target.owner
                if owner and owner.role != 'admin':
                    owner.banned = True
                    owner.save(update_fields=['banned'])
                    notify(owner.id, '你的账号因违规内容被限制使用', 'report')
        r.status = 'resolved'
        r.action = '下架处理'
        messages.success(request, '已下架违规内容')
    elif action == 'dismiss':
        r.status = 'dismissed'
        r.action = '举报不成立'
        notify(r.reporter_id, '你对“%s”的举报经核实不成立' % (target.title if target else ''), 'report')
        messages.success(request, '已驳回该举报')
    else:
        messages.error(request, '未知处理方式')
        return redirect('admin_reports')

    r.note = note
    r.handled_at = now()
    r.handler = user
    r.save()
    return redirect('admin_reports')


@admin_required
def admin_content(request):
    kw = (request.GET.get('q') or '').strip()
    status = request.GET.get('status', 'all')
    rows = []
    for it in Item.objects.select_related('owner'):
        rows.append({'id': it.id, 'kind': 'item', 'kind_text': '失物招领', 'title': it.title,
                     'category': it.category, 'campus': it.campus, 'status': it.status,
                     'status_text': it.get_status_display(), 'owner': it.owner.name,
                     'created_at': it.created_at, 'extra': ''})
    for g in Goods.objects.select_related('owner'):
        rows.append({'id': g.id, 'kind': 'goods', 'kind_text': '二手交易', 'title': g.title,
                     'category': g.category, 'campus': g.campus, 'status': g.status,
                     'status_text': g.get_status_display(), 'owner': g.owner.name,
                     'created_at': g.created_at, 'extra': '¥%s' % g.price})
    if kw:
        rows = [r for r in rows if kw in r['title'] or kw in r['owner']]
    if status != 'all':
        rows = [r for r in rows if r['status'] == status]
    rows.sort(key=lambda r: r['created_at'], reverse=True)
    return render(request, 'admin/content.html', {
        'nav': 'admin_content', 'rows': rows, 'q': kw, 'cur_status': status,
    })


@admin_required
@require_POST
def admin_content_action(request, kind, cid):
    user = request.app_user
    model = Item if kind == 'item' else Goods
    target = model.objects.filter(id=cid).first()
    if not target:
        messages.error(request, '内容不存在')
        return redirect('admin_content')
    action = request.POST.get('action')
    note = (request.POST.get('note') or '').strip()[:120]

    if action == 'takedown':
        take_down(target, kind, user, note or '违反社区规范')
        notify(target.owner_id, '你发布的“%s”已被管理员下架' % target.title, 'report')
        messages.success(request, '已下架')
    elif action == 'restore':
        restore_content(target, kind, user, note)
        notify(target.owner_id, '你发布的“%s”已恢复展示' % target.title, 'report')
        messages.success(request, '已恢复展示')
    elif action == 'close':
        if kind == 'goods' and target.orders.filter(status__in=('pending', 'confirmed')).exists():
            messages.error(request, '该商品存在进行中的订单，请先处理订单')
            return redirect('admin_content')
        target.status = 'completed' if kind == 'item' else 'sold'
        target.save(update_fields=['status'])
        push_log(target, user, '管理员关闭', note or '已线下完成')
        if kind == 'item':
            for c in target.claims.filter(status='pending'):
                c.status = 'rejected'
                c.save(update_fields=['status'])
                push_log(c, user, '系统驳回', '信息已关闭，申请自动驳回')
                notify(c.applicant_id, '“%s”已关闭，你的认领申请已自动驳回' % target.title, 'claim')
        messages.success(request, '已关闭')
    else:
        messages.error(request, '未知操作')
    return redirect('admin_content')


@admin_required
def admin_users(request):
    rows = []
    for u in User.objects.order_by('created_at'):
        rows.append({'u': u, 'post_count': u.items.count() + u.goods.count()})
    return render(request, 'admin/users.html', {'nav': 'admin_users', 'rows': rows})


@admin_required
@require_POST
def admin_ban(request, uid):
    target = User.objects.filter(id=uid).first()
    if not target:
        messages.error(request, '用户不存在')
        return redirect('admin_users')
    if target.role == 'admin':
        messages.error(request, '不能封禁管理员账号')
        return redirect('admin_users')
    target.banned = not target.banned
    target.save(update_fields=['banned'])
    notify(target.id, '你的账号已被%s' % ('封禁' if target.banned else '解除封禁'),
           'report' if target.banned else 'system')
    messages.success(request, '已%s用户 %s' % ('封禁' if target.banned else '解除封禁', target.name))
    return redirect('admin_users')


# ------------------------------------------------------------------ 级联处理
def take_down(target, kind, operator, note):
    if target.status == 'removed':
        return False
    target.prev_status = target.status
    target.status = 'removed'
    target.save(update_fields=['status', 'prev_status'])
    push_log(target, operator, '违规下架', note)
    if kind == 'goods':
        for o in target.orders.filter(status__in=('pending', 'confirmed')):
            o.status = 'cancelled'
            o.updated_at = now()
            o.save(update_fields=['status', 'updated_at'])
            push_log(o, operator, '系统取消订单', '商品被下架，订单自动取消')
            notify(o.buyer_id, '商品“%s”已下架，订单已自动取消' % target.title, 'order')
            notify(o.seller_id, '商品“%s”已下架，相关订单已自动取消' % target.title, 'order')
    else:
        for c in target.claims.filter(status='pending'):
            c.status = 'rejected'
            c.save(update_fields=['status'])
            push_log(c, operator, '系统驳回', '信息被下架，申请自动驳回')
            notify(c.applicant_id, '“%s”已下架，你的认领申请已自动驳回' % target.title, 'claim')
    return True


def restore_content(target, kind, operator, note):
    prev = target.prev_status or ''
    if kind == 'goods':
        target.status = prev if prev in ('on_sale', 'sold') else 'on_sale'
    else:
        target.status = prev if prev in ('open', 'claimed', 'completed') else 'open'
    target.prev_status = ''
    target.save(update_fields=['status', 'prev_status'])
    push_log(target, operator, '管理员恢复', note or '复核后恢复展示')
