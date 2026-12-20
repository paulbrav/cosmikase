"""One bounded CPU test. Run only against the synthetic input in a disposable workspace."""

from pathlib import Path


def main() -> int:
    with Path("input.txt").open("rb") as stream:
        data = stream.read(4)
    if data not in (b"41\n", b"42\n"):
        return 2
    # Compute a triangle number by summation, then compare with the closed form.
    limit = int(data) * 4_000_000
    expected = 42 * 4_000_000
    passed = sum(range(1, limit + 1)) == expected * (expected + 1) // 2
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
