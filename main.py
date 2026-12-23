import json
import re
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

INPUT_FILE = Path("groups.json")
REPORT_FILE = Path("report.json")

INVITE_PATTERN = re.compile(
    r"https?://chat\.whatsapp\.com/[A-Za-z0-9]+"
)

def check_link(url):
    result = {
        "url": url,
        "status": "غير مؤكد",
        "checked_at": datetime.now(timezone.utc).isoformat()
    }

    if not INVITE_PATTERN.fullmatch(url):
        result["reason"] = "صيغة الرابط غير صحيحة"
        return result

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    try:
        with urllib.request.urlopen(
            request, timeout=15
        ) as response:
            page = response.read(200000).decode(
                "utf-8", errors="replace"
            )

        if "invite" in page.lower() and (
            "whatsapp" in page.lower()
        ):
            result["reason"] = (
                "صفحة الدعوة استجابت؛ "
                "لكن صلاحية الانضمام غير مؤكدة"
            )
        else:
            result["reason"] = (
                "تعذر إثبات صلاحية الدعوة"
            )

    except urllib.error.HTTPError as error:
        result["reason"] = f"استجابة HTTP: {error.code}"

    except Exception as error:
        result["reason"] = (
            f"تعذر الفحص: {type(error).__name__}"
        )

    return result


def main():
    if not INPUT_FILE.exists():
        INPUT_FILE.write_text(
            json.dumps([], ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    try:
        groups = json.loads(
            INPUT_FILE.read_text(encoding="utf-8")
        )
    except Exception:
        raise SystemExit("ملف groups.json غير صالح")

    if not isinstance(groups, list):
        raise SystemExit("يجب أن تكون بيانات المجموعات قائمة")

    results = []

    for group in groups:
        if not isinstance(group, dict):
            continue

        url = group.get("url", "")
        if not isinstance(url, str):
            continue

        checked = check_link(url)
        checked["name"] = group.get("name", "مجموعة بدون اسم")
        checked["category"] = group.get("category", "عام")
        results.append(checked)

        print(checked["name"], ":", checked["status"])

    REPORT_FILE.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"اكتمل الفحص. عدد الروابط: {len(results)}")


if __name__ == "__main__":
    main()
