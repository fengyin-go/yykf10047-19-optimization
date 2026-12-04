# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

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
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |

## 仪器校准 ↔ 观测复核联动

仪器校准与观测记录在通用资源接口之上增加了“按记录身份关联”的复核链路：

- 仪器记录以 `仪器编号`（设备身份）区分同名设备，每条校准登记有独立 `id` 与 `校准日期`；
  清单默认按校准日期升序、服务端分页，支持 `仪器名称`/`仪器编号` 字段筛选以及
  `month`（`YYYY-MM` 或 `M`）、`date_from`、`date_to` 历史范围参数。
- 观测复核员在 `/observation` 页（或 `/calibration-review` 复核台）打开“选择校准记录”，
  候选清单与 `/instrument` 的筛选清单使用同一套查询条件；选择始终绑定校准记录 `id`，
  翻页、补录、日期更正导致行位变化都不会改变所选记录。
- 关联接口：`POST /api/observation/{id}/link-calibration`（或 `/link`），
  body `{"calibration_id": <仪器记录id>, "scope": {...}}`；状态查询 `GET /api/observation/{id}/link-status`。
  关联后观测行保存仪器编号/名称/校准日期快照，列表接口附加 `校准有效`、`校准失效原因`。
- 校准被撤回或记录被删除时关联立即失效（列表 3 秒轮询 + 签审前服务端校验），
  页面提示“该条已变化/已撤回”并要求按原范围重新选择，不会静默改挂同名的另一台仪器；
  `记录确认` 动作在缺少有效关联时被拒绝。
- 签审成功后在观测行 `复核回执` 中追加回执（回执编号、观测时间、校准记录 id、
  仪器编号/名称、校准日期、校准结果、签审结果与时间），历史已复核记录与回执照常可查。
- 校准日期更正走 `PATCH /api/instrument/{id}`，body `{"values":{"校准日期":"..."}}`，
  服务端在 `更正记录` 中保留字段级原值/新值/时间。
- 验收脚本示例：`/workspace/verify/e2e-scenario.cjs`（Playwright，需先启动前后端并使用全新种子库）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
