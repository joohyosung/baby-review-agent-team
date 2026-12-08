"""Explicit, offline recording of an already verified website publication."""
from blog_paths import project_root
import argparse
import fcntl
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from blog_workflow_status import publication_evidence, read_object, safe_path, sha256, required_request

ROOT = project_root()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_create(path, data):
    with Path(path).open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(Path(path).parent)


def reconcile(request_id, report, expected_state_sha256, *, apply=False, approval=None, requests_root=ROOT/'requests', reports_root=ROOT/'reports/rinsbi-publish'):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', request_id):
        raise ValueError('요청 ID 오류')
    requests_root, reports_root = Path(requests_root), Path(reports_root)
    folder = safe_path(requests_root/request_id, requests_root)
    state_path = safe_path(folder/'state.json', requests_root)
    report = safe_path(Path(report), reports_root)
    def validate():
        if sha256(state_path) != expected_state_sha256:
            raise ValueError('state 해시가 변경됨')
        req = required_request(folder)
        state = read_object(state_path, requests_root)
        if req.get('channel', 'website') != 'website' or req.get('test_only') or state.get('published') or state.get('status') == 'published':
            raise ValueError('보정 대상이 아닙니다.')
        evidence = publication_evidence(folder, reports_root)
        if evidence.get('evidence_status') != 'verified' or evidence.get('report_path') != str(report):
            raise ValueError('동일 원고의 명확한 검증 통과 근거가 필요합니다.')
        if apply:
            if approval is None:
                raise ValueError('명시 승인 파일 필요')
            approval_path = Path(approval).absolute()
            actual = read_object(approval_path, approval_path.parent)
            expected = {'schema_version': 1, 'request_id': request_id, 'state_sha256': expected_state_sha256, 'report_sha256': sha256(report), 'action': 'record_verified_publication'}
            if actual != expected:
                raise ValueError('승인 범위/해시 불일치')
        return state, evidence
    state, evidence = validate()
    if not apply:
        return {'action': 'dry_run', 'evidence': evidence}
    lock_path = safe_path(folder/'.execution.lock', requests_root)
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state, evidence = validate()
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        audit = safe_path(folder/'reconciliation'/stamp, requests_root)
        audit.mkdir(parents=True, exist_ok=False)
        durable_create(audit/'state.before.json',state_path.read_bytes())
        record = {'request_id': request_id, 'state_sha256': expected_state_sha256, 'report_path': str(report), 'report_sha256': sha256(report), 'recorded_at': stamp, 'action': 'record_verified_publication', 'live_reverified': False}
        durable_create(audit/'audit.json',json.dumps(record, ensure_ascii=False, indent=2).encode('utf-8'))
        sync_directory(audit)
        sync_directory(audit.parent)
        sync_directory(folder)
        state.update(status='published', published=True, publication_reconciliation=record)
        state.setdefault('stages', {}).setdefault('publish', {}).update(status='success', reconciled_report=str(report))
        fd, name = tempfile.mkstemp(dir=folder, prefix='.state-reconcile-')
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(state, stream, ensure_ascii=False, indent=2)
                stream.flush(); os.fsync(stream.fileno())
            # Recheck all evidence immediately before replacement.
            validate()
            os.replace(name, state_path)
            directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try: os.fsync(directory)
            finally: os.close(directory)
        finally:
            if os.path.exists(name): os.unlink(name)
    return {'action': 'recorded', 'audit': str(audit), 'live_reverified': False}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--request-id', required=True)
    ap.add_argument('--report', required=True, type=Path)
    ap.add_argument('--expected-state-sha256', required=True)
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--approval', type=Path)
    a = ap.parse_args()
    try:
        print(json.dumps(reconcile(a.request_id, a.report, a.expected_state_sha256, apply=a.apply, approval=a.approval), ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError) as exc:
        ap.error(str(exc))

if __name__ == '__main__':
    main()
