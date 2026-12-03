"""Confidential OIDC code flow; identities never carry application permissions."""
from urllib.parse import urlparse

import httpx
from authlib.integrations.httpx_client import OAuth2Client
from authlib.oidc.core import CodeIDToken
from joserfc import jwt
from joserfc.jwk import KeySet
from joserfc.jws import JWSRegistry


def _url(value):
    parsed = urlparse(value)
    if (parsed.scheme != 'https' and not (
            parsed.scheme == 'http' and parsed.hostname in {'localhost', '127.0.0.1', '::1'})):
        raise ValueError('OIDC requires HTTPS, except on loopback for development.')
    if not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError('Invalid OIDC URL.')
    return value


def discovery():
    from app.auth import oidc_issuer, oidc_redirect_uri
    issuer = _url(oidc_issuer())
    _url(oidc_redirect_uri())
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        response = client.get(issuer + '/.well-known/openid-configuration')
        response.raise_for_status()
        document = response.json()
    if document.get('issuer') != issuer:
        raise ValueError('OIDC issuer mismatch.')
    for field in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
        _url(document[field])
    return document


def authorization_url(state, nonce, verifier):
    from app.auth import oidc_client_id, oidc_redirect_uri, oidc_scopes
    metadata = discovery()
    with OAuth2Client(oidc_client_id(), redirect_uri=oidc_redirect_uri(), scope=oidc_scopes(),
                      code_challenge_method='S256') as client:
        url, _ = client.create_authorization_url(metadata['authorization_endpoint'],
            state=state, nonce=nonce, code_verifier=verifier)
    return url


def identity_from_code(code, nonce, verifier):
    from app.auth import oidc_client_id, oidc_client_secret, oidc_redirect_uri, oidc_issuer
    if not nonce or not verifier:
        raise ValueError('Missing OIDC login transaction.')
    metadata = discovery()
    with OAuth2Client(oidc_client_id(), oidc_client_secret(), redirect_uri=oidc_redirect_uri(),
                      token_endpoint_auth_method='client_secret_basic', timeout=10,
                      follow_redirects=False) as client:
        token = client.fetch_token(metadata['token_endpoint'], grant_type='authorization_code',
                                  code=code, code_verifier=verifier)
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        response = client.get(metadata['jwks_uri'])
        response.raise_for_status()
        keys = response.json()
    return validate_identity(token, keys, oidc_issuer(), oidc_client_id(), nonce)


def validate_identity(token, keys, issuer, client_id, nonce):
    """Use Authlib's OIDC claims validation after verifying an asymmetric JWT."""
    decoded = jwt.decode(token['id_token'], KeySet.import_key_set(keys),
        registry=JWSRegistry(algorithms=['RS256', 'RS384', 'RS512', 'ES256', 'ES384',
                                        'ES512', 'PS256', 'PS384', 'PS512', 'EdDSA']))
    claims = CodeIDToken(decoded.claims, decoded.header,
        {'iss': {'essential': True, 'value': issuer},
         'aud': {'essential': True, 'value': client_id}},
        {'nonce': nonce, 'client_id': client_id, 'access_token': token.get('access_token')})
    claims.validate(leeway=30)
    if not isinstance(claims.get('sub'), str) or not claims['sub'].strip():
        raise ValueError('Missing OIDC subject.')
    return dict(claims)
