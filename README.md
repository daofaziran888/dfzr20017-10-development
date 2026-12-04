# 非遗文化传承保护平台

非遗传承人、保护单位和专家协作管理非遗项目申报、传承人认定、技艺记录、文化活动组织和濒危等级评估，确保每项非遗技艺得到系统性记录与活态传承。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 非遗项目 | `heritage_item` | 项目档案 | 项目名称、所属类别、申报地区 |
| 传承人名录 | `inheritor` | 传承人 | 姓名、代表技艺、传承谱系 |
| 技艺实录 | `skill_record` | 记录影像 | 关联项目、记录日期、记录形式 |
| 传习所 | `workshop` | 传习场所 | 场所名称、依托单位、学员容量 |
| 授徒记录 | `training` | 授徒台账 | 师傅姓名、徒弟姓名、传授技艺 |
| 展演活动 | `exhibition` | 活动方案 | 活动名称、展演形式、举办时间 |
| 田野调查 | `survey` | 调查报告 | 调查地点、调查对象、发现内容 |
| 濒危评估 | `endangerment` | 评估档案 | 评估项目、濒危等级、评估依据 |
| 专项经费 | `funding` | 经费拨付 | 拨款项目、拨付金额、用途说明 |
| 专家评审 | `audit` | 评审意见 | 评审项目、评审专家、评审结论 |
| 文献档案 | `documentation` | 文献条目 | 文献标题、文献类型、索引编号 |
| 修复保护 | `restoration` | 修复记录 | 修复对象、病害描述、修复方案 |
| 文创开发 | `product_dev` | 产品档案 | 产品名称、融入技艺、设计稿号 |
| 民俗节庆 | `festival` | 节庆安排 | 节庆名称、举办地点、时间安排 |
| 数字档案 | `digital_archive` | 数字化 | 源文件、格式转换、分辨率 |
| 合作交流 | `cooperation` | 合作协议 | 合作方、合作内容、签署日期 |
| 知识产权 | `rights` | 产权登记 | 权利类型、登记号、权利人 |
| 年度报告 | `annual_report` | 年报档案 | 报告年度、完成事项、资金使用 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 场所试选（授徒归班专项）

授徒记录新增「场所试选」页面（前端路由 `/venue-trial`，导航「场所试选」），
后端为独立领域服务 `app/services/venue_trial.py` 与路由 `app/routers/venue_trial.py`，
场景种子在 `app/seed_trial.py`（随 Store 初始化，每个测试库都会得到标准叙事数据：
同名课程「苏绣技艺」在甲场/乙场秋班各一条、乙场秋班公开停收已办结并保留 1 席
保护单位补办课位、小林的试选 `SX-2026-0901`、持召回单的郑海申请同一席）。

核心身份：一条可约选项 = 课程名称 × 传习场所 × 开课周期，稳定编号 `offering_code`；
试选记录快照该编号，翻页/重查/有效性核对都锚定原选项，不会换成同名场所结果。

主要接口（前缀 `/api/venue_trial`，同时兼容 `/api/venue_trial` 通用集合风格）：

- `GET /offerings?course=&cycle=&venue=&current_only=true&page=&size=`：按课程/周期/场所检索，
  返回 `selectable` 与 `block_reason`；仅「场所已确认 + 本期 + 公开开放」可公众试选，
  别期名额与停收条目只展示不可选原因。
- `GET /offerings/{code}`、`GET /offerings/{code}/validity`：选项详情与有效性。
- `GET|POST /trials`（及 `/api/venue_trial`）：试选记录列表/登记；
  `POST /trials/{no}/actions`（动作：`提交归班`、`取消试选`）；
  `GET /trials/{no}/validity`：按原场原周期核对原选项是否仍有效。
- `GET /makeup/candidates?offering_code=` 或 `?trial_no=`：按原场+开课周期核对补办资格，
  汇总试选学员与召回单申请。
- `POST /makeup/applications`：补办课位申请（召回单需单号，试选凭证须与学员/原场一致）。
- `POST /makeup/roster`：传习所办理本期补办课位，按试选记录核对能到原场的学员并出具
  `checkin_roster` 报到名单；传 `admit_ref` 时在跨模块 sqlite 事务内原子确认唯一席位，
  一席不可分两人，重复查询不释放席位。
- `GET /rosters`、`GET /rosters/{no}`、`POST /rosters/{no}/actions`（`确认补办归班`）。
- 授徒工作台 `POST /api/training` 与 `POST /api/training/{id}/actions` 携带
  `试选记录编号`/`报到名单编号` 时，由 `TrainingService` 关联名单服务端校验实际归班
  （学员、名单确认席位、原场、周期、课程一致）；失败返回 `ok:false` 并把原试选置为
  `待重选`，绝不自动改到同名场所。前端授徒工作台支持从名单页深链预填凭证。

测试：`backend/tests/test_venue_trial.py` 覆盖上述全部规则（16 个集成测试）；
`/tmp/ui-check/walkthrough.mjs` 为 Playwright 走查脚本（25 项 UI 断言）。

