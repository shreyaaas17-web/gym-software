import os

# The shared app instance must not throttle the test suite. Rate limiting is covered by
# tests/test_rate_limit.py, which builds its own middleware with explicit limits.
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
