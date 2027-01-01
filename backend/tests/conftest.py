import os

# Provide a test-only SECRET_KEY so pytest can import app.config without a real .env
os.environ.setdefault("SECRET_KEY", "pytest-only-ephemeral-secret-key-not-for-prod")
