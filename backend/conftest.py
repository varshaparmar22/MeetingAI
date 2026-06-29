import os

# Must be first — before any app module is imported — so the rate limiter reads
# TESTING=true at module-init time and installs the no-op _TestingLimiter.
os.environ["TESTING"] = "true"
