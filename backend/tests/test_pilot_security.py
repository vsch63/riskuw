"""Synthetic regressions using a disposable PostgreSQL cluster (Unix socket only).

No project .env, live database, Redis, external provider or applicant data is used.
Run: PYTHONPATH=backend pytest backend/tests/test_pilot_security.py
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import bcrypt
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt
import psycopg2
from psycopg2.extras import RealDictCursor
import pyotp
import pytest

import database
import deps
from routers import auth, workbench, queue, tenants, integrations, ocr_extract, system, audit, reinsurance

A = "00000000-0000-0000-0000-000000000001"
B = "00000000-0000-0000-0000-000000000002"
SECRET = "JBSWY3DPEHPK3PXP"  # synthetic TOTP seed, never used outside these tests


@pytest.fixture(scope="module")
def isolated_pg():
    bins = sorted(Path('/usr/lib/postgresql').glob('*/bin/initdb'))
    initdb = shutil.which('initdb') or (str(bins[-1]) if bins else None)
    if not initdb:
        pytest.skip('PostgreSQL initdb required for disposable integration tests')
    bindir = Path(initdb).parent
    with tempfile.TemporaryDirectory(prefix='ruw-pg-') as root:
        data = Path(root) / 'data'
        subprocess.run([initdb, '-D', str(data), '-A', 'trust', '-U', 'synthetic', '--no-locale', '-E', 'UTF8'],
                       check=True, capture_output=True)
        log = open(Path(root) / 'postgres.log', 'w')
        process = subprocess.Popen([str(bindir / 'postgres'), '-D', str(data), '-h', '', '-k', root,
                                    '-F', '-c', 'unix_socket_permissions=0700'], stdout=log, stderr=log)
        dsn = f'host={root} user=synthetic dbname=postgres'
        try:
            for _ in range(100):
                try:
                    conn = psycopg2.connect(dsn)
                    conn.close()
                    break
                except psycopg2.OperationalError:
                    if process.poll() is not None:
                        pytest.fail('Disposable PostgreSQL failed to start')
                    time.sleep(.05)
            else:
                pytest.fail('Disposable PostgreSQL startup timed out')
            yield dsn
        finally:
            process.terminate()
            process.wait(timeout=15)
            log.close()


@pytest.fixture
def security_db(isolated_pg, monkeypatch):
    conn = psycopg2.connect(isolated_pg, cursor_factory=RealDictCursor)
    with conn.cursor() as cur:
        cur.execute('DROP SCHEMA public CASCADE; CREATE SCHEMA public')
        cur.execute('''
            CREATE TABLE tenant (id uuid PRIMARY KEY, status text, api_enabled boolean DEFAULT true,
                tenant_name text);
            CREATE TABLE uw_user (username text PRIMARY KEY, tenant_id uuid REFERENCES tenant(id),
                role text, version bigint DEFAULT 1, is_active boolean DEFAULT true,
                is_deleted boolean DEFAULT false, hashed_password text, email text, full_name text,
                must_change_password boolean DEFAULT false, last_login_at timestamptz,
                updated_at timestamptz, updated_by text);
            CREATE TABLE login_attempts (username text PRIMARY KEY, failed_count int DEFAULT 0,
                locked_until timestamptz, updated_at timestamptz, last_failed_at timestamptz);
            CREATE TABLE mfa_config (username text PRIMARY KEY, totp_secret text,
                is_enabled boolean DEFAULT false, is_verified boolean DEFAULT false,
                enabled_at timestamptz, last_used_at timestamptz, created_at timestamptz DEFAULT now());
            CREATE TABLE audit_trail (id serial, event_category text, event_type text,
                actor_username text, entity_type text, entity_id text, after_state jsonb,
                actor_ip text, tenant_id uuid, source text, event_id uuid DEFAULT gen_random_uuid(),
                occurred_at timestamptz DEFAULT now(), actor_role text, entity_ref text,
                before_state jsonb, event_metadata jsonb, outcome text DEFAULT 'SUCCESS', failure_reason text);
            CREATE TABLE policy_admin_queue (id int PRIMARY KEY, tenant_id uuid, status text,
                outcome text, applicant_ref text);
            CREATE TABLE case_notes (id serial, case_ref_id int, author text, note text,
                created_at timestamptz DEFAULT now());
            CREATE TABLE case_requirements (id serial, case_ref_id int, status text,
                notes text, received_at timestamptz, requirement_type text, description text,
                requested_by text, requested_at timestamptz);
            CREATE TABLE uw_case (id uuid PRIMARY KEY, application_id uuid, tenant_id uuid);
            CREATE TABLE ri_cession (id serial, case_id text, notes text);
            CREATE TABLE ri_reinsurer (id serial, tenant_id uuid, treaty_code text);
            CREATE TABLE integration_requests (id serial, tenant_id uuid, request_ref text,
                requested_by text, status text);
            CREATE TABLE integration_results (id serial, request_id int, provider_code text,
                integration_type text, applicant_ref text, case_ref_id int, kyc_verified boolean,
                kyc_name text, kyc_dob text, kyc_pan text, kyc_aadhaar_masked text, kyc_address text,
                credit_score int, credit_bureau text, credit_report_ref text, credit_flags jsonb,
                lab_order_ref text, lab_tests jsonb, lab_report_url text, aml_status text, aml_flags jsonb,
                confidence_score numeric, notes text, verified_at timestamptz DEFAULT now(), expires_at timestamptz);
            CREATE TABLE integration_config (id serial, tenant_id uuid, is_enabled boolean,
                integration_type text, provider_name text);
            CREATE TABLE api_keys (id serial, key_hash text, tenant_id uuid, environment text,
                is_active boolean, expires_at timestamptz, last_used_at timestamptz,
                last_used_ip text, request_count int DEFAULT 0);
            CREATE TABLE api_usage_daily (tenant_id uuid, api_key_id int, usage_date date,
                endpoint text, request_count int, UNIQUE(tenant_id,api_key_id,usage_date,endpoint));
        ''')
        cur.execute('INSERT INTO tenant(id,status) VALUES (%s,\'ACTIVE\'),(%s,\'ACTIVE\')', (A, B))
        password = bcrypt.hashpw(b'Synthetic123!', bcrypt.gensalt(rounds=4)).decode()
        for username, role, tenant in [('alice','underwriter',A), ('bob','underwriter',B),
                                        ('admin-a','admin',A), ('root','super_admin',A),
                                        ('viewer-a','viewer',A)]:
            cur.execute('INSERT INTO uw_user(username,role,tenant_id,hashed_password,email) VALUES (%s,%s,%s,%s,%s)',
                        (username, role, tenant, password, username+'@example.invalid'))
        cur.execute("INSERT INTO policy_admin_queue VALUES (1,%s,'UNPROCESSED','REFERRED','SAME-REF'),(2,%s,'UNPROCESSED','REFERRED','SAME-REF')", (A,B))
        cur.execute("INSERT INTO case_notes(case_ref_id,author,note) VALUES (2,'bob','Private synthetic note')")
        cur.execute("INSERT INTO case_requirements(id,case_ref_id,status) VALUES (1,2,'REQUESTED')")
    conn.commit()
    def connect(request=None, use_request_conn=True):
        return psycopg2.connect(isolated_pg, cursor_factory=RealDictCursor)
    monkeypatch.setattr(database, 'get_conn', connect)
    monkeypatch.setattr(database, 'release_conn', lambda c, r=None: c.close())
    # Routers with module-level imports hold their own connection aliases.
    for module in [workbench, integrations]:
        monkeypatch.setattr(module, 'get_conn', connect)
        monkeypatch.setattr(module, 'release_conn', lambda c, r=None: c.close())
    yield conn
    conn.close()


@pytest.fixture
def security_client(security_db):
    app = FastAPI()
    for router in [auth.router, workbench.router, queue.router, tenants.router, integrations.router,
                   ocr_extract.router, system.router, audit.router, reinsurance.router]:
        app.include_router(router)
    @app.get('/protected')
    def protected(user: deps.CurrentUser):
        return {'username': user.username, 'role': user.role}
    from api_key_auth import FlexibleAuth
    @app.get('/flexible')
    def flexible(user: FlexibleAuth):
        return {'username': user.username}
    with TestClient(app) as client:
        yield client


def headers(username='alice', kind='access'):
    return {'Authorization': 'Bearer '+auth._make_token(username, 'ignored', None, token_kind=kind)}


def sql(conn, query, params=()):
    with conn.cursor() as cur:
        cur.execute(query, params or None)
    conn.commit()


def test_mfa_challenge_rejected_by_normal_and_flexible_auth(security_client):
    for path in ['/protected', '/flexible', '/underwriting/extract-document']:
        method = 'post' if 'extract' in path else 'get'
        assert getattr(security_client, method)(path, headers=headers(kind='mfa_challenge')).status_code == 401
    assert security_client.get('/protected', headers=headers()).status_code == 200


def test_purposeless_legacy_token_rejected(security_client):
    import time
    legacy = jwt.encode({'sub':'alice', 'role':'underwriter', 'tenant_id':A, 'exp':time.time()+60}, deps.SECRET_KEY)
    assert security_client.get('/protected', headers={'Authorization':'Bearer '+legacy}).status_code == 401


@pytest.mark.parametrize('change,expected', [
    ('UPDATE uw_user SET is_active=false WHERE username=\'alice\'',401),
    ('UPDATE uw_user SET is_deleted=true WHERE username=\'alice\'',401),
    ('UPDATE uw_user SET version=version+1 WHERE username=\'alice\'',401),
    ('UPDATE uw_user SET role=\'viewer\' WHERE username=\'alice\'',401),
    (f"UPDATE tenant SET status='SUSPENDED' WHERE id='{A}'",403),
])
def test_existing_session_rechecks_state(security_db, security_client, change, expected):
    h = headers()
    sql(security_db, change)
    for path in ['/protected','/flexible']:
        assert security_client.get(path, headers=h).status_code == expected


def test_enrolled_mfa_cannot_be_replaced_with_password_only_challenge(security_db, security_client):
    sql(security_db, 'INSERT INTO mfa_config VALUES (%s,%s,true,true,NULL,NULL,now())', ('alice',SECRET))
    challenge = headers(kind='mfa_challenge')['Authorization'][7:]
    response = security_client.post('/auth/mfa/setup', json={'username':'alice','session_token':challenge})
    assert response.status_code == 409
    with security_db.cursor() as cur:
        cur.execute("SELECT totp_secret,is_enabled FROM mfa_config WHERE username='alice'")
        assert dict(cur.fetchone()) == {'totp_secret':SECRET,'is_enabled':True}
    assert security_client.get('/auth/mfa/setup/alice', headers=headers()).status_code == 409
    assert security_client.get('/auth/mfa/setup/bob', headers=headers('admin-a')).status_code == 403


def test_email_login_resolves_mfa_for_canonical_username(security_db, security_client):
    sql(security_db, 'INSERT INTO mfa_config VALUES (%s,%s,true,true,NULL,NULL,now())', ('alice',SECRET))
    r = security_client.post('/auth/login', json={'username':'alice@example.invalid','password':'Synthetic123!'})
    assert r.status_code == 200
    assert r.json()['mfa_required'] is True
    assert r.json()['username'] == 'alice'
    assert r.json()['access_token'] == ''
    full = security_client.post('/auth/verify-mfa', json={'username':'alice',
        'session_token':r.json()['mfa_session_token'], 'totp_code':pyotp.TOTP(SECRET).now()})
    assert full.status_code == 200
    assert security_client.get('/protected', headers={'Authorization':'Bearer '+full.json()['access_token']}).status_code == 200


def test_tenant_admin_cannot_escalate_or_change_foreign_user(security_client):
    h = headers('admin-a')
    for username, role in [('alice','admin'),('alice','super_admin'),('bob','viewer'),('root','viewer')]:
        assert security_client.post(f'/auth/users/{username}/change-role',headers=h,json={'role':role}).status_code == 403
    assert security_client.patch('/auth/users/bob',headers=h,json={'full_name':'intrusion'}).status_code == 403
    assert security_client.get('/auth/users/bob',headers=h).status_code == 404


@pytest.mark.parametrize('method,path,body', [
    ('get','/workbench/cases/2/notes',None),
    ('post','/workbench/cases/2/notes',{'note':'intrusion'}),
    ('post','/workbench/cases/2/assign',{'assigned_to':'alice'}),
    ('post','/workbench/cases/2/status',{'workbench_status':'IN_PROGRESS'}),
    ('post','/workbench/cases/2/requirements',{'requirement_type':'APS','description':'test'}),
    ('patch','/workbench/requirements/1',{'status':'RECEIVED'}),
    ('post','/workbench/cases/2/decision',{'final_outcome':'APPROVED','final_reason':'test'}),
])
def test_foreign_workbench_records_are_not_accessible(security_db, security_client,method,path,body):
    r = security_client.request(method,path,headers=headers(),json=body)
    assert r.status_code == 404, r.text
    with security_db.cursor() as cur:
        cur.execute('SELECT status FROM case_requirements WHERE id=1')
        assert cur.fetchone()['status'] == 'REQUESTED'
        cur.execute('SELECT count(*) FROM case_notes')
        assert cur.fetchone()['count'] == 1


def test_underwriter_list_scoped_to_tenant(security_client):
    for path in ['/workbench/underwriters','/queue/underwriters']:
        r=security_client.get(path,headers=headers())
        assert r.status_code == 200
        assert 'alice' in [u['username'] for u in r.json()]
        assert 'bob' not in [u['username'] for u in r.json()]


def test_viewer_cannot_mutate_workbench(security_client):
    r = security_client.post('/workbench/cases/1/notes', headers=headers('viewer-a'),json={'note':'no'})
    assert r.status_code == 403


@pytest.mark.parametrize('state,environment,expected', [('ACTIVE','live',200),('SUSPENDED','live',403),('ACTIVE','sandbox',403)])
def test_api_key_tenant_and_environment(security_db,security_client,state,environment,expected):
    from api_key_auth import generate_key
    key,digest,_ = generate_key(environment)
    sql(security_db, 'INSERT INTO api_keys(key_hash,tenant_id,environment,is_active) VALUES (%s,%s,%s,true)',(digest,A,environment))
    sql(security_db, 'UPDATE tenant SET status=%s WHERE id=%s',(state,A))
    r=security_client.get('/flexible',headers={'X-API-Key':key})
    assert r.status_code == expected


def test_enrollment_revokes_old_session_and_issues_completed_access(security_client):
    old=headers()
    challenge=headers(kind='mfa_challenge')['Authorization'][7:]
    setup=security_client.post('/auth/mfa/setup',json={'username':'alice','session_token':challenge})
    assert setup.status_code == 200,setup.text
    verified=security_client.post('/auth/mfa/verify-setup',json={
        'username':'alice','session_token':challenge,'totp_code':pyotp.TOTP(setup.json()['secret']).now()})
    assert verified.status_code == 200,verified.text
    new={'Authorization':'Bearer '+verified.json()['access_token']}
    assert security_client.get('/protected',headers=new).status_code == 200
    assert security_client.get('/protected',headers=old).status_code == 401
    assert security_client.post('/auth/mfa/setup',json={'username':'alice','session_token':challenge}).status_code == 401


def test_password_reset_revokes_existing_access(security_client):
    old=headers()
    r=security_client.post('/auth/users/alice/reset-password',headers=headers('admin-a'),json={'new_password':'NewSynthetic123!','actor_username':'untrusted-client-claim'})
    assert r.status_code == 200,r.text
    assert security_client.get('/protected',headers=old).status_code == 401
