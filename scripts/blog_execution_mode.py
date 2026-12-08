"""원고 전용 요청을 게시 요청과 구분한다. 기존 요청 JSON을 변경하지 않는다."""


def validate_mode_args(args):
    draft_only = getattr(args, 'draft_only', False)
    publish_draft = getattr(args, 'publish_draft', False)
    if draft_only and publish_draft:
        raise ValueError('--draft-only와 --publish-draft는 함께 사용할 수 없습니다.')
    if publish_draft and not getattr(args, 'resume', False):
        raise ValueError('--publish-draft는 명시적 게시 요청에 --resume과 함께 사용합니다.')


def resolve_mode(state, args):
    validate_mode_args(args)
    if getattr(args, 'publish_draft', False):
        return 'publish'
    if getattr(args, 'draft_only', False) or state.get('execution_mode') == 'draft_only':
        return 'draft_only'
    return 'publish'


def hold_draft(state, args, save_state, report):
    """이미 검증한 원고에서 게시 진입을 차단한다. 부작용은 인자로 전달한다."""
    state['execution_mode'] = resolve_mode(state, args)
    if state['execution_mode'] != 'draft_only':
        return False
    state['status'] = 'draft_ready'
    state['published'] = False
    state['next_action'] = '사용자 게시 요청 후 --resume --publish-draft'
    save_state()
    report()
    return True
