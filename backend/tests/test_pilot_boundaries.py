"""Additional route-level negative and positive tenant tests on synthetic PostgreSQL."""
from pathlib import Path
import pytest

from .test_pilot_security import (
    A, B, headers, sql, isolated_pg, security_db, security_client,
)


@pytest.mark.parametrize('path', [f'/tenants/{B}', f'/tenants/{B}/country-config', f'/tenants/{B}/audit'])
def test_foreign_tenant_details_denied(security_client, path):
    assert security_client.get(path,headers=headers('admin-a')).status_code == 404


@pytest.mark.parametrize('method,path,body', [
    ('get','/system/smtp',None), ('post','/system/smtp/test-connection',{}),
    ('post','/system/smtp/test',{'to_email':'synthetic@example.invalid'}),
    ('get','/system/output-interface',None), ('post','/system/output-interface/push',None),
    ('post','/system/output-interface/test',{}), ('get','/system/notification-log',None),
])
def test_tenant_admin_cannot_use_platform_delivery_settings(security_client,method,path,body):
    r=security_client.request(method,path,headers=headers('admin-a'),json=body)
    assert r.status_code == 403, r.text


def test_integration_records_with_same_applicant_stay_tenant_scoped(security_db,security_client):
    for tid, name in [(A,'Alice'),(B,'Bob')]:
        sql(security_db,'INSERT INTO integration_requests(tenant_id) VALUES (%s)',(tid,))
        sql(security_db,'''INSERT INTO integration_results(request_id,applicant_ref,integration_type,kyc_name,kyc_verified)
            SELECT id,'SAME-REF','IDENTITY',%s,true FROM integration_requests WHERE tenant_id=%s''',(name,tid))
    r=security_client.get('/integrations/results?applicant_ref=SAME-REF',headers=headers())
    assert r.status_code == 200,r.text
    assert [v['kyc_name'] for v in r.json()] == ['Alice']
    assert security_client.get('/integrations/summary/SAME-REF',headers=headers()).status_code == 200


def test_integration_cannot_attach_to_foreign_case(security_client):
    r=security_client.post('/integrations/verify',headers=headers(),json={
        'case_ref_id':2, 'applicant_ref':'SAME-REF','integration_type':'IDENTITY'})
    assert r.status_code == 404,r.text


def test_foreign_cession_patch_denied_and_not_changed(security_db,security_client):
    sql(security_db,"INSERT INTO ri_cession(case_id,notes) VALUES ('2','original')")
    r=security_client.patch('/reinsurance/cessions/1',headers=headers(),json={'status':'SUBMITTED','notes':'intrusion'})
    assert r.status_code == 404,r.text
    with security_db.cursor() as cur:
        cur.execute('SELECT notes FROM ri_cession WHERE id=1')
        assert cur.fetchone()['notes'] == 'original'


def test_queue_missing_or_foreign_case_does_not_return_success(security_client):
    for cid in ['2','999']:
        r=security_client.post('/queue/assign',headers=headers(),json={'case_id':cid,'assigned_to':'alice'})
        assert r.status_code == 404,r.text
        r=security_client.post('/queue/decide',headers=headers(),json={'case_id':cid,'outcome':'APPROVED','notes':'synthetic reason'})
        assert r.status_code == 404,r.text


def test_workbench_assignment_cannot_use_foreign_underwriter(security_client):
    r=security_client.post('/workbench/cases/1/assign',headers=headers(),json={'assigned_to':'bob'})
    assert r.status_code == 400,r.text


def test_audit_scope_all_does_not_bypass_tenant_admin(security_db,security_client):
    sql(security_db,"INSERT INTO audit_trail(tenant_id,event_type) VALUES (%s,'A'),(%s,'B')",(A,B))
    with security_db.cursor() as cur:
        cur.execute("SELECT event_id::text FROM audit_trail WHERE event_type='B'")
        event=cur.fetchone()['event_id']
    assert security_client.get(f'/audit/{event}?scope=all',headers=headers('admin-a')).status_code == 404
    assert security_client.get(f'/audit/{event}?scope=all',headers=headers('root')).status_code == 200


def test_audit_integrity_route_and_predecessor_validation(security_db,security_client):
    migration=Path(__file__).resolve().parents[2] / 'migrations/V051__audit_trail_integrity.sql'
    sql(security_db,migration.read_text())
    sql(security_db,"INSERT INTO audit_trail(event_type) VALUES ('synthetic-1'),('synthetic-2')")
    assert security_client.get('/audit/integrity',headers=headers('admin-a')).status_code == 403
    r=security_client.get('/audit/integrity',headers=headers('root'))
    assert r.status_code == 200,r.text
    assert r.json() == {'total':2,'valid':2,'invalid':0,'ok':True}
    # Simulate an attacker who rewrites a digest to match a forged predecessor.
    sql(security_db,'''ALTER TABLE audit_trail DISABLE TRIGGER trg_audit_trail_append_only;
        UPDATE audit_trail SET prev_hash='forged' WHERE id=2;
        UPDATE audit_trail a SET row_hash=public.riskuw_audit_hash(a.prev_hash,a) WHERE id=2;''')
    r=security_client.get('/audit/integrity',headers=headers('root'))
    assert r.json()['invalid'] == 1
    assert r.json()['ok'] is False


def test_export_uses_tenant_values_and_does_not_ack_delivery(security_db,security_client):
    import csv,io,json
    sql(security_db,'''CREATE TABLE system_config(config_key text,config_value text);
        ALTER TABLE policy_admin_queue ADD COLUMN applicant_name text,
        ADD COLUMN product_code text, ADD COLUMN risk_class text, ADD COLUMN face_amount numeric,
        ADD COLUMN approved_premium numeric, ADD COLUMN decision_date date,
        ADD COLUMN source text, ADD COLUMN created_at timestamptz DEFAULT now();''')
    sql(security_db,"UPDATE policy_admin_queue SET applicant_name='=1+2' WHERE id=1")
    # Malicious SQL identifiers in stored settings must never become SQL.
    sql(security_db,'INSERT INTO system_config VALUES (%s,%s)',('output_interface_config',json.dumps({
        'columns':json.dumps(['applicant_ref','applicant_name','(SELECT pg_sleep(30))']),
    })))
    r=security_client.post('/system/output-interface/extract',headers=headers('admin-a'),json={'file_format':'csv'})
    assert r.status_code == 200,r.text
    rows=list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 1
    assert rows[0]['applicant_ref'] == 'SAME-REF'
    assert rows[0]['applicant_name'] == "'=1+2"
    assert '(SELECT pg_sleep(30))' not in r.text
    with security_db.cursor() as cur:
        cur.execute('SELECT status FROM policy_admin_queue ORDER BY id')
        assert [r['status'] for r in cur.fetchall()] == ['UNPROCESSED','UNPROCESSED']
