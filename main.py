import json
import os
import re
import time
import urllib.request
import urllib.error

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

API_URL = "https://api.langsearch.com/v1/web-search"

INPUT_FILE = Path("groups.json")
REPORT_FILE = Path("report.json")

INVITE_PATTERN = re.compile(
    r"https?://chat\.whatsapp\.com/[A-Za-z0-9]{10,}"
)

CATEGORIES = {
    "كرة القدم": [
        "روابط مجموعات واتساب كرة القدم العربية",
        "جروبات واتساب مشجعي كرة القدم العرب",
    ],
    "الدردشة العربية": [
        "روابط مجموعات واتساب دردشة عربية عامة",
    ],
    "الألعاب": [
        "روابط مجموعات واتساب ألعاب عربية",
    ],
    "التقنية": [
        "روابط مجموعات واتساب التقنية العربية",
    ],
    "الأخبار": [
        "روابط مجموعات واتساب أخبار عربية",
    ],
    "التعليم": [
        "روابط مجموعات واتساب تعليمية عربية",
    ],
    "التجارة": [
        "روابط مجموعات واتساب التجارة العربية",
    ],
}


def now():
    return datetime.now(timezone.utc).isoformat()


def load_groups():
    if not INPUT_FILE.exists():
        INPUT_FILE.write_text(
            "[]",
            encoding="utf-8"
        )

    try:
        data = json.loads(
            INPUT_FILE.read_text(encoding="utf-8")
        )
    except Exception:
        raise SystemExit("ملف groups.json غير صالح")

    if not isinstance(data, list):
        raise SystemExit("محتوى groups.json يجب أن يكون قائمة")

    return data


def save_json(path, data):
    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


def langsearch(query):
    api_key = os.environ.get("LANGSEARCH_API_KEY")

    if not api_key:
        raise RuntimeError(
            "لم يتم العثور على LANGSEARCH_API_KEY"
        )

    body = {
        "query": query,
        "count": 10,
        "contents": {
            "text": {
                "maxCharacters": 3000
            }
        },
        "freshness": "noLimit"
    }

    request = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    with urllib.request.urlopen(
        request,
        timeout=40
    ) as response:
        payload = json.loads(
            response.read().decode("utf-8")
        )

    if str(payload.get("code")) != "200":
        raise RuntimeError(
            "LangSearch رفض الطلب"
        )

    return (
        payload.get("data", {})
        .get("webPages", {})
        .get("value", [])
    )


def extract_invites(results):
    found = []

    for page in results:
        if not isinstance(page, dict):
            continue

        text = " ".join([
            str(page.get("name", "")),
            str(page.get("url", "")),
            str(page.get("snippet", "")),
            str(page.get("text", "")),
        ])

        links = INVITE_PATTERN.findall(text)

        for link in links:
            found.append({
                "url": link.rstrip(".,;)]}"),
                "source": page.get("url", ""),
                "source_title": page.get("name", "")
            })

    return found


def check_link(url):
    result = {
        "url": url,
        "status": "غير مؤكد",
        "checked_at": now()
    }

    if not INVITE_PATTERN.fullmatch(url):
        result["reason"] = "صيغة الرابط غير صحيحة"
        return result

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=15
        ) as response:
            page = response.read(
                200000
            ).decode(
                "utf-8",
                errors="replace"
            )

        if "whatsapp" in page.lower():
            result["reason"] = (
                "صفحة الدعوة استجابت، "
                "لكن صلاحية الانضمام غير مؤكدة"
            )
        else:
            result["reason"] = (
                "تعذر إثبات صلاحية الدعوة"
            )

    except urllib.error.HTTPError as error:
        result["reason"] = (
            f"استجابة HTTP: {error.code}"
        )

    except Exception as error:
        result["reason"] = (
            f"تعذر الفحص: {type(error).__name__}"
        )

    return result


def main():
    print("NEXORA SMART GROUP HUNTER")
    print("=" * 40)

    groups = load_groups()

    known_urls = {
        item.get("url")
        for item in groups
        if isinstance(item, dict)
    }

    discovered = []

    for category, queries in CATEGORIES.items():
        for query in queries:
            print(f"\nبحث: {category}")

            try:
                pages = langsearch(query)
                links = extract_invites(pages)

                for item in links:
                    url = item["url"]

                    if url in known_urls:
                        continue

                    known_urls.add(url)

                    discovered.append({
                        "name": item["source_title"]
                        or "مجموعة واتساب",
                        "url": url,
                        "category": category,
                        "source": item["source"],
                        "status": "غير مؤكد",
                        "found_at": now()
                    })

                print(
                    f"نتائج البحث: {len(pages)}"
                )
                print(
                    f"روابط جديدة: {len(links)}"
                )

            except Exception as error:
                print(
                    "تعذر تنفيذ البحث:",
                    type(error).__name__
                )

            time.sleep(1)

    groups.extend(discovered)

    save_json(INPUT_FILE, groups)

    print("\nبدء فحص الروابط...")

    report = []

    for group in groups:
        if not isinstance(group, dict):
            continue

        url = group.get("url", "")

        if not isinstance(url, str):
            continue

        checked = check_link(url)

        checked["name"] = group.get(
            "name",
            "مجموعة واتساب"
        )

        checked["category"] = group.get(
            "category",
            "عام"
        )

        checked["source"] = group.get(
            "source",
            ""
        )

        report.append(checked)

        print(
            checked["name"],
            ":",
            checked["status"]
        )

    save_json(REPORT_FILE, report)

    print("\n" + "=" * 40)
    print("اكتمل تشغيل NEXORA")
    print("الروابط الجديدة:", len(discovered))
    print("إجمالي الروابط:", len(groups))
    print("تقرير الفحص:", REPORT_FILE)


if __name__ == "__main__":
    main()
