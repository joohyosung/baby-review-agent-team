from blog_paths import project_root
import os
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

BASE = project_root()
LATEST = BASE / "products/priority/groupbuy-latest.json"
KST = ZoneInfo("Asia/Seoul")


def timestamp(value, end_of_day=False):
    if not isinstance(value, str):
        raise ValueError("시각 기록 없음")
    if len(value) == 10:
        value += (
            "T23:59:59+09:00" if end_of_day
            else "T00:00:00+09:00"
        )
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("시각에 시간대 없음")
    return result


def valid_url(value):
    if not isinstance(value, str):
        return False
    parsed = urlsplit(value)
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not any(c.isspace() for c in value)
        and not value.startswith("[")
    )


def load_priority():
    """현재 시점에 유효한 우선 목록만 반환한다."""
    empty = {"priority_product_ids": [], "priority_category_ids": []}
    if os.environ.get("MASBI_SKIP_GROUPBUY_PRIORITY") == "1":
        return empty
    try:
        plan = json.loads(LATEST.read_text(encoding="utf-8"))
        now = datetime.now(KST)
        if now > timestamp(plan["valid_until"]):
            return empty

        active = []
        for offer in plan["priority_offers"]:
            if now - timestamp(offer["checked_at"]) > timedelta(hours=6):
                continue
            if offer.get("ends_at") and now > timestamp(
                offer["ends_at"], end_of_day=True
            ):
                continue
            active.append(offer)

        return {
            "priority_product_ids": list(dict.fromkeys(
                str(x["matched_product_id"]) for x in active
            )),
            "priority_category_ids": list(dict.fromkeys(
                str(x["matched_category_id"]) for x in active
                if x.get("matched_category_id")
            )),
        }
    except (OSError, ValueError, KeyError, TypeError):
        return empty


def main():
    parser = argparse.ArgumentParser(description="공동구매 우선 목록 생성")
    parser.add_argument("--input", required=True)
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    report = json.loads(input_path.read_text(encoding="utf-8"))
    now = datetime.now(KST)
    completed = timestamp(report["completed_at"])

    products = json.loads(
        (BASE / "products/raw/danawa/products.json").read_text(encoding="utf-8")
    )
    product_ids = {str(x["source_product_id"]) for x in products}
    config = json.loads(
        (BASE / "scripts/categories.json").read_text(encoding="utf-8")
    )
    category_ids = {
        str(x["category_id"]) for x in config["categories"]
        if x.get("enabled")
    }

    fresh = (
        report.get("investigation_status") in {"completed", "partial"}
        and -timedelta(minutes=5) <= now - completed <= timedelta(hours=6)
    )
    offers = report.get("offers")
    if not isinstance(offers, list):
        raise SystemExit("공동구매 후보 목록 형식이 다릅니다.")

    selected = []
    excluded = []
    unmatched = []

    for offer in offers:
        if offer.get("status") != "ongoing":
            continue
        try:
            if not fresh:
                raise ValueError("조사 결과가 오래됐거나 조사 오류 상태")
            checked = timestamp(offer.get("checked_at"))
            if not -timedelta(minutes=5) <= now - checked <= timedelta(hours=6):
                raise ValueError("상품 확인 시각이 유효 범위 밖")

            if offer.get("starts_at") and now < timestamp(offer["starts_at"]):
                raise ValueError("공동구매 시작 전")
            if offer.get("ends_at") and now > timestamp(
                offer["ends_at"], end_of_day=True
            ):
                raise ValueError("공동구매 종료")

            if not valid_url(offer.get("post_url")):
                raise ValueError("게시물 주소 형식 확인 필요")
            if not offer.get("status_evidence"):
                raise ValueError("진행 중 판단 근거 없음")

            # 앞으로 조사 담당자가 명시적으로 확인해야 하는 항목
            if offer.get("sale_confirmed") is not True:
                raise ValueError("현재 판매 상태 확인 표시 없음")
            if offer.get("match_confirmed") is not True:
                raise ValueError("상품 일치 확인 표시 없음")
            if not offer.get("match_evidence"):
                raise ValueError("상품 일치 근거 없음")

            pid = offer.get("matched_product_id")
            if pid is None or str(pid) not in product_ids:
                unmatched.append(offer)
                continue

            candidate = dict(offer)
            candidate["matched_product_id"] = str(pid)
            category = candidate.get("matched_category_id")
            candidate["matched_category_id"] = (
                str(category) if category is not None
                and str(category) in category_ids else None
            )
            selected.append(candidate)

        except (ValueError, TypeError) as error:
            excluded.append({
                "product_name": offer.get("product_name"),
                "reason": str(error),
            })

    plan = {
        "created_at": now.isoformat(),
        "source_file": str(input_path),
        "investigation_status": report.get("investigation_status"),
        "valid_until": (completed + timedelta(hours=6)).isoformat(),
        "priority_product_ids": list(dict.fromkeys(
            x["matched_product_id"] for x in selected
        )),
        "priority_category_ids": list(dict.fromkeys(
            x["matched_category_id"] for x in selected
            if x["matched_category_id"]
        )),
        "priority_offers": selected,
        "unmatched_ongoing_offers": unmatched,
        "excluded_ongoing_candidates": excluded,
        "limitations": report.get("limitations", []),
        "note": "자료 형식과 시각 검증 결과이며, 조사 근거의 사실성을 자동 보증하지 않음.",
    }

    LATEST.parent.mkdir(parents=True, exist_ok=True)
    temporary = LATEST.with_name("groupbuy-latest.json.tmp")
    temporary.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(LATEST)

    print("우선 상품:", len(plan["priority_product_ids"]), "개")
    print("우선 카테고리:", len(plan["priority_category_ids"]), "개")
    print("진행 중 후보 중 제외:", len(excluded), "건")
    print("우선 목록 저장:", LATEST)
    print("조사 결과 유효 여부:", "유효" if fresh else "기간 초과 또는 오류")
    print("검색·상품 수집·DB 변경: 수행하지 않음")


if __name__ == "__main__":
    main()
