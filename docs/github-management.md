# 기존 운영 폴더의 Git 관리와 경로 이전

## 2026-12-09 공개 준비 보완 (업로드·실행 승인 아님)

기존 기본 거부/파일별 허용 방식을 유지하고 루트 한국어 README를 추가했다. 누락된 로컬 모듈 8개와 정적 import 재귀 의존성을 내용으로 검토하여 6개만 추가했다: `naver_historical_snapshot.py`, `naver_interruption_audit.py`, `naver_safety_diagnostics.py`, `naver_safety_snapshot.py`, `product_info_presentation.py`, `shopping_connect_history.py` (모두 scripts 아래).

`scripts/naver_partial_acceptance.py:8`, `scripts/partial_publication.py:10`, `scripts/naver_redirect_approval.py:11`은 실제 운영 승인 문구가 포함되어 공개 후보에서 제외한다. `scripts/rinsbi_publish.py:26`의 개인 경로, `scripts/run_blog_request.py:36`의 메시징 식별자, `web/src/app/contact/page.tsx:17`의 연락처도 제외한다. 값 자체는 감사 보고에 복사하지 않는다. 이 중 기존 허용 항목 4개는 허용 규칙을 제거했고 누락 항목 2개는 추가하지 않았다. 운영 파일은 수정·삭제하지 않는다.

민감한 의존성을 공개용 대체 파일로 만들지 않았으므로 일부 import와 실행 진입점·웹 경로가 누락된다. 공개 후보만으로 완전 실행·빌드·게시를 보장하지 않는다. AST import 조사는 파일 내용 정적 검토이며 대상 모듈을 import하거나 실행하지 않았다. 동적 import·subprocess·정책·외부 설정·자산 의존성의 완전성은 미보장이다. 정규식 검사는 전문 secret/PII scanner, 바이너리/OCR 및 사람의 최종 공개 검토를 대체하지 않는다.

사용자 최신 지시에 따라 코드 테스트·빌드·프로그램 실행·네트워크·DB·게시·배포 검증은 생략했다. Git 후보/추적/ignore 및 내용·해시 검사만 수행하며 stage·commit·remote·push·GitHub 생성/공개·서비스 재시작·백업·새 export는 하지 않는다. 상세 후보 목록·발견 유형/줄·전후 해시 manifest는 Git 제외된 조직 작업 산출물 `/data/agent-organization/artifacts/blog-public-prep-20261209/`에 두며 Hasbi의 최종 검토를 기다린다. 아래의 이전 테스트 완료 문구는 과거 기록이지 이번 실행 결과가 아니다.

## 현재 상태와 금지선

운영 루트는 `/data/blog-automation` 그대로다. **소스 기준 루트 해석의 합성 오프라인 검증은 완료했지만 실제 이동·외부 의존성 검증은 미완료**이며, 이 문서는 이전 또는 게시 승인이 아니다. 별도 코드 사본/export 없이 원본 폴더에서 최소 경로 리팩터링했다. 원본 데이터와 운영 설정은 삭제하거나 치환하지 않는다.

루트 `.gitignore`는 기본 거부 + 파일별 허용목록이다. 새 코드도 검토 후 정확한 경로를 추가해야 한다. ignore는 운영 프로그램의 파일 읽기/쓰기에 영향을 주지 않지만, Git 보안 경계 자체는 아니다. `git add -f`로 우회할 수 있고 이미 추적된 파일에는 소급 적용되지 않는다. 추적 목록/로컬 secret·PII 검사 후 별도 승인 없이 stage, commit, remote, push하지 않는다. 이 준비 과정은 업로드 안전 인증이 아니다.

## Git에 포함하지 않는 운영 입력

requests, link-requests, reports, backups, articles, drafts, images, products, editorial, trials, presentations, private config, 브라우저 상태, DB/덤프, 로그, 저장 HTML, 가상환경, 의존성, 빌드 산출물은 제외한다. `scripts/tests`, 루트 tests, policies, 기존 docs와 tools는 실제 요청 fixture·이메일·운영 자료 재검토 전까지 보수적으로 전부 제외한다. DDL migration은 검토한 파일 하나만 허용한다. 공개 이미지도 원자료와 섞여 있으므로 `web/public` 전체는 아직 제외한다.

`web/src/content/posts.json`과 모든 백업은 원본 그대로 운영에 남기되 Git에서 제외한다. 공개 게시물이지만 실제 요청/제휴 추적 자료가 섞여 있다. Git 후보만으로 새 환경을 빌드/게시할 수 있다고 가정하지 않는다. 별도 승인된 데이터 공급 절차에서 게시 목록·정적 자산·운영 설정을 준비하고 무결성/권한을 검증해야 한다. 이 작업에서 예제 게시물이나 대체 운영 입력은 만들지 않았다.

## 준비 당시 읽기 전용 이전 의존성 감사 (아래 공통 루트 계약이 코드 부분을 대체)

- Python/scripts/정책에 `/data/blog-automation` 절대경로가 있다. 루트 설정 주입과 경로 해석 계약을 별도 설계해야 한다.
- DB 자격증명은 홈의 `docker/blog-postgres/.env` 등을 참조하는 구조다. 외부 credential 파일을 열거나 옮기지 않았다. 새 위치에서 동일 권한으로 읽을 수 있는지는 미검증이다.
- `.venv` 실행 스크립트의 shebang/activate 및 symlink는 현재 경로에 결합될 수 있다. 가상환경을 이동 복사하지 말고 별도 승인 후 새 위치에 재생성하고 interpreter를 검증한다.
- systemd 서비스/timer, 사용자 crontab 및 Hermes 예약/프로필의 WorkingDirectory/ExecStart/명령과 정책 참조도 함께 조사·승인해야 한다. 조회가 불가능한 범위는 미확인으로 남긴다. 다른 프로필/예약은 변경하지 않는다.
- collector checkpoint, manifest, source/evidence 경로, fingerprint 및 재사용 검증에 절대경로가 포함된다. 저장 증거를 일괄 문자열 치환하거나 과거 완료 상태를 승격하지 않는다. 이전 시 원본 해시 보존·경로 매핑·구버전 검증 호환을 설계한다.

