"""场地管理路由（S3-2）。

公开接口（契约第 3 节）：
- GET /api/venues              场地列表（全角色可读）
- GET /api/venues/{venue_id}   场地详情（全角色可读）

管理接口（契约第 9.1 节）：
- GET  /api/admin/venues                   管理端场地列表（本场地管理员 / 所属学院管理员）
- POST /api/admin/venues                   新增场地（COLLEGE_ADMIN）
- PUT  /api/admin/venues/{venue_id}        编辑场地（COLLEGE_ADMIN / VENUE_ADMIN 本场地）
- PATCH /api/admin/venues/{venue_id}/status 启用/停用（COLLEGE_ADMIN）

权限复用阶段二 deps.py 依赖；所有目标场地操作由后端重新校验数据范围，
不信任前端传入的 college_id / venue_id。审计与业务更新同事务。
"""
from __future__ import annotations

import json
from datetime import date as DateType, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    require_college_scope,
)
from app.core import scopes
from app.core.codes import BUSINESS_CODES, Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.core.special_rules import EQUIPMENT_TYPES
from app.core.venue_catalog import (
    PUBLICATION_DRAFT,
    PUBLICATION_PUBLISHED,
    SOURCE_OFFICIAL,
    CATEGORY_LABELS,
    CATEGORY_SEARCH_ALIASES,
    VENUE_CATEGORIES,
    category_label,
    equipment_label,
)
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.booking_status import ACTIVE_BOOKING_STATUSES
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule
from app.models.user import User
from app.services.availability import beijing_now, query_available_venues
from app.schemas.venue import (
    AffectedBookingBrief,
    HourItem,
    MaintenanceCreateResponse,
    MaintenanceItem,
    MaintenanceListResponse,
    PublicVenueItem,
    PublicVenueListData,
    VENUE_STATUS_DISABLED,
    VENUE_STATUS_ENABLED,
    VenueBrief,
    VenueBriefWithHours,
    VenueCreateRequest,
    VenueHoursReplaceRequest,
    VenueHoursResponse,
    VenueListData,
    VenueMaintenanceCreateRequest,
    VenuePublicationRequest,
    VenueStatusRequest,
    VenueUpdateRequest,
)
from app.schemas.venue_special_rule import (
    SpecialRuleItem,
    SpecialRulesReplaceRequest,
    SpecialRulesResponse,
)

# 审计操作类型常量。
_ACTION_VENUE_CREATE = "venue_create"
_ACTION_VENUE_UPDATE = "venue_update"
_ACTION_VENUE_STATUS = "venue_status_change"
_ACTION_VENUE_HOURS_UPDATE = "venue_hours_update"
_ACTION_VENUE_MAINTENANCE_CREATE = "venue_maintenance_create"
_ACTION_VENUE_SPECIAL_RULES_UPDATE = "venue_special_rules_update"

# 维护窗口"受影响预约"仅统计这些仍可能受影响的活跃状态：
# 已完成/已取消/爽约/已拒绝的预约不再受未来维护窗口影响。
_ACTIVE_BOOKING_STATUSES = ACTIVE_BOOKING_STATUSES

