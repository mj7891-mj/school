# 拾光 · 校园失物招领与二手交易平台（Django 服务端渲染 · 多模板版）

这是「拾光」校园失物招领与二手交易平台的主版本：**一个页面一个模板**，服务端渲染，
登录用 Django Session，表单用 Django Form，数据库 SQLite。

改造历程：最初是单文件 `http.server` + 前端单页应用；后来先做成「保留 29 个 JSON 接口、前端仍是单页」的
thin Django 版本过渡，最终定稿为本目录这套多模板服务端渲染版本。过渡版本与最初的单文件版已清理，
现在只保留这一份，端口固定 **8001**。

| 项目 | 值 |
| --- | --- |
| 目录 | `E:\软件界面开发\校园失物_django_tpl` |
| 端口 | 8001 |
| 形态 | 多模板 + 服务端渲染 + Session 登录 |

## 一、技术栈

| 项目 | 说明 |
| --- | --- |
| 框架 | Django 4.2.30 |
| 数据库 | SQLite（`data/db.sqlite3`） |
| Python | 3.9.13 |
| 前端 | Django 模板 + 原生 CSS/JS（无前端框架） |

## 二、目录结构

```
校园失物_django_tpl/
├─ manage.py                        # Django 管理入口
├─ 启动系统.bat                     # 双击启动（8001）
├─ requirements.txt
├─ README.md
├─ shiguang/                        # 项目配置包
│  ├─ settings.py                   # 全局配置（模板、静态、Session、上下文处理器）
│  ├─ urls.py                       # 总路由（admin + app01）
│  └─ wsgi.py / asgi.py
├─ app01/                           # 业务应用
│  ├─ models.py                     # 8 张表：User/Item/Claim/Goods/Order/Report/Notification/AuthToken
│  ├─ views.py                      # 全部页面视图（渲染模板 + PRG 重定向）
│  ├─ urls.py                       # 页面路由
│  ├─ forms.py                      # 7 个表单类（登录/注册/发布失物/发布商品/认领/举报/下单）
│  ├─ auth.py                       # current_user / login_required / admin_required 装饰器
│  ├─ context_processors.py         # 全站上下文：当前用户、未读数、站点信息
│  ├─ constants.py                  # 分类枚举、状态文案
│  ├─ admin.py                      # Django 后台注册
│  ├─ migrations/                   # 数据库迁移
│  └─ management/commands/import_json.py   # 从旧 db.json 导数据
├─ templates/                       # 15 个模板（一个页面一个文件）
│  ├─ base.html                     # 公共骨架：侧边栏 + 顶栏 + 消息提示
│  ├─ dashboard.html                # 数据看板
│  ├─ publish.html                  # 发布信息 / 上架商品（双标签页）
│  ├─ my_posts.html                 # 我的发布
│  ├─ notifications.html            # 消息通知
│  ├─ auth/login.html               # 登录 / 注册
│  ├─ items/list.html               # 失物招领列表
│  ├─ items/detail.html             # 失物详情 + 认领申请处理
│  ├─ items/my_claims.html          # 我的认领
│  ├─ goods/list.html               # 二手市集列表
│  ├─ goods/detail.html             # 商品详情 + 举报
│  ├─ goods/my_orders.html          # 我的订单
│  └─ admin/{reports,content,users}.html   # 举报审核 / 内容管理 / 用户管理
├─ static/
│  ├─ css/style.css                 # 与第一版共用的基础样式
│  └─ css/tpl.css                   # 本版补充：提示条、趋势图、排行榜、折叠区、手机端
└─ data/
   └─ db.sqlite3                    # 数据库文件
```

## 三、启动方式

```bat
双击 启动系统.bat
```

或命令行：

```powershell
cd E:\软件界面开发\校园失物_django_tpl
py -3.9 manage.py runserver 127.0.0.1:8001
```

访问 <http://127.0.0.1:8001/>，未登录会跳到 `/login/`。
Django 自带后台在 <http://127.0.0.1:8001/admin/>；本站自己的管理页在 `/manage/`（举报审核、内容管理、用户管理）。

> 模板有缓存，改了 `templates/` 或 `static/` 后要重启服务（或去掉 `--noreload` 让它自动重载）。

## 四、页面路由

