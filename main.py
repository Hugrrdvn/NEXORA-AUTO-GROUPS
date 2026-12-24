import json
import os
import re
import time
import urllib.request
import urllib.error

from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://api.langsearch.com/v1/web-search"

INPUT_FILE = Path("groups.json")
REPORT_FILE = Path("report.json")

MAX_NEW_PER_RUN = 4
RESULTS_PER_QUERY = 10
REQUEST_DELAY = 1.2

INVITE_PATTERN = re.compile(
    r"https?://chat\.whatsapp\.com/[A-Za-z0-9]{10,}",
    re.IGNORECASE
)

CATEGORIES = {
    "كرة القدم": [
        "مجموعات واتساب كرة القدم العربية",
        "جروبات مشجعي كرة القدم العرب واتساب",
    ],
    "الدردشة العربية": [
        "مجموعات واتساب دردشة عربية",
    ],
    "الألعاب": [
        "مجموعات واتساب ألعاب عربية",
    ],
    "التقنية": [
        "مجموعات واتساب التقنية العربية",
    ],
    "الأخبار": [
        "مجموعات واتساب أخبار عربية",
    ],
    "التعليم": [
        "مجموعات واتساب تعليمية عربية",
    ],
    "التجارة": [
        "مجموعات واتساب تجارة عربية",
    ],
}


def now():
    return datetime.now(timezone.utc).isoformat()


def load_groups():
    if not INPUT_FILE.exists():
        save_json(INPUT_FILE, [])

    try:
        data = json.loads(
            INPUT_FILE.read_text(encoding="utf-8")
        )
    except Exception as error:
        raise SystemExit(
            f"خطأ في قراءة groups.json: {type(error).__name__}"
        )

    if not isinstance(data, list):
        raise SystemExit(
            "يجب أن يكون محتوى groups.json قائمة"
        )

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


def search_web(query):
    api_key = os.environ.get("LANGSEARCH_API_KEY")

    if not api_key:
        raise RuntimeError(
            "LANGSEARCH_API_KEY غير موجود في إعدادات التشغيل"
        )

    body = {
        "query": query,
        "count": RESULTS_PER_QUERY,
        "contents": {
            "text": {
                "maxCharacters": 2500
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

    if not isinstance(payload, dict):
        raise RuntimeError("استجابة البحث غير مفهومة")

    api_code = payload.get("code")

    if api_code is not None and str(api_code) != "200":
        raise RuntimeError(
            f"رفض LangSearch الطلب: {payload.get('message', 'خطأ غير معروف')}"
        )

    data = payload.get("data") or {}
    webpages = data.get("webPages") or {}
    results = webpages.get("value") or []

    if not isinstance(results, list):
        raise RuntimeError("تنسيق نتائج البحث غير صحيح")

    return results


def extract_links(results):
    found = []

    for page in results:
        if not isinstance(page, dict):
            continue

        searchable_text = " ".join([
            str(page.get("name") or ""),
            str(page.get("url") or ""),
            str(page.get("snippet") or ""),
            str(page.get("text") or ""),
            " ".join(page.get("highlights") or [])
            if isinstance(page.get("highlights"), list)
            else ""
        ])

        for match in INVITE_PATTERN.finditer(searchable_text):
            url = match.group(0).rstrip(".,;")

            found.append({
                "url": url,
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
                150000
            ).decode(
                "utf-8",
                errors="replace"
            )

            if response.status == 200 and "whatsapp" in page.lower():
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
    print("=" * 45)
    print("NEXORA SMART GROUP HUNTER")
    print("=" * 45)

    groups = load_groups()

    known_urls = {
        item.get("url")
        for item in groups
        if isinstance(item, dict)
    }

    discovered = []
    search_errors = []

    print("المجموعات الموجودة:", len(known_urls))

    for category, queries in CATEGORIES.items():

        if len(discovered) >= MAX_NEW_PER_RUN:
            break

        for query in queries:

            if len(discovered) >= MAX_NEW_PER_RUN:
                break

            print(f"\nالبحث في: {category}")
            print("الاستعلام:", query)

            try:
                pages = search_web(query)
                links = extract_links(pages)

                added = 0

                for item in links:

                    url = item["url"]

                    if url in known_urls:
                        continue

                    known_urls.add(url)

                    discovered.append({
                        "name": (
                            item["source_title"]
                            or f"مجموعة واتساب - {category}"
                        ),
                        "url": url,
                        "category": category,
                        "source": item["source"],
                        "status": "غير مؤكد",
                        "found_at": now()
                    })

                    added += 1

                    if len(discovered) >= MAX_NEW_PER_RUN:
                        break

                print("صفحات البحث:", len(pages))
                print("روابط جديدة:", added)

            except Exception as error:

                message = (
                    f"{category}: {type(error).__name__}"
                )

                search_errors.append(message)

                print("تعذر البحث:", message)

            time.sleep(REQUEST_DELAY)

    groups.extend(discovered)

    save_json(INPUT_FILE, groups)

    print("\nبدء فحص جميع الروابط...")

    report = []

    for index, group in enumerate(groups, start=1):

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
            f"{index}. {checked['name']}: "
            f"{checked['status']}"
        )

    save_json(REPORT_FILE, report)

    print("\n" + "=" * 45)
    print("اكتمل تشغيل NEXORA")
    print("المجموعات الجديدة:", len(discovered))
    print("إجمالي المجموعات:", len(groups))
    print("نتائج الفحص:", len(report))
    print("أخطاء البحث:", len(search_errors))
    print("ملف البيانات:", INPUT_FILE)
    print("ملف التقرير:", REPORT_FILE)
    print("=" * 45)


if __name__ == "__main__":
    main()
