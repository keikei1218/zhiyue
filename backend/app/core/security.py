"""密码安全工具：bcrypt 哈希 + UTF-8 字节长度校验。

安全约束（依据 M1-1 设计 V1.2）：
- bcrypt 输入上限为 72 字节（bytes），而非 72 个字符（characters）。
  中文（UTF-8）一字 3 字节、emoji 4 字节，因此不能以字符数替代字节数。
- 登录、注册、修改密码统一执行「UTF-8 字节长度 <= 72」校验；
  超限直接拒绝，不得调用 bcrypt（避免 bcrypt 静默截断导致安全隐患）。
- 密码最小长度暂按 8 个字符（不加复杂度规则）。
- 密码不得明文保存、不得写入日志。
"""
from __future__ import annotations

import bcrypt

# bcrypt 输入字节上限（bytes）。
BCRYPT_MAX_BYTES = 72
# 密码最小长度（字符数，暂定 8）。
PASSWORD_MIN_CHARS = 8
# bcrypt 成本因子。
BCRYPT_ROUNDS = 12


def password_byte_length(password: str) -> int:
    """返回密码 UTF-8 编码后的字节数。"""
    return len(password.encode("utf-8"))


def validate_password(password: str) -> None:
    """校验密码，不合法时抛出 ValueError（调用方转为 422）。

    规则：
    - 长度（字符数）不小于 PASSWORD_MIN_CHARS。
    - UTF-8 编码字节数不超过 BCRYPT_MAX_BYTES（72）。
    """
    if len(password) < PASSWORD_MIN_CHARS:
        raise ValueError(f"密码长度不能少于 {PASSWORD_MIN_CHARS} 个字符")
    byte_len = password_byte_length(password)
    if byte_len > BCRYPT_MAX_BYTES:
        raise ValueError(f"密码过长（UTF-8 编码 {byte_len} 字节，超出 {BCRYPT_MAX_BYTES} 字节上限）")


def hash_password(password: str) -> str:
    """生成密码哈希。

    调用前必须通过 validate_password；此处不重复校验字节长度，
    但出于防御，仍直接生成 bcrypt 哈希（bcrypt 会处理 72 字节内输入）。
    返回的哈希为 str（bcrypt 库 4.x 默认返回 str）。
    """
    pw_bytes = password.encode("utf-8")
    hashed = bcrypt.hashpw(pw_bytes, bcrypt.gensalt(rounds=BCRYPT_ROUNDS))
    # bcrypt 4.x 的 hashpw 返回 bytes，需转为 str 以便存储。
    if isinstance(hashed, bytes):
        return hashed.decode("utf-8")
    return hashed


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文密码与哈希是否匹配。

    - 校验前先做字节长度检查：超 72 字节的密码不可能合法，直接返回 False，
      避免进入 bcrypt.checkpw。
    - password_hash 为空或非法时返回 False。
    """
    if not password or not password_hash:
        return False
    try:
        if password_byte_length(password) > BCRYPT_MAX_BYTES:
            return False
        pw_bytes = password.encode("utf-8")
        hash_bytes = password_hash.encode("utf-8")
        return bcrypt.checkpw(pw_bytes, hash_bytes)
    except (ValueError, TypeError):
        # 非法哈希（格式错误）不抛出，统一按不匹配处理。
        return False
