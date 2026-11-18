"""Synthetic golden decision and premium boundaries; no real applications."""
import pytest
from services import uw_engine
# Import from both paths since uw_engine uses backend.services.premium_engine
from services.premium_engine import PremiumEngine
from backend.services.premium_engine import PremiumEngine as PremiumEngineBackend
from .test_pilot_security import A, B, isolated_pg, security_db, sql


def step(seq=1, op='+', value=100, **extra):
    return dict(seq_no=seq, operator=op, factor=1, parameter_type='USER_VALUE',
                user_value=value, description='synthetic', **extra)


@pytest.fixture
def premium(monkeypatch):
    engine=PremiumEngine(None,tenant_id=A)
    monkeypatch.setattr(engine,'_get_formula',lambda *a: {'id':'synthetic','formula_name':'Synthetic'})
    monkeypatch.setattr(engine,'_get_steps',lambda *a:[step()])
    monkeypatch.setattr(engine,'_get_modal_factor',lambda *a:1.0)
    monkeypatch.setattr(engine,'_get_gst_config',lambda *a:{'first_year_rate':0,'renewal_rate':0})
    return engine


def test_valid_premium_still_returns_quote(premium):
    result=premium.calculate('SYNTHETIC',{}, {})
    assert result['error'] is None
    assert result['annual_premium'] == 100
    assert result['total_first_year'] == 100


def test_zero_user_label_is_a_valid_premium_input(premium,monkeypatch):
    monkeypatch.setattr(premium,'_get_steps',lambda *a:[
        step(seq=1, value=100),
        dict(step(seq=2, value=None), parameter_type='USER_LABEL',
             user_label='sa_loading_pct'),
    ])
    result=premium.calculate('SYNTHETIC',{'sa_loading_pct':0}, {})
    assert result['error'] is None
    assert result['annual_premium'] == 100
    assert result['steps_executed'][1]['operand'] == 0


def test_batch_zero_user_label_is_not_missing(monkeypatch):
    from routers.batch import _calculate_premium

    class PremiumStub:
        def __init__(self, *_args, **_kwargs):
            pass

        def calculate(self, **_kwargs):
            return {
                'formula_found': True,
                'annual_premium': 100,
                'error': None,
                'steps_executed': [{
                    'parameter': 'USER_LABEL',
                    'user_label': 'sa_loading_pct',
                }],
            }

    monkeypatch.setattr('services.premium_engine.PremiumEngine', PremiumStub)

    result = _calculate_premium(
        object(), 'SYNTHETIC', {'sa_loading_pct': 0}, {}, 'tenant'
    )
    assert result['premium'] == 100
    assert result['premium_note'] == ''
    assert result['user_label_values'] == {'sa_loading_pct': 0.0}


@pytest.mark.parametrize('steps',[
    [step(),dict(step(2),parameter_type='USER_LABEL',user_label='missing',user_value=None)],
    [dict(step(op='GOTO'),factor=1)],
    [step(),step(2,'/',0)],
    [step(op='IF')],
    [step(op='ELSE')],
    [step(op='ENDIF')],
    [step(value=float('inf'))],
    [],
])
def test_broken_premium_is_not_usable(premium,monkeypatch,steps):
    monkeypatch.setattr(premium,'_get_steps',lambda *a:steps)
    result=premium.calculate('SYNTHETIC',{}, {})
    assert result['error']
    assert result['annual_premium'] is None
    assert result['total_first_year'] is None
    assert 'all_modes' not in result


def test_failure_after_base_premium_clears_partial_quote(premium,monkeypatch):
    def unavailable(*args):
        raise RuntimeError('synthetic modal configuration unavailable')
    monkeypatch.setattr(premium,'_get_modal_factor',unavailable)
    result=premium.calculate('SYNTHETIC',{}, {})
    assert result['error']
    assert result['annual_premium'] is None


