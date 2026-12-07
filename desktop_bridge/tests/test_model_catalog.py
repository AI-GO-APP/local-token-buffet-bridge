import threading

import pytest

from desktop_bridge.handoff import integration
from desktop_bridge.model_catalog import FAILURE_TTL, ModelCatalog, TTL, model_id_for
from desktop_bridge.store import Store
from desktop_bridge.service import Runtime, ApiServer
from desktop_bridge.errors import BridgeError
from desktop_bridge.tests.test_desktop import request


def test_scope_discovery_refresh_expiry_and_account_switch(tmp_path):
    s=Store(tmp_path); _,key=s.create_key('scoped',['codex'])
    clock=[100.]; epoch=['a']; calls=[]
    def discover(p,store,*_):
        calls.append(p)
        return {'ready':True,'models':['gpt-6-astra','gpt-6-luna'],'source':'cli_catalog'}
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:epoch[0],clock=lambda:clock[0])
    caller=s.authenticate(key); owner=s.key_profile(caller['profile_id'])
    rows=cat.capabilities(caller)['data']
    assert {m['id'] for m in rows}=={'openai/gpt-6-astra','openai/gpt-6-luna'}
    assert all(m['availability']['state']=='unverified' for m in rows)
    assert calls==['codex']
    cat.capabilities(caller); assert calls==['codex']
    model={'id':'openai/gpt-6-luna','native':'gpt-6-luna','provider':'codex'}
    cat.observe(model,'decisions','a',key_profile=owner)
    luna=cat.capabilities(caller)['data'][1]
    assert luna['availability']['state']=='verified' and luna['decisions']['verified']
    cat.capabilities(caller,refresh=True); assert len(calls)==1
    clock[0]+=5
    cat.capabilities(caller,refresh=True); assert len(calls)==2
    epoch[0]='b'
    assert all(m['availability']['state']=='unverified' for m in cat.capabilities(caller)['data'])
    cat.observe(model,'chat','a',key_profile=owner) # Late result from the old login is discarded.
    assert all(m['availability']['state']=='unverified' for m in cat.capabilities(caller)['data'])
    clock[0]+=31;cat.capabilities(caller);assert len(calls)==3  # D-59: a listed catalog lasts TTL.
    clock[0]+=TTL;cat.capabilities(caller);assert len(calls)==4
    s.close()


def test_failed_discovery_retries_sooner_than_a_listed_catalog(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('scoped',['codex']);caller=s.authenticate(key)
    clock=[100.];calls=[]
    def discover(*_):
        calls.append(1);raise OSError('offline')
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:'a',clock=lambda:clock[0])
    cat.capabilities(caller);clock[0]+=FAILURE_TTL-1;cat.capabilities(caller);assert len(calls)==1
    clock[0]+=2;cat.capabilities(caller);assert len(calls)==2
    s.close()


def test_model_id_for_maps_account_models_to_openrouter_ids():
    assert model_id_for('codex','gpt-6-luna')=='openai/gpt-6-luna'
    assert model_id_for('claude','claude-opus-5-5')=='anthropic/claude-opus-5.5'
    assert model_id_for('claude','claude-fable-5-2')=='anthropic/claude-fable-5.2'
    assert model_id_for('claude','claude-haiku-4-5-20251001')=='anthropic/claude-haiku-4.5'
    assert model_id_for('claude','claude-sonnet-5')=='anthropic/claude-sonnet-5'
    assert model_id_for('claude','default') is None and model_id_for('codex','../x') is None


