# 场地标准化导入模板说明（阶段七）

本模板用于管理员后续通过后台批量导入学校正式场地资料，字段与正式 `Venue` 模型一致，
导入后即可通过既有的场地管理能力（新增/编辑/发布/下架/开放时间）维护，无需再次开发数据库结构。

模板文件：`backend/scripts/venue_import_template.csv`

## 字段说明

| 列 | 必填 | 说明 | 合法值 |
|---|---|---|---|
| `name` | 是 | 场地名称（内部/唯一标识，不可重复） | 任意非空，≤100 字 |
| `display_name` | 否 | 用户可读名称（学生端主标题），为空时回退 `name` | ≤100 字 |
| `category` | 否 | 受控场地分类 | `STUDY_ROOM` / `GROUP_ROOM` / `ACTIVITY_ROOM` / `CLASSROOM` / `OTHER` |
| `building` | 否 | 建筑/区域名称 | ≤100 字 |
| `floor` | 否 | 楼层 | ≤32 字 |
| `room_label` | 否 | 房间号/位置标识 | ≤64 字 |
| `location` | 否 | 位置描述 | ≤200 字 |
| `capacity` | 否 | 最大容纳人数 | 正整数或空（空=未配置） |
| `equipment` | 否 | 已配备设备（逗号分隔数组） | `WHITEBOARD` / `PROJECTOR` / `AIR_CONDITIONER` / `WIFI` / `POWER_OUTLET` / `COMPUTER` |
| `description` | 否 | 场地用途简介 | 任意文本 |

> `image_url`、`open_time` 等字段建议通过后台单个场地编辑接口补充；
> 开放时间可在导入后通过「开放时间管理」接口配置。

## 分类中文对照

| code | 中文 |
|---|---|
| `STUDY_ROOM` | 自习空间 |
| `GROUP_ROOM` | 小组研讨室 |
| `ACTIVITY_ROOM` | 活动空间 |
| `CLASSROOM` | 普通教室 |
| `OTHER` | 其他场地 |

## 设备中文对照

| code | 中文 |
|---|---|
| `WHITEBOARD` | 白板 |
| `PROJECTOR` | 投影仪 |
| `AIR_CONDITIONER` | 空调 |
| `WIFI` | 无线网络 |
| `POWER_OUTLET` | 电源插座 |
| `COMPUTER` | 电脑终端 |

## 导入校验规则

导入过程应校验：
1. `name` 非空且唯一；
2. `category` 在受控枚举内；
3. `capacity` 为正整数或空；
4. `equipment` 每个值在受控枚举内；
5. 重复场地（相同 `name`）识别并跳过或报错，不覆盖已有真实场地；
6. 无效记录生成错误报告，支持预览和确认后导入。

> 注意：本文件仅提供模板与规范；批量导入的**后端接口实现**属于阶段七后续
> 管理后台迭代，本轮先落地单条场地 CRUD + 发布 + 开放时间管理能力，保证
> 学校真实场地清单到手后可直接录入。