def test_medical_context_preserves_evidence_and_zero_values():
    data={'age':40,'alcohol_drinks_week':50,'tobacco_quit_years':0,
          'hiv_positive':False,'cirrhosis':False,'stroke_history':True,'kidney_disease':True,
          'blood_pressure':{'systolic':175,'diastolic':105},'lab_values':{'egfr':25}}
    ctx=uw_engine._build_context(data)
    for key in ['alcohol_drinks_week','tobacco_quit_years','hiv_positive','cirrhosis','stroke_history','kidney_disease']:
        assert ctx[key] == data[key]
    assert ctx['systolic_bp'] == 175
    assert ctx['diastolic_bp'] == 105
    assert ctx['egfr'] == 25


@pytest.fixture
def configured_product(security_db):
    sql(security_db,'''CREATE TABLE products(product_code text,tenant_id uuid,min_age int,max_age int,
        min_face_amount numeric,max_face_amount numeric,is_guaranteed_issue boolean,is_active boolean);
        CREATE TABLE product_decision_thresholds(product_code text,tenant_id uuid,stp_threshold int,
        refer_threshold int,decline_threshold int,created_at timestamptz DEFAULT now());''')
    sql(security_db,"INSERT INTO products VALUES ('SYNTHETIC',%s,18,70,1000,10000000,false,true)",(A,))
    sql(security_db,"INSERT INTO product_decision_thresholds(product_code,tenant_id,stp_threshold,refer_threshold,decline_threshold) VALUES ('SYNTHETIC',%s,75,150,200)",(A,))
    return security_db


def applicant(**extra):
    return dict(product_code='SYNTHETIC',applicant_ref='SYNTHETIC-ONLY',age=35,
                gender='MALE',face_amount=100000,**extra)


def test_unknown_product_and_foreign_product_cannot_approve(configured_product):
    for tenant,code in [(A,'UNKNOWN'),(B,'SYNTHETIC')]:
        data=applicant()
        data['product_code']=code
        result=uw_engine.run_evaluation(data,'synthetic',tenant)
        assert result['outcome']=='REFERRED'
        assert result['pathway']=='CONFIGURATION_ERROR'
        assert result['approved_premium'] is None
        assert result['is_stp'] is False


def test_missing_or_invalid_thresholds_do_not_default_to_approval(configured_product):
    for condition in ['DELETE FROM product_decision_thresholds',
                      f"INSERT INTO product_decision_thresholds VALUES ('SYNTHETIC','{A}',NULL,150,200,now())"]:
        sql(configured_product,condition)
        result=uw_engine.run_evaluation(applicant(),'synthetic',A)
        assert result['outcome']=='REFERRED'
        assert result['pathway']=='CONFIGURATION_ERROR'


def test_missing_medical_tables_do_not_silently_ignore_tenant_rules(configured_product, monkeypatch):
    # Simulate missing medical tables by raising UnderwritingConfigurationError from _load_standards
    monkeypatch.setattr(uw_engine, '_load_standards', lambda *a: (_ for _ in ()).throw(uw_engine.UnderwritingConfigurationError("Medical standards are unavailable")))
    result=uw_engine.run_evaluation(applicant(),'synthetic',A)
    assert result['outcome']=='REFERRED'
    assert result['pathway']=='CONFIGURATION_ERROR'