def test_codex_account_catalog_is_authoritative_and_claude_adds_listed_models(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('both',['codex','claude']);caller=s.authenticate(key)
    hidden=[]
    def discover(p,*_):
        if p=='codex':
            return {'ready':True,'models':['gpt-6-luna'],'hidden':list(hidden),'source':'cli_catalog','authoritative':True}
        return {'ready':True,'models':['claude-opus-5-5','claude-haiku-4-5-20251001'],'source':'cli_catalog','authoritative':False}
    clock=[100.]
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:'a',clock=lambda:clock[0])
    rows={m['id']:m for m in cat.capabilities(caller)['data']}
    assert rows['openai/gpt-6-luna']['availability']['state']=='unverified'
    assert rows['openai/gpt-6-astra']['availability']['state']=='unavailable'
    assert rows['openai/gpt-6-astra']['availability']['reason']=='not_in_account_catalog'
    assert rows['anthropic/claude-opus-5.5']['native']=='claude-opus-5-5'
    assert sum(1 for m in rows.values() if m['native']=='claude-haiku-4-5-20251001')==1  # No duplicate.
    listed={m['id'] for m in cat.models(caller)['data']}
    assert 'openai/gpt-6-astra' not in listed and {'openai/gpt-6-luna','anthropic/claude-opus-5.5'}<=listed
    # Evidence of a successful call never revives a model the account does not list.
    astra=next(m for m in s.get('models') if m['id']=='openai/gpt-6-astra')
    cat.observe(astra,'chat','a',key_profile=s.key_profile(caller['profile_id']))
    assert 'openai/gpt-6-astra' not in {m['id'] for m in cat.models(caller)['data']}
    # The default (registered gpt-6-astra) and the handoff example move to a model the account can use.
    assert [m['id'] for m in cat.account_models(('codex',))]==['openai/gpt-6-luna']
    assert cat.default_model(('codex','claude'))=='openai/gpt-6-luna'
    assert cat.default_model(('claude',))=='anthropic/claude-haiku-4.5'
    s.set('public_url','https://bridge.example.test')
    assert integration(s,catalog=cat)['config']['model']=='openai/gpt-6-luna'
    assert integration(s)['config']['model']=='openai/gpt-6-astra'  # Without a catalog: registered models only.
    hidden.append('gpt-6-astra');clock[0]+=6  # A hidden model is still the account's.
    rows={m['id']:m for m in cat.capabilities(caller,refresh=True)['data']}
    assert rows['openai/gpt-6-astra']['availability']['state']!='unavailable'
    s.close()


def test_refresh_rereads_every_provider_and_prices_and_runs_in_background(tmp_path):
    s=Store(tmp_path);calls=[];prices=[]
    def discover(p,*_):
        calls.append(p);return {'ready':True,'models':[],'source':'cli_catalog'}
    class Pricing:
        def refresh(self):prices.append(1)
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:'a')
    cat.refresh(Pricing());assert sorted(calls)==['claude','codex'] and prices==[1]
    cat.refresh(Pricing());assert len(calls)==2 and prices==[1,1]  # Within REFRESH_MIN_INTERVAL.
    class Broken:
        def refresh(self):raise OSError('offline')
    cat.refresh(Broken())  # A price failure never escapes.
    done=threading.Event()
    class Signal:
        def refresh(self):done.set()
    other=ModelCatalog(s,discover=discover,generation=lambda *_:'b')
    other.start(Signal());assert done.wait(10)
    other.stop();other.worker.join(10);assert not other.worker.is_alive()
    s.close()


