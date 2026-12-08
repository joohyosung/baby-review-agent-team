from blog_paths import project_root
import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = project_root()
SCRIPTS = BASE / "scripts"
ROOT = BASE / "products/priority"
LATEST = ROOT / "groupbuy-latest.json"
KST = ZoneInfo("Asia/Seoul")


def now():
    return datetime.now(KST).isoformat()


def write_latest(data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=ROOT,
            prefix=".groupbuy-", suffix=".tmp", delete=False
        ) as file:
            temporary = Path(file.name)
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, LATEST)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
    except ProcessLookupError:
        pass


def render_prompt(template, result_path, previous_path):
    """Render only explicit template slots; never rewrite historical evidence."""
    return (template.replace("__PROJECT_ROOT__", str(project_root()))
            .replace("__RESULT_FILE__", str(result_path))
            .replace("__PREVIOUS_FILE__", str(previous_path)))


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / ".preflight.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("다른 공동구매 조사가 실행 중입니다.")

        stamp = datetime.now(KST).strftime("%Y%m%d-%H%M%S-%f")
        folder = ROOT / "runs" / stamp
        folder.mkdir(parents=True, exist_ok=False)
        result_path = folder / "result.json"
        previous_path = folder / "previous-priority.json"
        log_path = folder / "agent-output.txt"
        audit_path = folder / "runner-info.json"

        if LATEST.is_file():
            previous_path.write_bytes(LATEST.read_bytes())
        else:
            previous_path.write_text("{}", encoding="utf-8")

        empty = {
            "created_at": now(),
            "valid_until": now(),
            "investigation_status": "running",
            "priority_product_ids": [],
            "priority_category_ids": [],
            "priority_offers": [],
            "limitations": ["이번 조사 결과 확인 대기"],
        }
        write_latest(empty)

        audit = {
            "started_at": now(),
            "completed_at": None,
            "state": "running",
            "result_file": str(result_path),
            "error": None,
        }
        audit_path.write_text(
            json.dumps(audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        print("공동구매 사전 조사 시작", flush=True)
        print("조사 제한: 최대 5분", flush=True)
        print("작업 폴더:", folder, flush=True)

        process = None
        error = None
        try:
            prompt = (SCRIPTS / "masbi_groupbuy_workflow.txt").read_text(
                encoding="utf-8"
            )
            prompt = render_prompt(prompt, result_path, previous_path)
            hermes = Path.home() / ".local/bin/hermes"
            if not hermes.is_file():
                raise RuntimeError("Hermes 실행 파일 없음")

            with log_path.open("x", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [str(hermes), "-p", "masbi", "-z", prompt],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                return_code = process.wait(timeout=300)

            if return_code != 0:
                raise RuntimeError(f"Hermes 종료 코드: {return_code}")
            report = json.loads(result_path.read_text(encoding="utf-8"))
            if report.get("investigation_status") not in {"completed", "partial"}:
                raise RuntimeError("조사 오류 상태. 제한 사항 확인 필요")
            if not isinstance(report.get("offers"), list):
                raise RuntimeError("후보 목록 형식 오류")

            queries = report.get("queries")
            pages = report.get("checked_pages")
            if (
                not isinstance(queries, list)
                or not queries
                or len(queries) > 6
                or not all(isinstance(q, str) and q.strip() for q in queries)
                or not isinstance(pages, list)
                or len(pages) > 12
            ):
                raise RuntimeError("조사 범위 기록 오류")

            for page in pages:
                if (
                    not isinstance(page, dict)
                    or type(page.get("content_confirmed")) is not bool
                ):
                    raise RuntimeError("페이지 본문 확인 기록 누락")

            updated = subprocess.run(
                [
                    sys.executable, str(SCRIPTS / "groupbuy_priority.py"),
                    "--input", str(result_path),
                ],
                capture_output=True, text=True, timeout=60,
            )
            print(updated.stdout, end="", flush=True)
            if updated.returncode != 0:
                raise RuntimeError("우선 목록 생성 실패")

            plan = json.loads(LATEST.read_text(encoding="utf-8"))
            if plan.get("excluded_ongoing_candidates"):
                print("일부 진행 중 후보는 조건 미충족으로 제외했습니다.")

        except subprocess.TimeoutExpired:
            error = "실행 시간 제한 도달"
        except KeyboardInterrupt:
            error = "사용자가 중단함"
        except Exception as exc:
            error = str(exc)
        finally:
            stop_process(process)

        if error:
            empty["investigation_status"] = "error"
            empty["limitations"] = [error]
            write_latest(empty)
            print("공동구매 조사 확인 필요:", error)
            print("이번 우선 목록은 비워 두었습니다.")
        else:
            print("공동구매 사전 조사와 우선 목록 갱신 완료")

        audit["completed_at"] = now()
        audit["state"] = "needs_attention" if error else "completed"
        audit["error"] = error
        audit_path.write_text(
            json.dumps(audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print("실행 기록:", audit_path)
        print("조사 응답:", log_path)
        print("상품 수집·DB 변경·Slack 전송·게시: 수행하지 않음")
        if error:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