router = APIRouter(tags=["venues"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


def _require_db() -> None:
    """数据库未就绪时返回 500（系统故障，非认证失败）。"""
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _resolve_image_url(image_ref: str | None) -> str | None:
    """把存储对象 key 解析为前端可访问的图片 URL。

    - image_ref 为空 → 返回 None（前端用类别图标/渐变占位）；
    - image_ref 已是完整 http(s) URL → 原样返回（兼容历史数据 / 外部图床）；
    - 否则视为对象 key：local 后端返回 storage_base_url/{key}，s3 后端返回短时签名 URL。

    每次请求重新解析（重新签名），避免临时 URL 过期后图片永久无法展示。
    """
    if not image_ref:
        return None
    if image_ref.startswith("http://") or image_ref.startswith("https://"):
        return image_ref
    try:
        from app.services.storage_service import storage_service

        return storage_service.get_access_url(image_ref)
    except Exception:  # noqa: BLE001 - 存储不可用时降级返回原 key，不阻断列表
        logger.warning("resolve image url failed for key=%s", image_ref, exc_info=True)
        return image_ref


def _lock_venue_row(db: Session, venue_id: int) -> Venue | None:
    """锁定父级场地行（当前读）。

    S4-3（Q7）：预约创建按「场地行 -> 用户行 -> 冲突行」加锁，并读取场地配置。
    管理端凡是会修改场地配置（容量 / 开放时间 / 维护 / 特殊规则 / 状态）的接口，
    必须在事务首步锁同一父级场地行，否则会与预约创建相互穿透。
    """
    return db.scalars(
        select(Venue)
        .where(Venue.id == venue_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def _write_audit(
    db: Session,
    operator_id: int,
    action: str,
    target_id: int,
    detail: dict,
) -> None:
    """写审计日志（与业务更新同事务，不含敏感信息）。"""
    db.add(
        AuditLog(
            operator_id=operator_id,
            action=action,
            target_type="venue",
            target_id=target_id,
            detail=json.dumps(detail, ensure_ascii=False),
        )
    )


def _to_brief(venue: Venue) -> VenueBrief:
    """Venue -> 简要响应（college_name 通过 relationship 冗余返回）。"""
    return VenueBrief(
        id=venue.id,
        name=venue.name,
        display_name=venue.display_name,
        category=venue.category,
        building=venue.building,
        floor=venue.floor,
        room_label=venue.room_label,
        location=venue.location,
        status=venue.status,
        publication_status=venue.publication_status,
        equipment=venue.equipment,
        image_url=_resolve_image_url(venue.image_url),
        college_id=venue.college_id,
        college_name=venue.college.name if venue.college else None,
        capacity=venue.capacity,
        description=venue.description,
        created_at=venue.created_at.isoformat() if venue.created_at else None,
        updated_at=venue.updated_at.isoformat() if venue.updated_at else None,
    )


def _to_public_item(venue: Venue, hours: list[HourItem]) -> PublicVenueItem:
    """Venue -> 学生端公开展示 DTO（中文映射 + 技术字段隔离）。

    display_name_label = display_name 优先，缺失回退 name；
    category_label / equipment_labels 为中文，未知值安全兜底；
    不返回 source / venue_code 等内部字段。
    """
    display_name = (venue.display_name or venue.name or "").strip() or (venue.name or "")
    equipment = list(venue.equipment or [])
    return PublicVenueItem(
        id=venue.id,
        display_name=display_name,
        display_name_label=display_name,
        category=venue.category,
        category_label=category_label(venue.category),
        building=venue.building,
        floor=venue.floor,
        room_label=venue.room_label,
        location=venue.location,
        capacity=venue.capacity,
        equipment=equipment,
        equipment_labels=[equipment_label(c) for c in equipment],
        description=venue.description,
        image_url=_resolve_image_url(venue.image_url),
        college_name=venue.college.name if venue.college else None,
        weekly_hours=hours,
    )


def _hour_to_item(h: VenueHours) -> HourItem:
    """VenueHours -> 响应 HourItem（时间 HH:MM）。"""
    return HourItem(
        weekday=h.weekday,
        open_time=h.open_time.strftime("%H:%M"),
        close_time=h.close_time.strftime("%H:%M"),
    )


def _hours_of(venue: Venue) -> list[HourItem]:
    """读取场地全部开放时间并排序（weekday 升序，null 排最前）。"""
    hs = sorted(
        venue.hours,
        key=lambda h: (h.weekday is None, h.weekday if h.weekday is not None else -1, h.open_time),
    )
    return [_hour_to_item(h) for h in hs]


def _hours_map(db: Session, venue_ids: list[int]) -> dict[int, list[HourItem]]:
    """批量查询一批场地的开放时间，避免 N+1。

    仅对传入的 venue_ids 做一次 IN 查询，按 venue_id 分组并排序，
    返回 {venue_id: [HourItem, ...]}；无开放时间的场地对应空列表。
    """
    if not venue_ids:
        return {}
    rows = db.query(VenueHours).filter(VenueHours.venue_id.in_(venue_ids)).all()
    grouped: dict[int, list[VenueHours]] = {}
    for r in rows:
        grouped.setdefault(r.venue_id, []).append(r)
    result: dict[int, list[HourItem]] = {}
    for vid in venue_ids:
        hs = sorted(
            grouped.get(vid, []),
            key=lambda h: (h.weekday is None, h.weekday if h.weekday is not None else -1, h.open_time),
        )
        result[vid] = [_hour_to_item(h) for h in hs]
    return result


def _hours_summary(hours: list[HourItem]) -> list[dict]:
    """开放时间摘要（用于审计 detail，结构化而非字符串）。"""
    return [
        {"weekday": h.weekday, "open_time": h.open_time, "close_time": h.close_time}
        for h in hours
    ]


# ============================ 公开接口 ============================


@router.get("/venues/categories")
def list_venue_categories() -> dict:
    """场地受控分类列表（阶段七）：返回 code + 中文名，供学生端分类入口使用。

    静态返回受控枚举，不依赖数据库；未知分类不会在此出现。
    """
    from app.core.venue_catalog import VENUE_CATEGORIES, category_label

    items = [{"code": c, "label": category_label(c)} for c in VENUE_CATEGORIES]
    return ok({"items": items})


@router.get("/venues")
def list_venues(
    category: str | None = Query(None, description="场地分类（受控枚举）"),
    keyword: str | None = Query(None, description="按可读名称/位置模糊搜索"),
    capacity_min: int | None = Query(None, ge=1, description="最小容量；capacity 为 NULL 不返回"),
    equipment: list[str] | None = Query(
        None, description="已配备设备筛选（可重复，包含任一即命中）"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    """学生端公开场地列表（阶段七）：仅返回已发布且启用的场地。

    - 只返回 publication_status=PUBLISHED 且 status=ENABLED 的场地；
    - 支持 category / keyword（匹配 display_name 或 name 或 location）/ capacity_min 筛选；
    - 支持 equipment 筛选（场地已配备设备包含任一选中设备）；
    - 返回统一公开展示 DTO（中文映射 + 技术字段隔离）。
    历史测试场地（LEGACY/DRAFT）不会出现在本列表。
    """
    _require_db()
    if category is not None and category not in VENUE_CATEGORIES:
        raise ApiError(Code.VALIDATION_ERROR, "category 含非法枚举值", http_status=422)

    offset = (page - 1) * page_size
    base = db.query(Venue).filter(
        Venue.publication_status == PUBLICATION_PUBLISHED,
        Venue.status == VENUE_STATUS_ENABLED,
    )
    if category is not None:
        base = base.filter(Venue.category == category)
    if keyword:
        like = f"%{keyword}%"
        name_conds = [
            Venue.display_name.like(like),
            Venue.name.like(like),
            Venue.location.like(like),
            Venue.building.like(like),
            Venue.room_label.like(like),
        ]
        # 关键词命中分类中文名时，额外匹配该分类场地（如搜「自习」命中「自习空间」）。
        # 这样用户输入口语化关键词（自习/研讨/活动/教室）也能搜到对应分类，
        # 而不是因为名称里没有「自习」三字而漏掉「自习空间」分类下的场地。
        matched_categories = [
            code for code, label in CATEGORY_LABELS.items() if keyword in label
        ]
        # 口语化别名兜底：如「自习室」虽不含「自习空间」，但通过搜索别名映射到自习空间分类。
        for alias, code in CATEGORY_SEARCH_ALIASES:
            if alias in keyword and code not in matched_categories:
                matched_categories.append(code)
        if matched_categories:
            name_conds.append(Venue.category.in_(matched_categories))
        base = base.filter(or_(*name_conds))
    if capacity_min is not None:
        base = base.filter(Venue.capacity >= capacity_min)
    if equipment:
        # 场地已配备设备（MySQL JSON 数组）包含任一选中设备即命中。
        # 使用 JSON_CONTAINS 原生函数（SQLAlchemy JSON.contains 对 MySQL 已弃用且不匹配）。
        from sqlalchemy import func

        for eq in equipment:
            base = base.filter(
                func.json_contains(Venue.equipment, func.json_quote(eq)) == 1
            )

    total = base.count()
    items = base.order_by(Venue.id).offset(offset).limit(page_size).all()

    hours_map = _hours_map(db, [v.id for v in items])
    rows = [
        _to_public_item(v, hours_map.get(v.id, [])).model_dump()
        for v in items
    ]
    data = {"items": rows, "total": total, "page": page, "page_size": page_size}
    return ok(data)


# S4-2-2：必须声明在 GET /venues/{venue_id} 之前。
# 若放在其后，FastAPI 会先匹配 {venue_id}: int，把 "available" 判成参数类型错误返回 422。
@router.get("/venues/available")
def list_available_venues(
    date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="查询日期 YYYY-MM-DD"),
    capacity_min: int | None = Query(None, ge=1, description="最小容量；capacity 为 NULL 不返回"),
    equipment: list[str] | None = Query(
        None, description="特殊设备审批条件（可重复）；仅代表需审批，不代表场地已配备"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    """公开只读场地空档查询（S4-2-2）。

    D-7 口径：无需登录、不返回个人信息，与 GET /api/venues 一致。
    第一版不实现 start_time / end_time；日期查询返回当天全部可用时段。
    计算全部由 app/services/availability.py 完成，本接口只读、不占位、不写库。
    """
    _require_db()
    try:
        target = DateType.fromisoformat(date)
    except ValueError:
        raise ApiError(Code.VALIDATION_ERROR, "date 不是合法日期（YYYY-MM-DD）", http_status=422)

    invalid = [e for e in (equipment or []) if e not in EQUIPMENT_TYPES]
    if invalid:
        raise ApiError(Code.VALIDATION_ERROR, "equipment 含非法枚举值", http_status=422)

    now = beijing_now()
    # D-3：超出滚动 72 小时窗口返回 400 / 30005，不返回空列表。
    if target < now.date() or datetime(target.year, target.month, target.day) > now + timedelta(hours=72):
        raise ApiError(
            BUSINESS_CODES["WINDOW_EXCEEDED"],
            "查询日期超出 72 小时提前预约窗口",
            http_status=400,
        )

    data = query_available_venues(
        db,
        target=target,
        now=now,
        capacity_min=capacity_min,
        equipment=list(dict.fromkeys(equipment or [])),
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@router.get("/venues/{venue_id}")
def get_venue(venue_id: int, db: Session = Depends(get_db)) -> dict:
    """公开场地详情（全角色可读），含 weekly_hours 与中文映射字段。

    阶段七：在保持 admin-web 兼容字段（name/college_name/status/...）的同时，
    附加 display_name_label / category_label / equipment_labels 中文映射，
    供学生端详情页直接展示，未知值安全兜底。
    """
    _require_db()
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    brief = _to_brief(venue)
    equipment = list(venue.equipment or [])
    display_name = (venue.display_name or venue.name or "").strip() or (venue.name or "")
    data = VenueBriefWithHours(**brief.model_dump(), weekly_hours=_hours_of(venue)).model_dump()
    data["display_name_label"] = display_name
    data["category_label"] = category_label(venue.category)
    data["equipment_labels"] = [equipment_label(c) for c in equipment]
    return ok(data)


# ============================ 管理接口 ============================


@admin_router.get("/venues")
def admin_list_venues(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = Query(None, description="按名称模糊搜索"),
    category: str | None = Query(None, description="按分类筛选"),
    status: str | None = Query(None, description="按状态筛选"),
    publication_status: str | None = Query(None, description="按发布状态筛选"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """管理端场地列表：按角色数据范围过滤，支持关键词/分类/状态/发布状态筛选。

    - COLLEGE_ADMIN：仅所属学院场地。
    - VENUE_ADMIN：仅授权场地。
    返回全部场地（含 DRAFT/LEGACY），区别于学生端公开列表。
    """
    _require_db()
    offset = (page - 1) * page_size

    base = db.query(Venue)
    roles = scopes.get_user_roles(user)

    if scopes.ROLE_COLLEGE_ADMIN in roles:
        base = base.filter(Venue.college_id == user.college_id)
    elif scopes.ROLE_VENUE_ADMIN in roles:
        venue_ids = scopes.venue_admin_scope(user)
        base = base.filter(Venue.id.in_(venue_ids)) if venue_ids else base.filter(Venue.id == -1)
    else:
        # 无管理角色：403。
        raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)

    if keyword:
        base = base.filter(Venue.name.like(f"%{keyword}%"))
    if category:
        base = base.filter(Venue.category == category)
    if status:
        base = base.filter(Venue.status == status)
    if publication_status:
        base = base.filter(Venue.publication_status == publication_status)

    total = base.count()
    items = base.order_by(Venue.id).offset(offset).limit(page_size).all()

    # 批量查询当前页场地的开放时间（一次 IN 查询，避免 N+1）。
    hours_map = _hours_map(db, [v.id for v in items])
    rows = []
    for v in items:
        brief = _to_brief(v)
        rows.append(
            VenueBriefWithHours(
                **brief.model_dump(), weekly_hours=hours_map.get(v.id, [])
            ).model_dump()
        )

    data = VenueListData(
        items=rows,
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@admin_router.post("/venues")
def create_venue(
    body: VenueCreateRequest,
    college_id: int = Depends(require_college_scope),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """新增场地：仅 COLLEGE_ADMIN，归属当前学院（college_id 由后端强制，不信任前端）。

    阶段七扩展：支持 display_name/category/building/floor/room_label/equipment/
    image_url 等展示字段。新场地默认 source=OFFICIAL、publication_status=DRAFT
    （草稿，需后续发布才进入学生端）。
    """
    _require_db()
    venue = Venue(
        name=body.name,
        display_name=body.display_name,
        category=body.category,
        building=body.building,
        floor=body.floor,
        room_label=body.room_label,
        location=body.location,
        status=VENUE_STATUS_ENABLED,
        publication_status=PUBLICATION_DRAFT,
        source=SOURCE_OFFICIAL,
        equipment=body.equipment,
        image_url=body.image_url,
        college_id=college_id,
        capacity=body.capacity,
        description=body.description,
    )
    db.add(venue)
    db.flush()  # 获取 venue.id 用于审计。

    _write_audit(
        db,
        operator_id=current_user.id,
        action=_ACTION_VENUE_CREATE,
        target_id=venue.id,
        detail={
            "name": venue.name,
            "display_name": venue.display_name,
            "category": venue.category,
            "building": venue.building,
            "floor": venue.floor,
            "room_label": venue.room_label,
            "location": venue.location,
            "college_id": venue.college_id,
            "capacity": venue.capacity,
        },
    )

    db.commit()
    db.refresh(venue)
    return ok(_to_brief(venue).model_dump())


def _check_venue_scope(user: User, venue: Venue) -> None:
    """校验当前用户是否可管理该场地（后端强制，不信任前端）。

    - COLLEGE_ADMIN：须为所属学院场地。
    - VENUE_ADMIN：须为已授权场地。
    - 其他角色 / 越权：403（不泄露资源存在性差异，统一 403）。
    """
    roles = scopes.get_user_roles(user)
    if scopes.ROLE_COLLEGE_ADMIN in roles:
        if venue.college_id == user.college_id:
            return
        raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)
    if scopes.ROLE_VENUE_ADMIN in roles:
        if venue.id in scopes.venue_admin_scope(user):
            return
        raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)
    raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)


@admin_router.put("/venues/{venue_id}")
def update_venue(
    venue_id: int,
    body: VenueUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """编辑场地：COLLEGE_ADMIN / VENUE_ADMIN（本场地），后端重新校验范围。"""
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_venue_scope(user, venue)

    before = {
        "name": venue.name,
        "display_name": venue.display_name,
        "category": venue.category,
        "building": venue.building,
        "floor": venue.floor,
        "room_label": venue.room_label,
        "location": venue.location,
        "capacity": venue.capacity,
        "equipment": venue.equipment,
        "image_url": venue.image_url,
        "description": venue.description,
    }

    if body.name is not None:
        venue.name = body.name
    if body.display_name is not None:
        venue.display_name = body.display_name
    if body.category is not None:
        venue.category = body.category
    if body.building is not None:
        venue.building = body.building
    if body.floor is not None:
        venue.floor = body.floor
    if body.room_label is not None:
        venue.room_label = body.room_label
    if body.location is not None:
        venue.location = body.location
    if body.capacity is not None:
        venue.capacity = body.capacity
    if body.equipment is not None:
        venue.equipment = body.equipment
    if body.image_url is not None:
        venue.image_url = body.image_url
    if body.description is not None:
        venue.description = body.description

    _write_audit(
        db,
        operator_id=user.id,
        action=_ACTION_VENUE_UPDATE,
        target_id=venue.id,
        detail={
            "before": before,
            "after": {
                "name": venue.name,
                "display_name": venue.display_name,
                "category": venue.category,
                "building": venue.building,
                "floor": venue.floor,
                "room_label": venue.room_label,
                "location": venue.location,
                "capacity": venue.capacity,
                "equipment": venue.equipment,
                "image_url": venue.image_url,
                "description": venue.description,
            },
        },
    )

    db.commit()
    db.refresh(venue)
    return ok(_to_brief(venue).model_dump())


@admin_router.patch("/venues/{venue_id}/status")
def change_venue_status(
    venue_id: int,
    body: VenueStatusRequest,
    college_id: int = Depends(require_college_scope),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """启用/停用场地：仅 COLLEGE_ADMIN，且场地须属于当前学院。"""
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None or venue.college_id != college_id:
        # 越权/不存在统一返回 404，不泄露存在性。
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)

    before_status = venue.status
    venue.status = body.status

    # 停用不删除历史预约，也不修改既有预约状态。
    _write_audit(
        db,
        operator_id=current_user.id,
        action=_ACTION_VENUE_STATUS,
        target_id=venue.id,
        detail={"before": before_status, "after": body.status},
    )

    db.commit()
    db.refresh(venue)
    return ok(_to_brief(venue).model_dump())


@admin_router.patch("/venues/{venue_id}/publication")
def change_venue_publication(
    venue_id: int,
    body: VenuePublicationRequest,
    college_id: int = Depends(require_college_scope),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """场地发布/下架（阶段七）：仅 COLLEGE_ADMIN，且场地须属于当前学院。

    - PUBLISHED：进入学生端公开列表；
    - DRAFT：草稿，不公开；
    - DISABLED：下架，不公开。
    不影响场地的 status（ENABLED/DISABLED 运营停用）与既有预约。
    """
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None or venue.college_id != college_id:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)

    before_status = venue.publication_status
    venue.publication_status = body.publication_status

    _write_audit(
        db,
        operator_id=current_user.id,
        action="venue_publication_change",
        target_id=venue.id,
        detail={"before": before_status, "after": body.publication_status},
    )

    db.commit()
    db.refresh(venue)
    return ok(_to_brief(venue).model_dump())


# ============================ 开放时间（S3-3） ============================


@admin_router.get("/venues/{venue_id}/hours")
def get_venue_hours(
    venue_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """查询场地开放时间：VENUE_ADMIN（本场地）/ COLLEGE_ADMIN（所属学院）。"""
    _require_db()
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_venue_scope(user, venue)
    return ok(VenueHoursResponse(venue_id=venue.id, hours=_hours_of(venue)).model_dump())


@admin_router.put("/venues/{venue_id}/hours")
def replace_venue_hours(
    venue_id: int,
    body: VenueHoursReplaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """整体替换场地开放时间（同事务：删旧 + 写新 + 审计，任一失败整体回滚）。

    空数组表示清空；成功后再查询返回保存结果。
    """
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_venue_scope(user, venue)

    # 当前读取代 relationship 懒加载：避免 RR 快照读到并发的旧时段后整体覆盖。
    old_hours = list(
        db.scalars(
            select(VenueHours)
            .where(VenueHours.venue_id == venue_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    before = [_hour_to_item(h) for h in old_hours]
    after = body.hours

    # 整体替换：删除旧时段。
    for h in old_hours:
        db.delete(h)
    db.flush()

    # 写入新时段。
    for item in after:
        db.add(
            VenueHours(
                venue_id=venue.id,
                weekday=item.weekday,
                open_time=item.open_time,  # "HH:MM" 字符串由 Time 列自动解析
                close_time=item.close_time,
            )
        )

    _write_audit(
        db,
        operator_id=user.id,
        action=_ACTION_VENUE_HOURS_UPDATE,
        target_id=venue.id,
        detail={
            "before": _hours_summary(before),
            "after": _hours_summary(after),
        },
    )

    db.commit()
    db.refresh(venue)
    return ok(VenueHoursResponse(venue_id=venue.id, hours=_hours_of(venue)).model_dump())


# ============================ 维护窗口（S3-4） ============================


def _maintenance_to_item(m: VenueMaintenance) -> MaintenanceItem:
    """VenueMaintenance -> 响应 MaintenanceItem。"""
    return MaintenanceItem(
        id=m.id,
        venue_id=m.venue_id,
        start_at=m.start_at.isoformat(),
        end_at=m.end_at.isoformat(),
        reason=m.reason,
    )


def _affected_bookings(db: Session, venue_id: int, start_at, end_at) -> list[AffectedBookingBrief]:
    """查询与维护窗口时间区间重叠的活跃预约（不修改任何预约状态）。

    半开区间重叠判断：booking.start_at < end_at AND booking.end_at > start_at。
    仅统计仍可能受影响的活跃状态（PENDING_APPROVAL/PENDING_CHECKIN/CHECKED_IN）。
    """
    rows = (
        db.query(Booking)
        .filter(
            Booking.venue_id == venue_id,
            Booking.start_at < end_at,
            Booking.end_at > start_at,
            Booking.status.in_(_ACTIVE_BOOKING_STATUSES),
        )
        .order_by(Booking.start_at)
        .all()
    )
    result = []
    for b in rows:
        result.append(
            AffectedBookingBrief(
                booking_id=b.id,
                booking_no=b.booking_no,
                user_name=b.user.name if b.user else None,
                start_at=b.start_at.isoformat(),
                end_at=b.end_at.isoformat(),
                status=b.status,
            )
        )
    return result


@admin_router.get("/venues/{venue_id}/maintenance")
def list_venue_maintenance(
    venue_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """查询场地维护窗口记录：VENUE_ADMIN（本场地）/ COLLEGE_ADMIN（所属学院）。"""
    _require_db()
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_venue_scope(user, venue)

    rows = (
        db.query(VenueMaintenance)
        .filter(VenueMaintenance.venue_id == venue_id)
        .order_by(VenueMaintenance.start_at)
        .all()
    )
    data = MaintenanceListResponse(
        venue_id=venue_id,
        items=[_maintenance_to_item(m) for m in rows],
    )
    return ok(data.model_dump())


@admin_router.post("/venues/{venue_id}/maintenance")
def create_venue_maintenance(
    venue_id: int,
    body: VenueMaintenanceCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建维护窗口（方案 B：正常保存 + 返回受影响预约，不自动改预约状态/扣分）。

    校验场地存在、权限范围、时间合法；查询时间重叠的活跃预约；
    写审计（同事务）；返回维护窗口 + affected_bookings。
    """
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_venue_scope(user, venue)

    maintenance = VenueMaintenance(
        venue_id=venue_id,
        start_at=body.start_at,
        end_at=body.end_at,
        reason=body.reason,
    )
    db.add(maintenance)
    db.flush()  # 获取 id 用于审计。

    # 查询受影响预约（仅读取，不修改预约状态、不扣分）。
    affected = _affected_bookings(db, venue_id, body.start_at, body.end_at)

    _write_audit(
        db,
        operator_id=user.id,
        action=_ACTION_VENUE_MAINTENANCE_CREATE,
        target_id=venue_id,
        detail={
            "start_at": body.start_at.isoformat(),
            "end_at": body.end_at.isoformat(),
            "reason": body.reason,
            "affected_count": len(affected),
        },
    )

    db.commit()
    db.refresh(maintenance)
    data = MaintenanceCreateResponse(
        maintenance=_maintenance_to_item(maintenance),
        affected_count=len(affected),
        affected_bookings=affected,
    )
    return ok(data.model_dump())


# ============================ 特殊预约条件（S3-5） ============================


def _check_special_rules_scope(user: User, venue: Venue) -> None:
    """特殊预约条件配置权限：仅 COLLEGE_ADMIN，且须为所属学院场地。

    需求说明书 §4.1.2 明确由学院管理员在场地配置中设定判定条件，
    场地管理员与学生均不得修改（后端强制，不信任前端隐藏按钮）。
    越权/非本学院统一 403，不泄露资源存在性差异。
    """
    roles = scopes.get_user_roles(user)
    if scopes.ROLE_COLLEGE_ADMIN not in roles:
        raise ApiError(Code.FORBIDDEN, "仅学院管理员可配置特殊预约条件", http_status=403)
    if venue.college_id != user.college_id:
        raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)


def _rule_to_item(rule: VenueSpecialRule) -> SpecialRuleItem:
    """ORM -> 响应项（config 为 JSON，原样返回）。"""
    return SpecialRuleItem(
        rule_type=rule.rule_type,
        is_enabled=rule.is_enabled,
        config=rule.config or {},
    )


def _rules_summary(rules: list[SpecialRuleItem]) -> list[dict]:
    """规则摘要（用于审计 detail，结构化）。"""
    return [r.model_dump() for r in rules]


@admin_router.get("/venues/{venue_id}/special-rules")
def get_venue_special_rules(
    venue_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """查询场地特殊预约条件：仅 COLLEGE_ADMIN（本学院）。"""
    _require_db()
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_special_rules_scope(user, venue)

    rules = sorted(venue.special_rules, key=lambda r: r.rule_type)
    data = SpecialRulesResponse(
        venue_id=venue.id,
        rules=[_rule_to_item(r) for r in rules],
    )
    return ok(data.model_dump())


@admin_router.put("/venues/{venue_id}/special-rules")
def replace_venue_special_rules(
    venue_id: int,
    body: SpecialRulesReplaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """整体替换场地特殊预约条件：仅 COLLEGE_ADMIN（本学院）。

    空数组清空全部规则；同一事务删除旧记录 + 写入新记录 + 审计，失败回滚。
    """
    _require_db()
    venue = _lock_venue_row(db, venue_id)
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    _check_special_rules_scope(user, venue)

    # 当前读取代 relationship 懒加载：避免 RR 快照读到并发修改前的旧规则，
    # 否则「删除旧规则 + 写入新规则」会覆盖掉别人刚提交的配置。
    old_rules = list(
        db.scalars(
            select(VenueSpecialRule)
            .where(VenueSpecialRule.venue_id == venue_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )

    before = [_rule_to_item(r) for r in sorted(old_rules, key=lambda r: r.rule_type)]
    before_summary = _rules_summary(before)

    # 删除旧规则，再写入新规则（同一事务）。
    # 必须先 flush 使删除落库，再插入新记录：唯一约束 (venue_id, rule_type)
    # 会在 UnitOfWork 中「先 INSERT 后 DELETE」导致同类型规则二次保存冲突（1062）。
    for old in old_rules:
        db.delete(old)
    db.flush()
    for item in body.rules:
        db.add(
            VenueSpecialRule(
                venue_id=venue_id,
                rule_type=item.rule_type,
                is_enabled=item.is_enabled,
                config=item.config,
            )
        )
    db.flush()

    _write_audit(
        db,
        operator_id=user.id,
        action=_ACTION_VENUE_SPECIAL_RULES_UPDATE,
        target_id=venue.id,
        detail={
            "before": before_summary,
            "after": _rules_summary(body.rules),
        },
    )

    db.commit()
    db.refresh(venue)

    after = sorted(venue.special_rules, key=lambda r: r.rule_type)
    data = SpecialRulesResponse(
        venue_id=venue.id,
        rules=[_rule_to_item(r) for r in after],
    )
    return ok(data.model_dump())