def test_authentication_denial_and_transient_errors_have_different_evidence(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('scoped',['codex']);caller=s.authenticate(key)
    cat=ModelCatalog(s,discover=lambda *_:{'ready':True,'models':[],'source':'cli_catalog'})
    model=s.get('models')[1]; owner=s.key_profile(caller['profile_id']); epoch=cat.key_generation('codex',owner)
    assert cat.models(caller)['data'] # Catalog absence alone is not a denial.
    cat.observe(model,'chat',epoch,BridgeError(429,'rate_limit_exceeded','Limited'),key_profile=owner)
    assert cat.capabilities(caller)['data'][0]['availability']['state']=='unverified'
    cat.observe(model,'chat',epoch,BridgeError(400,'model_not_found','Unavailable'),key_profile=owner)
    assert not cat.models(caller)['data']
    s.close()


def test_discovery_failure_is_unverified_without_leaking_exception(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('scoped',['codex'])
    def broken(*_):raise RuntimeError('PRIVATE CLI DIAGNOSTIC')
    cat=ModelCatalog(s,discover=broken)
    result=cat.capabilities(s.authenticate(key))
    assert result['data'][0]['availability']['state']=='unverified'
    assert 'PRIVATE' not in str(result)
    s.close()


def test_models_and_capabilities_http_never_infer_and_revoke(tmp_path):
    s=Store(tmp_path);kid,key=s.create_key('scoped',['codex'])
    rt=Runtime(s,lambda *_:pytest.fail('discovery must not infer'));api=ApiServer(rt,0);api.start()
    try:
        status,body=request(api,key,path='/api/v1/models')
        assert status==200 and all(m['owned_by']=='codex' for m in body['data'])
        status,body=request(api,key,path='/bridge/v1/model-capabilities')
        assert status==200 and body['inference_performed'] is False
        assert request(api,key,{},'/bridge/v1/models/refresh')[0]==200
        assert request(api,key,{'model':'bad'},'/bridge/v1/models/refresh')[0]==400
        s.revoke(kid)
        assert request(api,key,path='/bridge/v1/model-capabilities')[0]==401
    finally:rt.stop();api.stop();s.close()


def test_account_change_during_discovery_cannot_reuse_old_verified_evidence(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('scope',['codex']);epoch=['old']
    def discover(*_):
        epoch[0]='new'
        return {'ready':True,'models':['private-old-model'],'source':'cli_catalog'}
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:epoch[0])
    caller=s.authenticate(key)
    cat.observe(s.get('models')[1],'decisions','old',key_profile=s.key_profile(caller['profile_id']))
    rows=cat.capabilities(s.authenticate(key))['data']
    assert all(r['availability']['state']=='unverified' for r in rows)
    assert not any(r['native']=='private-old-model' for r in rows)
    s.close()


def test_omitted_model_uses_a_default_the_account_can_use(tmp_path):
    s=Store(tmp_path);_,key=s.create_key('scoped',['codex']);caller=s.authenticate(key)
    rt=Runtime(s,lambda *_:pytest.fail('validation must not infer'))
    rt.models=ModelCatalog(s,discover=lambda *_:{'ready':True,'models':['gpt-6-luna'],'source':'cli_catalog',
        'authoritative':True},generation=lambda *_:'a')
    try:
        body={'messages':[{'role':'user','content':'hi'}]}
        assert rt.validate_request(dict(body),caller,'chat').model['id']=='openai/gpt-6-luna'
        assert rt.validate_request({**body,'model':'auto'},caller,'chat').model['id']=='openai/gpt-6-luna'
        # An explicit registered model is never swapped silently.
        assert rt.validate_request({**body,'model':'openai/gpt-6-astra'},caller,'chat').model['id']=='openai/gpt-6-astra'
    finally:rt.stop();s.close()


def test_cached_account_models_never_start_discovery(tmp_path):
    s=Store(tmp_path);calls=[]
    def discover(p,*_):
        calls.append(p)
        if p=='codex':return {'ready':True,'models':['gpt-6-luna'],'source':'cli_catalog','authoritative':True}
        return {'ready':True,'models':['claude-opus-5-5'],'source':'cli_catalog','authoritative':False}
    cat=ModelCatalog(s,discover=discover,generation=lambda *_:'a')
    assert cat.cached_account_models() is None and calls==[]  # Nothing read yet: unknown, no CLI started.
    cat.refresh()
    ids=[m['id'] for m in cat.cached_account_models()]
    assert ids[0]=='openai/gpt-6-luna' and 'openai/gpt-6-astra' not in ids
    assert {'anthropic/claude-haiku-4.5','anthropic/claude-opus-5.5'}<=set(ids)
    assert len(calls)==2
    s.close()
