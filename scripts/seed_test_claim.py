#!/usr/bin/env python3
"""
Seed a test claim for policy RUW-26-000002
Run from /opt/riskuw/backend directory
"""
import sys
import os
sys.path.insert(0, '/opt/riskuw/backend')

from database import get_conn, release_conn
import uuid
from datetime import datetime, date

def seed_claim():
    tenant_id = "00000000-0000-0000-0000-000000000001"  # demo tenant
    policy_number = "RUW-26-000002"
    
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    
    try:
        # Get policy_id
        cur.execute("SELECT id FROM policy WHERE tenant_id=%s AND policy_number=%s", (tenant_id, policy_number))
        policy_row = cur.fetchone()
        if not policy_row:
            print(f"Policy {policy_number} not found for tenant {tenant_id}")
            return
        
        policy_id = str(policy_row['id'])
        print(f"Found policy: {policy_id}")
        
        # Create a claim_id
        claim_id = str(uuid.uuid4())
        print(f"Creating claim: {claim_id}")
        
        # Insert claim document
        doc_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_documents (
                tenant_id, claim_id, policy_id,
                document_type, document_subtype, original_filename,
                mime_type, file_size_bytes,
                storage_bucket, storage_key, storage_region,
                received_from, uploaded_by,
                sensitivity_level, allowed_roles,
                processing_status
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) RETURNING id
        """, (
            tenant_id, claim_id, policy_id,
            'MEDICAL_REPORT', 'DISCHARGE_SUMMARY', 'discharge_summary.pdf',
            'application/pdf', 245760,
            'riskuw-claims', f'claims/{claim_id}/discharge_summary.pdf', 'us-east-1',
            'HOSPITAL_ABC', 'test_user',
            'RESTRICTED', ['claims_user', 'claims_supervisor', 'medical_reviewer', 'underwriter'],
            'PROCESSED'
        ))
        doc_id = str(cur.fetchone()['id'])
        print(f"Created document: {doc_id}")
        
        # Insert claim evidence
        ev_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_evidence (
                tenant_id, claim_id, document_id,
                fact_type, fact_subtype, fact_value, fact_display,
                page_number, section_reference, excerpt_text,
                extraction_method, extraction_model, confidence_score,
                is_verified, document_date, date_confidence,
                sensitivity_level, created_by
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) RETURNING id
        """, (
            tenant_id, claim_id, doc_id,
            'DIAGNOSIS', 'PRIMARY', 
            '{"icd10": "I21.9", "description": "Acute myocardial infarction, unspecified"}',
            'Acute MI (I21.9)',
            1, 'Discharge Diagnosis', 'Primary diagnosis: Acute myocardial infarction',
            'AI_EXTRACTION', 'claude-3-sonnet', 0.95,
            True, date(2024, 3, 15), 'EXPLICIT',
            'RESTRICTED', 'test_user'
        ))
        ev_id = str(cur.fetchone()['id'])
        print(f"Created evidence: {ev_id}")
        
        # Insert another evidence - treatment
        ev_id2 = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_evidence (
                tenant_id, claim_id, document_id,
                fact_type, fact_subtype, fact_value, fact_display,
                page_number, section_reference, excerpt_text,
                extraction_method, extraction_model, confidence_score,
                is_verified, document_date, date_confidence,
                sensitivity_level, created_by
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) RETURNING id
        """, (
            tenant_id, claim_id, doc_id,
            'TREATMENT', 'PROCEDURE',
            '{"procedure": "PCI", "date": "2024-03-15", "vessels": ["LAD"]}',
            'Percutaneous Coronary Intervention (LAD)',
            2, 'Procedures', 'Emergency PCI performed on LAD',
            'AI_EXTRACTION', 'claude-3-sonnet', 0.92,
            True, date(2024, 3, 15), 'EXPLICIT',
            'RESTRICTED', 'test_user'
        ))
        ev_id2 = str(cur.fetchone()['id'])
        print(f"Created evidence: {ev_id2}")
        
        # Insert second document - lab report
        doc_id2 = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_documents (
                tenant_id, claim_id, policy_id,
                document_type, document_subtype, original_filename,
                mime_type, file_size_bytes,
                storage_bucket, storage_key, storage_region,
                received_from, uploaded_by,
                sensitivity_level, allowed_roles,
                processing_status
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) RETURNING id
        """, (
            tenant_id, claim_id, policy_id,
            'LAB_REPORT', 'CARDIAC_ENZYMES', 'troponin_report.pdf',
            'application/pdf', 156800,
            'riskuw-claims', f'claims/{claim_id}/troponin_report.pdf', 'us-east-1',
            'LAB_XYZ', 'test_user',
            'RESTRICTED', ['claims_user', 'claims_supervisor', 'medical_reviewer', 'underwriter'],
            'PROCESSED'
        ))
        doc_id2 = str(cur.fetchone()['id'])
        print(f"Created document: {doc_id2}")
        
        # Insert lab evidence
        ev_id3 = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_evidence (
                tenant_id, claim_id, document_id,
                fact_type, fact_subtype, fact_value, fact_display,
                page_number, section_reference, excerpt_text,
                extraction_method, extraction_model, confidence_score,
                is_verified, document_date, date_confidence,
                sensitivity_level, created_by
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) RETURNING id
        """, (
            tenant_id, claim_id, doc_id2,
            'LAB_RESULT', 'TROPONIN',
            '{"troponin_i": 12.5, "unit": "ng/mL", "ref_range": "<0.04", "interpretation": "markedly_elevated"}',
            'Troponin I: 12.5 ng/mL (ref <0.04)',
            1, 'Cardiac Enzymes', 'Troponin I markedly elevated at 12.5 ng/mL',
            'AI_EXTRACTION', 'claude-3-sonnet', 0.98,
            True, date(2024, 3, 15), 'EXPLICIT',
            'RESTRICTED', 'test_user'
        ))
        ev_id3 = str(cur.fetchone()['id'])
        print(f"Created evidence: {ev_id3}")
        
        conn.commit()
        print(f"\n✅ Successfully seeded claim {claim_id} for policy {policy_number}")
        print(f"   - 2 documents, 3 evidence items")
        print(f"\nNow search for policy {policy_number} in Claims Workspace!")
        
    except Exception as e:
        conn.rollback()
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        cur.close()
        release(conn)

if __name__ == '__main__':
    seed_claim()
