"""pytest 全局 fixture（S5-1 收尾）。

为 M1-2 / M1-3 / S3-2~S3-6 等早期真实 MySQL 集成测试提供独立测试账号：
每个会话开始时按 PTEST_* 标识幂等创建/初始化测试学生、学院管理员、场地管理员。

密码由 tests._test_accounts 在会话内动态生成，仅存内存，不写入 Git / README /
验收文档；不触碰真实 DEV 账号与真实学号账号。
"""
from __future__ import annotations

import pytest

from app.core.database import get_session_factory
from tests._s52_fixtures import S52Context
from tests._test_accounts import ensure_test_accounts, load_test_credentials


@pytest.fixture(scope="session", autouse=True)
def test_accounts_ready():
    """会话级：确保 4 个专用测试账号存在且处于干净初始态。"""
    session = get_session_factory()()
    try:
        ensure_test_accounts(session)
    finally:
        session.close()
    yield


@pytest.fixture(scope="session")
def creds() -> dict[str, str]:
    """会话级凭据对象（任意键均返回会话内动态密码，不含持久化内容）。

    部分测试文件内定义了同名 function 级 fixture，会按 pytest 就近规则覆盖本
    fixture；它们返回的是同一个凭据对象，行为一致。
    """
    return load_test_credentials()


@pytest.fixture(scope="module")
def s52_ctx():
    """S5-2 模块级测试数据上下文（真实 MySQL，按 ID 精确回收）。"""
    ctx = S52Context()
    try:
        yield ctx
    finally:
        ctx.cleanup()
