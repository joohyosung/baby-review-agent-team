"""Exact as-of snapshots plus explicitly authorized append-only attempt lineage."""
import json,re
from pathlib import Path
from naver_collection_contract import fixed_path,sha,retry_approval_path

def validate_snapshot(folder,target,snapshot):
    from run_naver_link_request import prior_evidence
    from naver_interruption_audit import validate_retry_header
    folder=Path(folder)
    current=prior_evidence(folder,target)
    if not isinstance(snapshot,dict) or not snapshot:raise ValueError('empty historical snapshot')
    for name,digest in snapshot.items():
        p=fixed_path(folder/name,folder)
        if not p.is_file() or sha(p)!=digest or current.get(name)!=digest:raise ValueError('historical evidence missing/modified/replaced')
    extra=set(current)-set(snapshot)
    pending=set()
    for name in extra:
        parts=Path(name).parts
        if len(parts)<3 or parts[0]!='collection-attempts' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}',parts[1]):raise ValueError('unapproved historical addition')
        sibling=parts[1]
        if any(Path(k).parts[:2]==('collection-attempts',sibling) for k in snapshot):raise ValueError('addition inside frozen historical scope')
        pending.add(sibling)
    # Select only a successor whose approval freezes exactly the whole frontier.
    full=prior_evidence(folder,'__no_attempt__')
    while pending:
        accepted=None
        for name in sorted(pending):
            path=fixed_path(folder/'collection-attempts'/name/'attempt-authorization.json',folder)
            if not path.is_file():continue
            a=json.loads(path.read_text());approval=a.get('approval')
            if not isinstance(approval,dict):continue
            expected={k:v for k,v in full.items() if not (len(Path(k).parts)>1 and Path(k).parts[0]=='collection-attempts' and Path(k).parts[1] in pending)}
            if approval.get('prior_artifact_sha256')!=expected:continue
            validate_retry_header(approval,folder,name)
            ap=retry_approval_path(folder,name,Path(a.get('approval_path','')))
            if not ap.is_file() or sha(ap)!=a.get('approval_sha256') or json.loads(ap.read_text())!=approval:raise ValueError('later approval changed')
            request=json.loads((folder/'input.json').read_text())
            if a.get('request_id')!=folder.name or a.get('source_url')!=request.get('product_info_url') or a.get('authorization')!='explicit --resume --collection-attempt after human diagnosis and manual login; no automatic retry':raise ValueError('later audit identity')
            audit_hashes=a.get('prior_artifact_sha256',{})
            if not {'input.json','link-request.json'}<=set(audit_hashes) or any(expected.get(k)!=v for k,v in audit_hashes.items()):raise ValueError('later audit snapshot mismatch')
            diagnoses={'collection'}|{'collection-attempts/'+Path(k).parts[1] for k in expected if Path(k).parts[0]=='collection-attempts'}
            if set(approval.get('diagnoses',{}))!=diagnoses or any(not isinstance(v,str) or not v.strip() for v in approval['diagnoses'].values()):raise ValueError('later lineage diagnoses')
            for ref in approval.get('interruption_audits',{}).values():
                rp=fixed_path(Path(ref['path']),folder)
                if sha(rp)!=ref['sha256']:raise ValueError('later interruption audit changed')
                record=json.loads(rp.read_text())
                if record.get('prior_artifact_sha256')!=expected or record.get('target_attempt')!=name or record.get('request_id')!=folder.name:raise ValueError('later interruption lineage')
            ref=a.get('redirect_approval')
            if ref:
                rp=fixed_path(Path(ref['path']),folder)
                redirect=json.loads(rp.read_text())
                if sha(rp)!=ref['sha256'] or redirect.get('target_attempt')!=name or redirect.get('prior_artifact_sha256')!=expected:raise ValueError('later redirect lineage')
            accepted=name;break
        if accepted is None:raise ValueError('unapproved later attempt lineage')
        pending.remove(accepted)
    return snapshot
