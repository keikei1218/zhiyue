"""密码安全工具单元测试（不依赖数据库）。

覆盖：bcrypt 哈希/验证、UTF-8 72 字节校验、中文/emoji 按字节数校验、
超长密码拒绝、空哈希/空密码处理。
"""
import pytest

from app.core.security import (
    BCRYPT_MAX_BYTES,
    PASSWORD_MIN_CHARS,
    hash_password,
    password_byte_length,
    validate_password,
    verify_password,
)


def test_byte_length_vs_char_length() -> None:
    """字符数 != 字节数：中文一字 3 字节，emoji 4 字节。"""
    assert password_byte_length("a") == 1
    assert password_byte_length("中") == 3
    assert password_byte_length("😀") == 4
    # 24 个中文字符 = 72 字节（到上限）
    assert password_byte_length("中" * 24) == BCRYPT_MAX_BYTES


def test_validate_password_min_length() -> None:
    with pytest.raises(ValueError):
        validate_password("1234567")  # 7 字符 < 8


def test_validate_password_ok() -> None:
    validate_password("abcdefgh")  # 8 字符 ASCII，8 字节


def test_validate_password_rejects_over_72_bytes() -> None:
    # 30 个中文字符 = 90 字节 > 72
    with pytest.raises(ValueError):
        validate_password("密" * 30)


def test_validate_password_accepts_24_chinese_chars() -> None:
    # 24 个中文 = 72 字节，正好在边界内
    validate_password("密" * 24)


def test_hash_and_verify_roundtrip() -> None:
    pw = "Passw0rd中文!"
    h = hash_password(pw)
    assert h != pw
    assert verify_password(pw, h) is True


def test_verify_wrong_password() -> None:
    h = hash_password("correct-password")
    assert verify_password("wrong-password", h) is False


def test_verify_empty_hash() -> None:
    assert verify_password("anything", "") is False
    assert verify_password("", "") is False


def test_verify_over_72_bytes_returns_false() -> None:
    """超 72 字节密码不应进入 bcrypt，直接判定不匹配。"""
    h = hash_password("correct-password")
    assert verify_password("密" * 30, h) is False


def test_verify_invalid_hash_format() -> None:
    """非法哈希格式不应抛异常，统一返回 False。"""
    assert verify_password("password", "not-a-valid-bcrypt-hash") is False


def test_chinese_and_emoji_password_roundtrip() -> None:
    """中文 + emoji 密码按 UTF-8 编码正确哈希与验证。"""
    pw = "密码🔒123456"
    assert password_byte_length(pw) <= BCRYPT_MAX_BYTES
    h = hash_password(pw)
    assert verify_password(pw, h) is True
    assert verify_password("密码🔒123456", h) is True
    assert verify_password("密码🔒123457", h) is False
