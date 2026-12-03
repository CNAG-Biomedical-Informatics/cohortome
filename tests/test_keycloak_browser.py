"""Opt-in real Keycloak login. Start scripts/dev/docker-compose.keycloak.yml first."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx
import pytest


@pytest.mark.skipif(os.environ.get('COHORTOME_TEST_KEYCLOAK') != '1', reason='Explicit synthetic Keycloak rehearsal only')
def test_real_keycloak_enrollment_and_permissions(tmp_path):
    from playwright.sync_api import sync_playwright
    root = Path(__file__).resolve().parents[1]
    issuer = 'http://127.0.0.1:8186/realms/cohortome-test'
    origin = 'http://127.0.0.1:8016'
    # Refuse to use an existing server/profile on the test port.
    import socket
    with socket.socket() as check:
        check.bind(('127.0.0.1', 8016))
    env = {k:v for k,v in os.environ.items() if not k.startswith(('COHORTOME_', 'LM_STUDIO_'))}
    env.update(COHORTOME_RUNTIME_ROOT=str(tmp_path / 'runtime'), COHORTOME_AUTH_MODE='oidc',
        COHORTOME_SESSION_SECRET='synthetic-keycloak-browser-session-only',
        COHORTOME_OIDC_ISSUER=issuer, COHORTOME_OIDC_CLIENT_ID='cohortome',
        COHORTOME_OIDC_CLIENT_SECRET='synthetic-cohortome-test-only',
        COHORTOME_OIDC_REDIRECT_URI=origin+'/auth/oidc/callback',
        COHORTOME_OIDC_PROVIDER_NAME='Keycloak', COHORTOME_AUTH_LOCAL_FALLBACK='false',
        COHORTOME_LOCAL_USERS_JSON=json.dumps([dict(username='stable-researcher', auth_source='oidc',
            role='user', groups=['research'], external_issuer=issuer,
            external_subject='11111111-1111-4111-8111-111111111111')]),
        LM_STUDIO_ENABLED='false', PYTHONPATH=os.pathsep.join([str(root/'.deps'), str(root)]))
    with (tmp_path/'server.log').open('w') as log:
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8016'],
            cwd=root, env=env, stdout=log, stderr=log)
        try:
            for _ in range(100):
                assert process.poll() is None, 'Test server stopped; inspect temporary server.log'
                try:
                    if httpx.get(origin+'/auth/me').status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.2)
            else:
                pytest.fail('Test server did not start')
            with sync_playwright() as p:
                browser = p.chromium.launch()
                try:
                    for username, expected in [('synthetic-researcher', 303), ('synthetic-outsider', 403)]:
                        context = browser.new_context()
                        page = context.new_page()
                        page.goto(origin+'/auth/login')
                        page.locator('#username').fill(username)
                        page.locator('#password').fill('Synthetic-test-only-2026!')
                        with page.expect_response(lambda r:'/auth/oidc/callback?' in r.url) as callback:
                            page.locator('#kc-login').click()
                        assert callback.value.status == expected
                        page.wait_for_load_state('networkidle')
                        me = context.request.get(origin+'/auth/me').json()
                        if expected == 303:
                            assert me['authenticated']
                            assert me['user']['username'] == 'stable-researcher'
                            assert me['user']['groups'] == ['research']
                            assert me['user']['role'] == 'user'
                            assert context.request.get(origin+'/auth/users').status == 403
                            assert not me['local_login_enabled']
                            assert context.request.post(origin+'/auth/logout').status == 200
                            assert not context.request.get(origin+'/auth/me').json()['authenticated']
                        else:
                            assert not me['authenticated']
                        context.close()
                finally:
                    browser.close()
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