### 이번 조회에서 확인한 사실

`masbi-collector.service`의 ExecStart와 WorkingDirectory는 현재 운영 루트를 참조한다. service는 inactive/dead/static, timer는 inactive/dead/disabled로 조회됐으며 활성화하거나 변경하지 않았다. `.venv/bin`에서 절대경로 shebang 4개, 저장 checkpoint/state/manifest에서 현재 운영 루트 참조 360줄을 확인했다. 정책/문서 및 여러 Hermes 프로필·예약 자료에도 참조가 있어 프로젝트 코드만 옮겨서는 완료되지 않는다. 현재 사용자 crontab 조회에는 해당 루트 문자열이 없었지만 간접 wrapper와 다른 사용자의 예약까지 없다는 뜻은 아니다. 상세 증거는 로컬 감사 metadata에 파일/라인/종류만 보존한다.

## 향후 이전 순서 (실행하지 않음)

1. 서비스/예약/프로필/외부 credential 소비자와 checkpoint 참조를 읽기 전용으로 목록화한다.
2. 루트 설정 주입과 과거 절대경로 해석 호환안을 만들고, 합성 fixture로만 오프라인 검증한다.
3. 명시 승인된 유지보수 창과 원복 경로를 확보한다. 실행 환경/권한/DB/자산/게시 목록 공급을 별도로 검증한다.
4. 그 뒤에만 실제 이동 및 서비스/예약 전환을 승인받는다. 수집/게시/배포는 각각 별도 승인한다.

## 공통 루트 해석 계약 (실제 이동 아님)

Python `scripts/blog_paths.py:project_root()`가 신뢰된 소스 파일의 절대·정규 경로에서 프로젝트 루트를 정한다. 현재 위치에서는 이전 `/data/blog-automation`과 정확히 같고, 소스를 정규 경로로 다른 루트에 설치하면 그 루트의 신규 요청·설정을 사용한다. cwd, 환경변수, 요청 JSON, 페이지 자료에서 루트를 받지 않는다. 상대경로·`..`·symlink source alias는 거절하며 정규 소스 경로로 실행해야 한다. 소스와 데이터의 별도 root, 임의 legacy alias 및 credential fallback은 지원하지 않는다. Bash launcher는 자기 파일 위치의 정규 parent를 사용한다.

승인 sidecar 위치·요청 폴더 containment·요청 바이트 SHA-256·이전 증거 해시·시도/범위 검증은 그대로다. **역사 자료의 절대경로 이동 호환은 지원하지 않는다.** 옛 경로를 자동 새 루트로 매핑하거나 파일/manifest/fingerprint/hash를 치환하지 않는다. 이동된 과거 요청은 기존 검증이 거절하면 중단한다. 필요하면 별도 승인된 manifest migration과 검증 설계가 선행되어야 하며 이번 변경은 재개 권한이 아니다.

실제 이동 전에 관리자가 서비스/systemd/cron/Hermes 프로필·예약/정책의 경로를 별도 승인으로 수동 점검·갱신해야 한다. 이 작업은 해당 설정을 수정하지 않았다. `.venv`는 복사하거나 shebang을 치환하지 말고 승인된 새 루트에서 가상환경을 재생성하고 고정 의존성·interpreter를 검증한다. 현재 실행·테스트 Python은 기존 `/data/blog-automation/.venv/bin/python`뿐이다. 외부 DB/홈 credential·브라우저 profile·자산 공급은 별도 검증 대상이다.

합성 회귀 테스트 `scripts/tests/test_blog_paths.py`와 launcher `scripts/run_masbi.sh`, helper만 정확한 allowlist에 추가했다. 나머지 `scripts/tests`와 실제 fixture는 계속 제외한다. 테스트는 `-B`로 pycache를 막고 scratch 전용 쓰기 및 socket/subprocess/DB deny wrapper에서 실행했다. 위험 DB 테스트 두 개는 import 전에 제외했으며 안전 suite의 기존 실패는 baseline과 비교한다. 운영 build/수집/게시/배포·서비스 재시작은 실행하지 않았다. 상세 테스트 로그·전후 hash/mode metadata·소스 diff는 활성 Hasbi scratch의 `blog-root-portability/`에 보관한다.

## 준비 단계 검증 범위 (과거 기록)

준비 전후 기존 파일 SHA-256/권한/목록을 비교한다. 새 관리 파일과 `.git`만 비교에서 제외한다. ignore는 기존 파일 전수와 존재하지 않는 중첩 위험 경로로 확인한다. 로컬 정규식 검사는 전문 scanner/OCR/바이너리 감사의 대체가 아니다. 공개 홈페이지 HTTP 응답만 읽고 광고·구매 링크를 클릭하지 않는다. 운영 코드 변경이 없으므로 빌드·테스트·DB 테스트·수집·게시·서비스 재시작은 수행하지 않는다. 홈페이지 200과 파일 보존은 전체 파이프라인 정상 동작을 보증하지 않는다.
