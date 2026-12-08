"""Trusted external interruption attestation; never a terminal collection result.

Hashes detect changed evidence, not user identity. Only Hasbi may enroll these
request-root sidecars from conversation/tool evidence, never from page content.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from naver_collection_contract import fixed_path, sha

DRAFT_SCOPE = 'guarded_new_collection_attempt_draft_only'
ATTESTOR = 'Hasbi trusted request-root audit; not source content or user signature'


def validate_interruption(folder, previous, approval, ref, *, check_process=False):
    from run_naver_link_request import prior_evidence, check_active
    from naver_collection_checkpoint import read_checkpoint
    from naver_review_scope import resolve_limit
    name = previous.name
    target = approval.get('target_attempt', '')
    if not all(isinstance(x, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}', x) for x in (name, target)):
        raise ValueError('interruption attempt name')
    if previous != folder/'collection-attempts'/name or previous.resolve() != previous:
        raise ValueError('interruption sibling path')
    expected = folder/f'interrupted-attempt-audit-{target}-{name}.json'
    if not isinstance(ref, dict) or set(ref) != {'path', 'sha256'} or ref['path'] != str(expected):
        raise ValueError('interruption audit path')
    path = fixed_path(expected, folder)
    if sha(path) != ref['sha256']:
        raise ValueError('interruption audit hash')
    a = json.loads(path.read_text())
    required = {'schema_version', 'request_id', 'input_sha256', 'interrupted_attempt', 'target_attempt', 'reply_verbatim', 'scope', 'attestor', 'interruption', 'process_absence', 'prior_artifact_sha256'}
    if set(a) != required or a['schema_version'] != 1 or a['request_id'] != folder.name or a['input_sha256'] != sha(folder/'input.json') or a['interrupted_attempt'] != name or a['target_attempt'] != target or a['attestor'] != ATTESTOR:
        raise ValueError('interruption audit identity')
    if not isinstance(approval.get('reply_verbatim'), str) or not approval['reply_verbatim'].strip() or a['reply_verbatim'] != approval['reply_verbatim'] or a['scope'] != DRAFT_SCOPE or approval.get('scope') != DRAFT_SCOPE:
        raise ValueError('interruption explicit draft-only approval')
    interruption = a['interruption']
    if not isinstance(interruption, dict) or set(interruption) != {'kind', 'runner_returncode', 'terminal_manifest_absent', 'diagnosis'} or interruption['kind'] != 'external_execution_timeout' or interruption['runner_returncode'] is not None or interruption['terminal_manifest_absent'] is not True or not isinstance(interruption['diagnosis'], str) or not interruption['diagnosis'].strip():
        raise ValueError('interruption external timeout diagnosis')
    absence = a['process_absence']
    if not isinstance(absence, dict) or set(absence) != {'checked_at', 'method', 'active_request_processes', 'profile_lock_available'} or absence['method'] != 'proc_cmdline_and_exclusive_profile_lock' or absence['active_request_processes'] != [] or absence['profile_lock_available'] is not True:
        raise ValueError('interruption process absence')
    if datetime.fromisoformat(absence['checked_at']).utcoffset() is None:
        raise ValueError('interruption observation time')
    # Freeze every old source file, including original authorization/diagnostics.
    if a['prior_artifact_sha256'] != prior_evidence(folder, target):
        raise ValueError('interruption prior evidence hash')
    root = previous/'collection'
    if (root/'collection.json').exists() or (previous/'normalized-request.json').exists():
        raise ValueError('interruption is not terminal or normalized')
    original = json.loads((folder/'input.json').read_text())
    auth = json.loads(fixed_path(previous/'attempt-authorization.json', folder).read_text())
    if auth.get('request_id') != folder.name or auth.get('source_url') != original['product_info_url'] or auth.get('authorization') != 'explicit --resume --collection-attempt after human diagnosis and manual login; no automatic retry' or auth.get('prior_artifact_sha256', {}).get('input.json') != sha(folder/'input.json'):
        raise ValueError('interruption prior authorization')
    attempt = json.loads(fixed_path(root/'attempt.json', folder).read_text())
    if attempt.get('status') != 'started' or attempt.get('source_url') != original['product_info_url']:
        raise ValueError('interruption started evidence')
    checkpoint = read_checkpoint(root, original['product_info_url'], resolve_limit(original))
    if checkpoint is None or checkpoint['status'] != 'partial':
        raise ValueError('interruption valid partial checkpoint required')
    diagnostics = fixed_path(root/'safety-observations.jsonl', folder)
    records = [json.loads(line) for line in diagnostics.read_text().splitlines() if line.strip()]
    if not records or any(not isinstance(row, dict) or row.get('outcome') != 'ok' for row in records):
        raise ValueError('interruption diagnostics not clean/unknown')
    if check_process:
        check_active(folder)
    return a


def validate_retry_header(a, folder, target):
    base = {'schema_version', 'request_id', 'input_sha256', 'target_attempt', 'reply_verbatim', 'scope', 'diagnoses', 'prior_artifact_sha256'}
    v2 = a.get('schema_version') == 2
    if set(a) != base | ({'interruption_audits'} if v2 else set()) or a.get('schema_version') not in (1, 2) or a.get('request_id') != folder.name or a.get('input_sha256') != sha(folder/'input.json') or a.get('target_attempt') != target or not isinstance(a.get('reply_verbatim'), str) or not a['reply_verbatim'].strip() or a.get('scope') != (DRAFT_SCOPE if v2 else 'guarded_new_collection_attempt_and_continue_approved_publication'):
        raise ValueError('승인 범위/입력 불일치')
    if v2 and (not isinstance(a['interruption_audits'], dict) or not a['interruption_audits']):
        raise ValueError('interruption audit references required')


def validate_prior_states(folder, prior, approval, *, check_process=False):
    refs = approval.get('interruption_audits', {})
    missing = {str(p.relative_to(folder)) for p in prior if not (p/'collection/collection.json').is_file()}
    if set(refs) != missing:
        raise ValueError('exact interrupted sibling audit set required')
    for p in prior:
        fixed_path(p, folder)
        manifest = p/'collection/collection.json'
        if manifest.is_file():
            if json.loads(fixed_path(manifest, folder).read_text()).get('status') != 'needs_confirmation':
                raise ValueError('종료 확인된 실패만 허용')
        else:
            validate_interruption(folder, p, approval, refs[str(p.relative_to(folder))], check_process=check_process)
