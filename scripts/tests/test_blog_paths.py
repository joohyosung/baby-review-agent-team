"""Offline synthetic-only root portability regressions; no DB or publisher execution."""
import ast
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]

def helper_at(root):
    source = SOURCE / 'blog_paths.py'
    if not source.exists():
        raise AssertionError('common source-anchored root helper is missing')
    module = types.ModuleType('blog_paths')
    module.__file__ = str(root / 'scripts/blog_paths.py')
    exec(compile(source.read_text(), str(source), 'exec'), module.__dict__)
    return module

def roots_at(filename, root):
    tree = ast.parse((SOURCE / filename).read_text())
    names = {'BASE', 'ROOT', 'CONFIG', 'RUNNER', 'COLLECTOR', 'RUNNER_PATH'}
    nodes = [n for n in tree.body if isinstance(n, ast.Assign) and
             any(isinstance(t, ast.Name) and t.id in names for t in n.targets)]
    env = {'Path': Path, '__file__': str(root / 'scripts' / filename),
           'project_root': helper_at(root).project_root}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), env)
    return {k: v for k, v in env.items() if k in names}

class RootTests(unittest.TestCase):
    def test_groupbuy_prompt_paths_follow_trusted_source_root(self):
        template = (SOURCE / 'masbi_groupbuy_workflow.txt').read_text()
        tree = ast.parse((SOURCE / 'run_groupbuy_preflight.py').read_text())
        renderer = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'render_prompt'), None)
        legacy = (SOURCE.parent / 'scripts/masbi_groupbuy_workflow.txt').read_text()
        expected_current = legacy.replace('__PROJECT_ROOT__', str(SOURCE.parent))
        with tempfile.TemporaryDirectory() as td:
            for root in (Path(td).resolve() / 'new-project', SOURCE.parent):
                result = root / 'products/priority/runs/test/result.json'
                previous = result.with_name('previous-priority.json')
                env = {'project_root': helper_at(root).project_root, 'str': str}
                self.assertIsNotNone(renderer)
                self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'render_prompt' for n in ast.walk(tree)))
                exec(compile(ast.Module(body=[renderer], type_ignores=[]), '<renderer>', 'exec'), env)
                prompt = env['render_prompt'](template, result, previous)
                historical = '/data/blog-automation/link-requests/old/evidence.json'
                self.assertTrue(env['render_prompt'](template + historical, result, previous).endswith(historical))
                for suffix in ('policies/groupbuy-priority.md', 'products/raw/danawa/products.json', 'scripts/categories.json'):
                    self.assertIn(str(root / suffix), prompt)
                self.assertIn(str(result), prompt)
                self.assertIn(str(previous), prompt)
                if root != SOURCE.parent:
                    self.assertNotIn('/data/blog-automation', prompt)
                else:
                    self.assertEqual(prompt, expected_current.replace('__RESULT_FILE__', str(result)).replace('__PREVIOUS_FILE__', str(previous)))

    def test_active_launchers_have_no_fixed_install_path(self):
        for filename in ('run_naver_request.py', 'hyosbi_product_collection.py', 'test_blog_request.py', 'run_masbi.sh'):
            with self.subTest(file=filename):
                self.assertNotIn('/data/blog-automation', (SOURCE / filename).read_text())

    def test_current_exact_and_alternate_bindings(self):
        current = SOURCE.parent
        with tempfile.TemporaryDirectory() as td:
            alternate = Path(td).resolve() / 'new-project'
            for name in ('run_naver_link_request.py', 'blog_request_status.py',
                         'blog_tistory.py', 'naver_redirect_approval.py',
                         'naver_collection_contract.py', 'run_blog_request.py',
                         'rinsbi_publish.py', 'reconcile_blog_publication.py',
                         'groupbuy_priority.py', 'masbi_catalogue.py',
                         'run_groupbuy_preflight.py', 'run_naver_request.py',
                         'transition_masbi_db.py', 'test_blog_request.py'):
                old = roots_at(name, current)
                new = roots_at(name, alternate)
                for key, value in old.items():
                    with self.subTest(file=name, key=key):
                        self.assertTrue(value.is_relative_to(current))
                        self.assertEqual(new[key], alternate / value.relative_to(current))
    def test_no_cwd_env_or_request_override(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / 'new-project'
            helper = helper_at(root)
            with patch.dict(os.environ, {'BLOG_ROOT': '/evil', 'BLOG_AUTOMATION_ROOT': '/evil'}):
                self.assertEqual(helper.project_root(), root)
                with self.assertRaises(TypeError): helper.project_root({'root': '/evil'})
                old = Path.cwd()
                try:
                    os.chdir(td)
                    self.assertEqual(helper.project_root(), root)
                finally: os.chdir(old)
    def test_noncanonical_source_aliases_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            helper = helper_at(root)
            helper.__file__ = str(root / 'x/../scripts/blog_paths.py')
            with self.assertRaises(ValueError): helper.project_root()
            real = root / 'real'; real.mkdir()
            (root / 'alias').symlink_to(real, target_is_directory=True)
            helper.__file__ = str(root / 'alias/scripts/blog_paths.py')
            with self.assertRaises(ValueError): helper.project_root()
    def test_relocated_approval_hash_and_history_boundaries(self):
        import run_naver_link_request as runner
        source = (SOURCE / 'naver_redirect_approval.py').read_text()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve(); folder = root / 'link-requests/test'
            folder.mkdir(parents=True)
            request = {'request_id': 'test', 'product_info_url': 'https://brand.naver.com/test/products/123'}
            raw = json.dumps(request).encode()
            for name in ('input.json', 'link-request.json'): (folder / name).write_bytes(raw)
            approval = types.ModuleType('synthetic_approval')
            with patch.dict(sys.modules, {'blog_paths': helper_at(root)}):
                exec(compile(source, 'naver_redirect_approval.py', 'exec'), approval.__dict__)
            data = dict(schema_version=1, request_id='test', input_sha256=hashlib.sha256(raw).hexdigest(),
                        target_attempt='next', reply_verbatim='approved synthetic fixture', scope=approval.SCOPE,
                        source_urls=[request['product_info_url']], diagnosis='synthetic',
                        prior_artifact_sha256=runner.prior_evidence(folder, 'next'))
            path = folder / 'mobile-desktop-redirect-approval.json'
            path.write_text(json.dumps(data)); original = path.read_bytes()
            ref = {'path': str(path), 'sha256': hashlib.sha256(original).hexdigest()}
            self.assertEqual(approval.load(ref, target_attempt='next'), data)
            self.assertEqual(path.read_bytes(), original)
            with self.assertRaises(ValueError): approval.load(ref, target_attempt='wrong')
            with self.assertRaises(ValueError): approval.load(dict(ref, sha256='0'*64))
            with self.assertRaises(ValueError): approval.load(dict(ref, path='/data/blog-automation/link-requests/test/mobile-desktop-redirect-approval.json'))
            alias = root / 'alias'; alias.symlink_to(folder, target_is_directory=True)
            with self.assertRaises(ValueError): approval.load(dict(ref, path=str(alias / path.name)))
            (folder / 'input.json').write_text('{}')
            with self.assertRaises(ValueError): approval.load(ref)

if __name__ == '__main__': unittest.main()
