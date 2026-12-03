"""OIDC trust boundary: signed identities, not provider roles or email matching."""
import time

import pytest
from joserfc import jwt
from joserfc.jwk import RSAKey

from app import auth, oidc
from bff_test_helpers import isolate_auth_store, make_request


@pytest.fixture
def signed_identity():
    key = RSAKey.generate_key(2048)
    key.ensure_kid()
    claims = dict(iss='https://identity.test/realms/research', sub='subject-1',
                  aud='cohortome', nonce='expected', iat=int(time.time()), exp=int(time.time())+300)
    def issue(**changes):
        return {'id_token': jwt.encode({'alg': 'RS256', 'kid': key.kid}, {**claims, **changes}, key)}
    return issue, {'keys': [key.as_dict(private=False)]}


def test_verified_identity(signed_identity):
    issue, keys = signed_identity
    result = oidc.validate_identity(issue(), keys, 'https://identity.test/realms/research', 'cohortome', 'expected')
    assert result['sub'] == 'subject-1'


@pytest.mark.parametrize('changes', [
    {'iss': 'https://other.test'}, {'aud': 'other-app'}, {'nonce': 'wrong'},
    {'nonce': None}, {'exp': 1}, {'iat': int(time.time())+3600},
    {'sub': ''}, {'azp': 'other-app'},
])
def test_rejects_invalid_claims(signed_identity, changes):
    issue, keys = signed_identity
    with pytest.raises(Exception):
        oidc.validate_identity(issue(**changes), keys, 'https://identity.test/realms/research', 'cohortome', 'expected')


def test_rejects_wrong_signature(signed_identity):
    issue, _ = signed_identity
    wrong = RSAKey.generate_key(2048)
    wrong.ensure_kid()
    with pytest.raises(Exception):
        oidc.validate_identity(issue(), {'keys':[wrong.as_dict(private=False)]},
                               'https://identity.test/realms/research', 'cohortome', 'expected')


def test_identity_link_and_current_permissions(monkeypatch, tmp_path):
    isolate_auth_store(monkeypatch, tmp_path)
    monkeypatch.setenv('COHORTOME_AUTH_MODE', 'oidc')
    monkeypatch.setenv('COHORTOME_OIDC_ISSUER', 'https://identity.test/realms/research')
    monkeypatch.setenv('COHORTOME_OIDC_CLIENT_ID', 'cohortome')
    auth.create_local_user(username='researcher', password='', auth_source='oidc', email='same@example.test')
    claims = dict(iss=auth.oidc_issuer(), sub='subject-1', email='same@example.test', email_verified=True)
    assert auth.find_oidc_user(claims) is None
    auth.update_local_user('researcher', external_issuer=claims['iss'], external_subject=claims['sub'])
    assert auth.find_oidc_user(claims)['username'] == 'researcher'
    assert auth.find_oidc_user({**claims, 'iss':'https://other.test'}) is None
    auth.create_local_user(username='other', password='', auth_source='oidc')
    with pytest.raises(ValueError, match='already linked'):
        auth.update_local_user('other', external_issuer=claims['iss'], external_subject=claims['sub'])
    with pytest.raises(ValueError, match='both'):
        auth.update_local_user('other', external_subject='orphan')
    request = make_request()
    request.session.update(username='researcher', role='admin', groups=['admin'], login_method='oidc',
        oidc_issuer=claims['iss'], oidc_subject=claims['sub'], oidc_client_id='cohortome', auth_expires_at=time.time()+300)
    assert auth.session_user(request)['role'] == 'user'
    assert auth.session_user(request)['groups'] == []
    request.session['auth_expires_at'] = 1
    assert auth.session_user(request) is None


@pytest.mark.parametrize('url', ['http://identity.test', 'https://user:password@identity.test', 'file:///tmp/keys'])
def test_unsafe_provider_urls(url):
    with pytest.raises(ValueError):
        oidc._url(url)


@pytest.mark.parametrize('change', [
    {'oidc_state': 'different'}, {'oidc_started': 1},
    {'oidc_login_issuer': 'https://other.test'}, {'oidc_login_client': 'other'},
])
def test_callback_rejects_stale_or_mismatched_transaction(monkeypatch, change):
    from app.routes import oidc_callback
    from fastapi import HTTPException
    monkeypatch.setenv('COHORTOME_AUTH_MODE', 'oidc')
    monkeypatch.setenv('COHORTOME_OIDC_ISSUER', 'https://identity.test')
    monkeypatch.setenv('COHORTOME_OIDC_CLIENT_ID', 'cohortome')
    request = make_request()
    request.session.update(oidc_state='expected', oidc_started=time.time(),
                           oidc_login_issuer='https://identity.test', oidc_login_client='cohortome')
    request.session.update(change)
    with pytest.raises(HTTPException) as error:
        oidc_callback(request, code='unused', state='expected')
    assert error.value.status_code == 400
    assert not request.session


def test_disabled_identity_loses_existing_session(monkeypatch, tmp_path):
    isolate_auth_store(monkeypatch, tmp_path)
    monkeypatch.setenv('COHORTOME_AUTH_MODE', 'local')
    auth.create_local_user(username='researcher', password='synthetic-password-only')
    request = make_request()
    request.session.update(username='researcher', login_method='local')
    assert auth.session_user(request)
    auth.update_local_user('researcher', enabled=False)
    assert auth.session_user(request) is None
