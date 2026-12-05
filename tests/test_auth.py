from tassili.auth import hash_password, verify_password


def test_password_hash_round_trip():
    encoded = hash_password("correct horse battery")
    assert encoded.startswith("pbkdf2_sha256$")
    assert verify_password("correct horse battery", encoded)
    assert not verify_password("wrong password", encoded)


def test_short_password_rejected():
    try:
        hash_password("short")
    except ValueError as exc:
        assert "10 characters" in str(exc)
    else:
        raise AssertionError("short password should be rejected")
