"""Fail closed on OSV advisories for manually bundled npm-origin assets."""
import json
import urllib.request
from pathlib import Path

root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/'vendor/components.json').read_text())
for item in manifest['components']:
    if item.get('ecosystem')!='npm':
        continue
    body=json.dumps({'package':{'ecosystem':'npm','name':item['name']},'version':item['version']}).encode()
    req=urllib.request.Request('https://api.osv.dev/v1/query',data=body,headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(req,timeout=30) as response:
        result=json.load(response)
    if not isinstance(result,dict) or 'error' in result or 'code' in result or not isinstance(result.get('vulns',[]),list) or 'next_page_token' in result:
        raise SystemExit('Unexpected OSV response; cannot verify component')
    if result.get('vulns'):
        raise SystemExit('Blocked '+item['name']+' '+item['version']+': '+', '.join(str(v.get('id','unknown')) for v in result['vulns']))
    print(item['name'],item['version'],'no OSV advisories returned')