| 路径 | 视图 | 说明 |
| --- | --- | --- |
| `/` | dashboard | 数据看板：KPI、14 天趋势、品类 Top6、认领漏斗、最近动态 |
| `/login/`、`/register/`、`/logout/` | 认证 | Session 登录，无需再带 token |
| `/items/` | 失物招领列表 | 关键词 + 分类 + 校区 + 类型 + 状态 + 时间 + 排序筛选 |
| `/items/<iid>/` | 失物详情 | 详情、操作留痕、收到的认领申请 |
| `/items/<iid>/claim/` | 提交认领 | POST |
| `/claims/mine/` | 我的认领 | |
| `/claims/<cid>/action/` | 认领处理 | 发布者通过/驳回，通过后自动通知申请人 |
| `/goods/` | 二手市集 | |
| `/goods/<gid>/` | 商品详情 | 下单、举报 |
| `/goods/<gid>/order/` | 下单 | POST，锁商品为「交易中」 |
| `/orders/mine/`、`/orders/<oid>/action/` | 订单 | 买家确认收货、卖家确认交易 |
| `/publish/`、`/publish/item/`、`/publish/goods/` | 发布 | 支持图片上传（≤2MB，转 base64 存库） |
| `/my/posts/`、`/my/posts/<kind>/<cid>/close/` | 我的发布 | 关闭自己的信息/商品 |
| `/notifications/`、`/notifications/read/` | 通知 | |
| `/reports/new/` | 提交举报 | |
| `/manage/reports/`、`/manage/reports/<rid>/handle/` | 举报审核 | 管理员：下架内容 / 驳回举报，可同时封禁 |
| `/manage/content/`、`/manage/content/<kind>/<cid>/action/` | 内容管理 | 下架 / 恢复 |
| `/manage/users/`、`/manage/users/<uid>/ban/` | 用户管理 | 封禁 / 解封（管理员不可被封） |

## 五、与第一版的关键差异（答辩可讲）

1. **单页 → 多模板**：早期版本 11 个页面由 `pages.js` 在浏览器里拼 DOM，模板只有一个外壳；本版每页一个模板，浏览器拿到的是成品 HTML。
2. **JSON 接口 → PRG 表单**：所有写操作走「POST → 302 重定向 → GET 展示」，配合 `messages` 显示成功/失败提示，刷新不会重复提交。
3. **token 鉴权 → Session 鉴权**：`request.session['uid']`，`auth.py` 三个装饰器统一拦权限，被封禁用户访问任一带登录页会立即被清会话。
4. **手写校验 → Django Form**：7 个 Form 类统一处理字段校验、错误回显（`{{ form.errors }}`）、图片上传。
5. **权限分级**：普通用户（发布/认领/下单/举报）、发布者（处理自己收到的申请/订单）、管理员（`/manage/` 三个页面）三层，服务端逐条校验，越权直接 403。
6. **级联状态**：管理员下架信息 → 自动驳回待审认领、取消进行中订单；举报处理可勾选「同时封禁发布者」。
7. **统计仍用聚合查询**：`Count / Sum / filter(created_at__date=)` 后传给模板，趋势图用纯 CSS 柱状条渲染，不引第三方图表库。

## 六、数据

数据的原始 JSON 已留在本目录 `data/db_原始数据.json`（业务编号 u1…、i001…、g001… 保持原样）：
用户 7 / 信息 16 / 认领 9 / 商品 14 / 订单 5 / 举报 4 / 通知 2。

重新导入：

```powershell
py -3.9 manage.py import_json --flush
py -3.9 manage.py import_json --path "D:\某路径\db.json"
```

## 七、测试情况

用 Django Test Client 跑过 43 项端到端用例，全部通过，覆盖：登录/错误密码提示/注册、14 个页面渲染、
发布失物与商品落库、提交认领与重复申请拦截、下单锁商品、提交举报、越权审批拦截、
认领通过 → 信息变「认领处理中」→ 自动通知 → 确认完成、卖家确认 → 买家完成 → 商品售出、
管理员下架/恢复、驳回举报、不可封禁管理员、封禁/解封普通用户、退出后访问跳登录。

> 注意：测试会改动数据库（把商品改成已售等），跑完请用第一版的 `data/db.sqlite3` 覆盖回来，或执行 `import_json --flush`。
