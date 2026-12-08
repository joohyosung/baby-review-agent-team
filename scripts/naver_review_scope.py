"""Shared review scope: explicit all, bounded opt-in, immutable legacy evidence."""
ALL = 'all'
NO_NEW_ROUNDS = 6

def validate_limit(limit):
    if limit != ALL and (type(limit) is not int or limit < 1):
        raise ValueError('후기 범위는 all 또는 명시 양의 정수')
    return limit

def recorded_limit(manifest):
    # Missing old fields mean the historical default, never the new default.
    return validate_limit(manifest.get('requested_review_limit',1000))

def resolve_limit(request, manifest=None):
    limit=validate_limit(request.get('requested_review_limit',recorded_limit(manifest) if manifest is not None else ALL))
    if manifest is not None and limit != recorded_limit(manifest):
        raise ValueError('요청/불변 수집 범위 불일치')
    return limit

def validate_collection(manifest):
    if manifest.get('status')=='authorized_partial':
        from naver_partial_acceptance import validate_acceptance
        validate_acceptance(manifest)
    limit=recorded_limit(manifest)
    reviews=manifest.get('reviews',[])
    if not isinstance(reviews,list) or (limit != ALL and len(reviews)>limit):
        raise ValueError('후기 요청 상한 오류')
    if limit==ALL and manifest.get('status')=='completed':
        if manifest.get('multisource_schema') is not None:
            if manifest.get('review_stop_reason')!='all_sources_completed':raise ValueError('전체 출처 미완료')
        else:
            evidence=manifest.get('completion_evidence',{})
            if manifest.get('review_stop_reason')!='no_new_reviews' or type(evidence.get('consecutive_no_new')) is not int or evidence['consecutive_no_new']<NO_NEW_ROUNDS or evidence.get('wait_ms')!=2500:
                raise ValueError('전체 모드 종료 근거 부족')
    return limit

def scope_label(request):
    limit=request.get('requested_review_limit')
    if limit is None and request.get('collection_manifest'):
        import json
        from pathlib import Path
        limit=recorded_limit(json.loads(Path(request['collection_manifest']).read_text()))
    return '접근 가능한 전체 후기 모드(실제 확보 수 별도)' if limit==ALL else f'최대 {limit if limit is not None else 500}개'
