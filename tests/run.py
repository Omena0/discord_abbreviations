"""Single entry point for the complete test suite."""
import pytest

if __name__ == "__main__":
    raise SystemExit(pytest.main(["-q", "tests"]))
