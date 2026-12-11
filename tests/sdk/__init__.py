"""Regression checks for optional maintenance tools."""

# With "discover -s tests", unittest puts tests/ first and imports this package
# as sdk. Resolve production submodules from the real SDK in that invocation.
if __name__ == "sdk":
    from pathlib import Path

    __path__.append(str(Path(__file__).resolve().parents[2] / "sdk"))
