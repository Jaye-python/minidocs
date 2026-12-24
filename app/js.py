import secrets

# 64 bytes -> 128-character hex string (512 bits of entropy)
jwt_secret_hex = secrets.token_hex(64)

# Or 64 bytes -> ~86-character URL-safe base64 string (512 bits of entropy)
jwt_secret_urlsafe = secrets.token_urlsafe(64)

print(f"JWT_SECRET={jwt_secret_hex}")