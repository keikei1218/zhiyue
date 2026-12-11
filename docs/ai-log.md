# AI 找位调用日志（7-D）

记录真实模型调用与验证过程，不补写不存在的调用、不伪造调用次数。

## 模型服务
- 服务商：DeepSeek（OpenAI 兼容协议）
- Base URL：`https://api.deepseek.com`
- 模型：`deepseek-flash`（DeepSeek-V4.1-Flash）
- 环境变量：`AI_PROVIDER` / `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`（密钥仅存于 backend/.env，不入库）

## 调用记录

### 调用 1（端到端验证）
- 时间：2026-12-11 10:37
- 用户需求：「明天下午两点到四点，四个人，想找有投影的讨论空间」
- 提示词要点：系统提示明确「今天日期」、要求输出 JSON、枚举映射（分类/设备只输出英文 code）
- 模型实际解析结果：
  ```json
  {
    "date": "2026-12-12",
    "start_time": "14:00",
    "end_time": "16:00",
    "participant_count": 4,
    "category": "GROUP_ROOM",
    "equipment": ["PROJECTOR"],
    "preferences": null
  }
  ```
- Schema 校验结果：PASS（Pydantic AiParsedCondition 校验通过，字段范围合法）
- 空档查询结果：2 个候选（演示·小组研讨室 201 容量 8、演示·研讨室 203 容量 12，均含投影仪）
- 用户是否采纳候选：待用户在小程序端确认
- 实际验证情况：真实 API 调用返回 candidates 2 条，degraded=false

### 调用 2（缺失字段引导）
- 用户需求：「我想找个安静的自习室」
- 解析结果：category=STUDY_ROOM，preferences=安静；date/start_time/end_time/participant_count 均 null
- 缺失提示：请补充：日期、开始时间、结束时间、人数（不臆造时间）

### 调用 3（无匹配场景）
- 用户需求：「明天上午九点到十点，两个人，想找游泳池」
- 解析结果：date/时间/人数齐全，category=OTHER，preferences=游泳池
- 空档查询结果：0 候选（DEMO 数据无游泳池类场地）

### 调用 4（开发者工具人工测试 + 后端日志佐证）
- 时间：2026-12-11 13:31:15 与 13:31:25（后端 app.log 两次 `POST https://api.deepseek.com/chat/completions` 返回 200）
- 对应操作：用户在微信开发者工具 AI 找位页输入自然语言，页面显示结构化条件 + 3 个候选场地（截图佐证）
- 后端日志证据（app/logs/app.log）：
  ```
  2026-12-11 13:31:15,687 INFO [httpx] HTTP Request: POST https://api.deepseek.com/chat/completions "HTTP/1.1 200 OK"
  2026-12-11 13:31:25,561 INFO [httpx] HTTP Request: POST https://api.deepseek.com/chat/completions "HTTP/1.1 200 OK"
  ```

### 调用 5（本次核验：完整端到端）
- 时间：2026-12-11 13:4x（复核验证）
- 请求：`POST /api/ai/find` body=`{"query":"明天下午两点到四点，四个人，想找有投影的讨论空间"}`（带学生 token）
- 模型解析 + Schema 校验（Pydantic AiParsedCondition 通过）：
  ```json
  {"date":"2026-12-12","start_time":"14:00","end_time":"16:00","participant_count":4,"category":"GROUP_ROOM","equipment":["PROJECTOR"],"preferences":null,"missing_fields":[]}
  ```
- 空档候选 2 条：1510「演示·小组研讨室 201」（容量8/投影仪）、1743「演示·研讨室 203（十二人）」（容量12/投影仪），均 requires_approval=false
- degraded=false（真实模型调用，非降级）

### 预约确认链路证据
- AI 候选场地 1510 → 用户在开发者工具详情页发起预约 → 后端产生预约
  `booking created: id=13967 no=B20261212013967 venue=1510 user=2 status=PENDING_CHECKIN`（start 2026-12-12 08:00）
- 该预约由演示学生「DEV学生B」（student_no=2024030202111）在演示场地「演示·小组研讨室 201」（source=DEMO）创建，属测试数据，保留不删除。

## 关键修复记录
1. `_SYSTEM_PROMPT.format(today=...)` 因 prompt 内含 JSON 大括号导致 KeyError → 改用双大括号转义 + 明确枚举映射。
2. DeepSeek 返回中文枚举（"讨论空间"/"投影仪"）→ 增加 `_normalize_category` / `_normalize_equipment` 归一化兜底。
3. availability 的 `equipment` 参数语义是「特殊审批设备」而非「已配备设备」→ AI 找位改为用 venue.equipment 字段自行筛选。