def test_clean_approval_and_alcohol_referral(configured_product,monkeypatch,premium):
    # Controlled configured catalogue and pricing boundary, actual rule execution.
    monkeypatch.setattr(uw_engine,'_load_standards',lambda *a: uw_engine._BUILTIN_STANDARDS)
    monkeypatch.setattr(PremiumEngineBackend,'calculate',lambda *a,**kw: premium.calculate_result)
    premium.calculate_result={'formula_found':True,'error':None,'annual_premium':100}
    # Monkeypatch product and thresholds to use synthetic data
    monkeypatch.setattr(uw_engine, '_get_product', lambda product_code, tenant_id: {
        "min_age": 18, "max_age": 70, "min_face": 1000, "max_face": 10000000,
        "available_terms": None, "is_gi": False,
        "benefit_terms": None, "premium_terms": None,
    })
    # Initial thresholds
    monkeypatch.setattr(uw_engine, '_get_thresholds', lambda product_code, tenant_id: {
        "stp_threshold": 75, "refer_threshold": 150, "decline_threshold": 200,
    })
    clean=uw_engine.run_evaluation(applicant(),'synthetic',A)
    assert clean['outcome']=='APPROVED_STP'
    assert clean['approved_premium']==100
    # Synthetic policy thresholds, not a clinical recommendation.
    # Update monkeypatch for stricter thresholds
    monkeypatch.setattr(uw_engine, '_get_thresholds', lambda product_code, tenant_id: {
        "stp_threshold": 25, "refer_threshold": 50, "decline_threshold": 200,
    })
    sql(configured_product,'UPDATE product_decision_thresholds SET stp_threshold=25,refer_threshold=50')
    alcohol=uw_engine.run_evaluation(applicant(alcohol_drinks_week=50),'synthetic',A)
    assert alcohol['net_debit_points']==75
    assert alcohol['outcome'] in {'REFERRED','DECLINED'}


def test_premium_error_refers_instead_of_stp(configured_product,monkeypatch):
    monkeypatch.setattr(uw_engine,'_load_standards',lambda *a: [])
    monkeypatch.setattr(PremiumEngineBackend,'calculate',lambda *a,**kw:{'formula_found':True,'error':'synthetic failure','annual_premium':None})
    # Monkeypatch product and thresholds to use synthetic data
    monkeypatch.setattr(uw_engine, '_get_product', lambda product_code, tenant_id: {
        "min_age": 18, "max_age": 70, "min_face": 1000, "max_face": 10000000,
        "available_terms": None, "is_gi": False,
        "benefit_terms": None, "premium_terms": None,
    })
    monkeypatch.setattr(uw_engine, '_get_thresholds', lambda product_code, tenant_id: {
        "stp_threshold": 75, "refer_threshold": 150, "decline_threshold": 200,
    })
    result=uw_engine.run_evaluation(applicant(),'synthetic',A)
    assert result['outcome']=='REFERRED'
    assert result['is_stp'] is False
    assert result['pathway']=='PREMIUM_ERROR'
    assert result['approved_premium'] is None


def test_formula_lookup_is_tenant_scoped(configured_product):
    sql(configured_product,'''CREATE TABLE uw_formula(id uuid DEFAULT gen_random_uuid(),tenant_id uuid,
        formula_name text,description text,product_code text,formula_type text,is_active boolean,
        effective_date date,expiry_date date);''')
    for tid,name in [(A,'own'),(B,'foreign')]:
        sql(configured_product,"INSERT INTO uw_formula(tenant_id,formula_name,product_code,formula_type,is_active,effective_date) VALUES (%s,%s,'SYNTHETIC','BASE_PREMIUM',true,CURRENT_DATE)",(tid,name))
    result=PremiumEngine(configured_product,tenant_id=A)._get_formula('SYNTHETIC','BASE_PREMIUM')
    assert result['formula_name']=='own'


def test_ambiguous_legacy_product_children_are_blocked(configured_product):
    from fastapi import HTTPException
    from routers.products import _product_owned
    assert _product_owned(configured_product,'SYNTHETIC',A) is True
    assert _product_owned(configured_product,'SYNTHETIC',B) is False
    sql(configured_product,"INSERT INTO products VALUES ('SYNTHETIC',%s,18,70,1000,10000000,false,true)",(B,))
    with pytest.raises(HTTPException) as error:
        _product_owned(configured_product,'SYNTHETIC',A)
    assert error.value.status_code == 409
    result=uw_engine.run_evaluation(applicant(),'synthetic',A)
    assert result['outcome']=='REFERRED'
    assert result['pathway']=='CONFIGURATION_ERROR'
