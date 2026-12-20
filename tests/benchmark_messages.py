import json
from pathlib import Path

from services.message_checker import analyze_message


DATASET_PATH = Path(__file__).with_name("sample_messages.json")


def main():
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        samples = json.load(file)

    passed = 0
    failed = 0

    print("\n========== FRAUDSHIELD MESSAGE BENCHMARK ==========\n")

    for sample in samples:
        result = analyze_message(sample["text"])

        expected = sample["expected_risk"].capitalize()
        actual = result["level"]

        if expected == actual:
            passed += 1
            status = "PASS"
        else:
            failed += 1
            status = "FAIL"

        print(
            f"ID {sample['id']} | "
            f"Expected: {expected} | "
            f"Actual: {actual} | "
            f"Score: {result['score']} | "
            f"[{status}]"
        )

        if status == "FAIL":
            print(f"  Category: {sample['category']}")
            print(f"  Message: {sample['text']}")
            print(f"  Reasons: {result['reasons']}")

    total = len(samples)

    print("\n========== FINAL SUMMARY ==========")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Total: {total}")

    if total:
        print(f"Agreement: {(passed / total) * 100:.1f}%")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
