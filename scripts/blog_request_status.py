"""요청·링크 수집·게시 근거의 읽기 전용 통합 조회."""
from blog_paths import project_root
import argparse
import json
from pathlib import Path
from blog_workflow_status import workflow_summary

ROOT = project_root() / 'requests'


def summary(request_id, root=ROOT, *, link_root=None, reports_root=None):
    return workflow_summary(request_id, root, link_root, reports_root)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--request-id', required=True)
    args = ap.parse_args()
    try:
        result = summary(args.request_id, link_root=ROOT.parent/'link-requests', reports_root=ROOT.parent/'reports/rinsbi-publish')
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError) as exc:
        ap.error(str(exc))


if __name__ == '__main__':
    main()
