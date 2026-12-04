"""Only changes public artwork. Never publishes place contents."""
import argparse, datetime as dt, json, os, pathlib, time, urllib.error, urllib.request, uuid
UTC=dt.timezone.utc
START=dt.datetime(2026,12,7,5,tzinfo=UTC)
END=dt.datetime(2027,1,3,5,tzinfo=UTC)
UNIVERSE='10778390648'
PLACE='92083987243654'
API='https://apis.roblox.com'
def collection_at(now):
    return 'christmas' if START<=now<END else 'normal'
def validate(m):
    assert m['universeId']==UNIVERSE and m['placeId']==PLACE,'Wrong experience'
    assets=[]
    for name in ('normal','christmas'):
        c=m['collections'][name]
        assert len(c['thumbnails'])==8,'Eight detail thumbnails required'
        for image in [c['icon']]+c['thumbnails']:
            assert isinstance(image['assetId'],str) and image['assetId'].isdigit(),'Missing official ID'
            assert image.get('approved') is True,'Unapproved image'
            assets.append(image['assetId'])
        ids=c['homepageThumbnailIds']
        assert 2<=len(ids)<=5 and len(set(ids))==len(ids),'Two to five distinct homepage IDs required'
        assert all(isinstance(x,str) and str(uuid.UUID(x))==x for x in ids),'Invalid homepage UUID'
    assert len(set(assets))==18,'Eighteen distinct assets required'
class Roblox:
    def __init__(self,key):
        if not key: raise ValueError('Configure secret ROBLOX_OPEN_CLOUD_KEY')
        self.key=key
    def request(self,method,path,payload=None,multipart=False):
        assert path.startswith(('/assets/v1/assets/','/thumbnail-personalization-api/v1/universes/'+UNIVERSE+'/'))
        headers={'x-api-key':self.key,'Accept':'application/json'}
        data=None
        if payload is not None:
            if multipart:
                boundary='DT593'+uuid.uuid4().hex
                data=(f'--{boundary}\r\nContent-Disposition: form-data; name="request"\r\nContent-Type: application/json\r\n\r\n'+json.dumps(payload)+f'\r\n--{boundary}--\r\n').encode()
                headers['Content-Type']='multipart/form-data; boundary='+boundary
            else:
                data=json.dumps(payload).encode()
                headers['Content-Type']='application/json'
        for attempt in range(6):
            try:
                req=urllib.request.Request(API+path,data=data,headers=headers,method=method)
                with urllib.request.urlopen(req,timeout=45) as response:
                    raw=response.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code not in (408,429,500,502,503,504) or attempt==5:
                    detail=e.read(4096).decode('utf-8','replace').replace(self.key,'[REDACTED]')
                    raise RuntimeError(f'Roblox HTTP {e.code}: {method} {path}: {detail}') from None
                print(f'Transient HTTP {e.code}, retry {attempt+1}/5',flush=True)
                time.sleep(min(60,3*2**attempt))
            except urllib.error.URLError:
                if attempt==5: raise RuntimeError('Roblox network failure after six attempts') from None
                time.sleep(min(60,3*2**attempt))
def read_current(api):
    return (api.request('GET',f'/assets/v1/assets/{PLACE}?readMask=icon,previews'),api.request('GET',f'/thumbnail-personalization-api/v1/universes/{UNIVERSE}/personalization?status=Active'))
def reconcile(api,m,now,apply=False):
    validate(m)
    name=collection_at(now)
    target=m['collections'][name]
    before,home=read_current(api)
    icon='assets/'+target['icon']['assetId']
    previews=[{'asset':'assets/'+x['assetId'],'altText':x['altText']} for x in target['thumbnails']]
    ids=target['homepageThumbnailIds']
    configs=home.get('personalizedConfigs',[])
    assert len(configs)<=1,'Unexpected multiple active configurations'
    config=configs[0] if configs else None
    changes=[]
    if before.get('icon')!=icon: changes.append('icon')
    if before.get('previews')!=previews: changes.append('previews')
    if not config or {str(x['homepageThumbnailId']) for x in config.get('thumbnails',[])}!=set(ids): changes.append('homepage')
    for c in m['collections'].values():
        for image in [c['icon']]+c['thumbnails']: api.request('GET','/assets/v1/assets/'+image['assetId'])
    if apply:
        for field,value in (('icon',icon),('previews',previews)):
            if field in changes: api.request('PATCH',f'/assets/v1/assets/{PLACE}?updateMask={field}',{'assetId':PLACE,field:value},multipart=True)
        if 'homepage' in changes:
            body={'homepageThumbnailIds':ids}
            endpoint='create'
            if config:
                assert config.get('id'),'Missing configuration ID'
                body['id']=str(config['id']);endpoint='update'
            api.request('POST',f'/thumbnail-personalization-api/v1/universes/{UNIVERSE}/personalization/{endpoint}',body)
        after,active=read_current(api)
        assert after.get('icon')==icon,'Icon read-back differs'
        assert after.get('previews')==previews,'Detail thumbnails read-back differs'
        current=active.get('personalizedConfigs',[])
        assert len(current)==1,'Homepage configuration missing'
        assert {str(x['homepageThumbnailId']) for x in current[0].get('thumbnails',[])}==set(ids),'Homepage read-back differs'
    report={'timestampUTC':now.isoformat(),'universeId':UNIVERSE,'placeId':PLACE,'collection':name,'mode':'applied-and-read-back' if apply else 'read-only-verified','changes':changes}
    pathlib.Path('media-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    return report
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--apply',action='store_true')
    p.add_argument('--warmup',action='store_true')
    p.add_argument('--manifest',default='media.json')
    args=p.parse_args()
    m=json.loads(pathlib.Path(args.manifest).read_text(encoding='utf-8'))
    validate(m)
    now=dt.datetime.now(UTC)
    if args.warmup:
        for boundary in (START,END):
            remaining=(boundary-now).total_seconds()
            if 0<remaining<=900:
                print(f'Waiting {remaining:.0f}s until {boundary.isoformat()}',flush=True)
                time.sleep(remaining);break
    reconcile(Roblox(os.environ.get('ROBLOX_OPEN_CLOUD_KEY')),m,dt.datetime.now(UTC),args.apply)
if __name__=='__main__': main()
