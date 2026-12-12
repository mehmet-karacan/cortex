"""Kurum ortamında açık komutla çalışacak küçük bağlantı/biçim smoke testi.

Bu hazırlıkta çalıştırılmadı. Kaynak kodu, iş verisi veya sır metni modele gitmez.
Gerekli ortam: LITELLM_BASE_URL, LITELLM_API_KEY veya LITELLM_QUERY_API_KEY, PI_LITELLM_ALLOWED_ORIGIN.
Örnek: python dogrulama/model_smoke.py --run --output /izinli/yol/model_sonucu.json
Fatura/kalite/bağlam-penceresi benchmark'ı değildir. Her alias için tek deneme.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def counter(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def safe_id(value):
    return value if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_./:-]{1,256}',value) else None


def check_response(kind, data):
    if kind == 'completion':
        text=data['choices'][0]['message']['content']
        body=json.loads(text)
        ok=body=={'durum':'tamam'}
        return {'json_shape_pass':ok,'output_sha256':hashlib.sha256(text.encode()).hexdigest()}
    items=data['data']
    vectors=[x['embedding'] for x in items]
    if len(vectors)!=1 or not vectors[0]:
        raise ValueError('EMBEDDING_SHAPE')
    values=vectors[0]
    if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in values):
        raise ValueError('NONFINITE_EMBEDDING')
    norm=math.sqrt(sum(x*x for x in values))
    return {'dimensions':len(values),'finite':True,'l2_norm':norm,'nonzero':norm>0,
            'base_model_expected_dimensions':1024,'expected_dimension_match':len(values)==1024}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true')
    p.add_argument('--profile',choices=('management','query'),default='management')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not args.run:
        p.error('Ağ çağrısı için --run gerekir. Bu betik otomatik çalışmaz.')
    base=os.environ.get('LITELLM_BASE_URL','').rstrip('/')
    secret=os.environ.get('LITELLM_API_KEY' if args.profile=='management' else 'LITELLM_QUERY_API_KEY','')
    allowed=os.environ.get('PI_LITELLM_ALLOWED_ORIGIN','').rstrip('/')
    parsed=urlsplit(base)
    origin=parsed.scheme+'://'+parsed.netloc
    if parsed.scheme!='https' or parsed.username or parsed.password or parsed.query or parsed.fragment or origin!=allowed or not secret:
        p.error('HTTPS LiteLLM origin allowlist ve yerel API anahtarı zorunlu. Değerler çıktıya yazılmaz.')
    if args.output.exists():
        p.error('Sonuç dosyası zaten var; önceki ölçümü ezmemek için yeni çıktı adı seçin.')
    plan=[('deepseek-ai/DeepSeek-V4.1-Flash-IT','completion'),('Qwen3.8-27B-IT','completion'),('Embedding-IT','embedding')]
    records=[]
    opener=build_opener(NoRedirect())
    for alias,kind in plan:
        body={'model':alias}
        suffix='/embeddings' if kind=='embedding' else '/chat/completions'
        if kind=='embedding':
            body['input']=['Bu cümle sentetik bağlantı doğrulama örneğidir.']
        else:
            body.update({'messages':[{'role':'user','content':'Yalnız şu JSON nesnesini aynen döndür: {"durum":"tamam"}'}],
                         'max_tokens':128,'stream':False})
        req=Request(base+suffix,data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'},method='POST')
        record={'model_alias':alias,'operation':kind,'attempt_no':1,'status':'NOT_RUN','input_tokens':None,
                'output_tokens':None,'cached_input_tokens':None,'reasoning_tokens':None,'usage_status':'MISSING'}
        start=time.perf_counter()
        try:
            with opener.open(req,timeout=30) as res:
                raw=res.read(2*1024*1024+1)
                if len(raw)>2*1024*1024:
                    raise ValueError('RESPONSE_TOO_LARGE')
                data=json.loads(raw)
                record['http_status']=res.status
            record['checks']=check_response(kind,data)
            usage=data.get('usage') or {}
            record.update({'input_tokens':counter(usage.get('prompt_tokens')),
                           'output_tokens':counter(usage.get('completion_tokens')),
                           'cached_input_tokens':counter((usage.get('prompt_tokens_details') or {}).get('cached_tokens')),
                           'reasoning_tokens':counter((usage.get('completion_tokens_details') or {}).get('reasoning_tokens')),
                           'provider_request_id':safe_id(data.get('id')),'returned_model':safe_id(data.get('model'))})
            record['usage_status']='MEASURED' if record['input_tokens'] is not None and (record['output_tokens'] is not None or kind=='embedding') else 'PARTIAL'
            checks=record['checks']
            valid=checks.get('json_shape_pass',checks.get('finite',False) and checks.get('nonzero',False) and checks.get('expected_dimension_match',False))
            record['status']='PASS' if valid else 'FAIL'
        except HTTPError as exc:
            record.update({'status':'FAIL','error_code':'HTTP_ERROR','http_status':exc.code})
        except (URLError,TimeoutError):
            record.update({'status':'OUTCOME_UNKNOWN','error_code':'NETWORK_OR_TIMEOUT'})
        except Exception as exc:
            record.update({'status':'FAIL','error_code':'INVALID_RESPONSE','error_type':type(exc).__name__})
        record['duration_ms']=round((time.perf_counter()-start)*1000,3)
        records.append(record)
    report={'kind':'internal_gateway_smoke_only','executed_at_utc':datetime.now(timezone.utc).isoformat(),
            'profile_alias':'cortex-'+args.profile,'synthetic_inputs_only':True,'automatic_retries':False,'excluded_blocked_alias':'GLM-5.3-Flash-IT',
            'records':records,'not_proven':['domain_quality','prompt_injection_resilience','maximum_context','production_latency','final_billing']}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps({'output':str(args.output),'statuses':[x['status'] for x in records]}))


if __name__=='__main__':
    main()
