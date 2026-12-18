"""The old Linux handoff may not be assembled on the isolated branch."""
from .package import OUT  # historical callers and test fixtures


def build():
    raise SystemExit(78)


if __name__ == "__main__":
    print("NO-GO. Old server handoff retired.")
    build()
