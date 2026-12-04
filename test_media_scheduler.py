import copy
import datetime as dt
import unittest
import sys
import uuid
import os
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from media_scheduler import collection_at, validate, reconcile, START, END, UTC

def fixture():
    def image(i): return {'assetId':str(i),'approved':True,'altText':'Actual venue'}
    return {'universeId':'10778390648','placeId':'92083987243654','collections':{
        'normal':{'icon':image(1),'thumbnails':[image(i) for i in range(2,10)],'homepageThumbnailIds':[str(uuid.UUID(int=i)) for i in range(20,25)]},
        'christmas':{'icon':image(10),'thumbnails':[image(i) for i in range(11,19)],'homepageThumbnailIds':[str(uuid.UUID(int=i)) for i in range(25,30)]}}}

class ScheduleTests(unittest.TestCase):
    def test_ecuador_midnight_exact_boundaries(self):
        self.assertEqual(collection_at(START-dt.timedelta(microseconds=1)),'normal')
        self.assertEqual(collection_at(START),'christmas')
        self.assertEqual(collection_at(END-dt.timedelta(microseconds=1)),'christmas')
        self.assertEqual(collection_at(END),'normal')
    def test_free_vip_days_stay_christmas(self):
        for day in (25,31):
            self.assertEqual(collection_at(dt.datetime(2026,12,day,17,tzinfo=UTC)),'christmas')
    def test_accept_valid_manifest(self): validate(fixture())
    def test_reject_wrong_experience(self):
        f=fixture();f['universeId']='1'
        with self.assertRaises(AssertionError): validate(f)
    def test_reject_unapproved_assets(self):
        f=fixture();f['collections']['normal']['icon']['approved']=False
        with self.assertRaises(AssertionError): validate(f)
    def test_reject_missing_official_id(self):
        f=fixture();f['collections']['christmas']['icon']['assetId']=None
        with self.assertRaises(AssertionError): validate(f)
    def test_reject_duplicate_collections(self):
        f=fixture();f['collections']['christmas']=copy.deepcopy(f['collections']['normal'])
        with self.assertRaises(AssertionError): validate(f)
    def test_actual_homepage_response_shape_is_idempotent(self):
        f=fixture();normal=f['collections']['normal']
        class Fake:
            def request(self,method,path,payload=None,multipart=False):
                if method!='GET': raise AssertionError('Unnecessary media mutation')
                if 'personalization?' in path:
                    return {'personalizedConfigs':[{'id':'official-config','thumbnails':[{'homepageThumbnailId':x} for x in normal['homepageThumbnailIds']]}]}
                if 'readMask=' in path:
                    return {'icon':'assets/'+normal['icon']['assetId'],'previews':[{'asset':'assets/'+x['assetId'],'altText':x['altText']} for x in normal['thumbnails']]}
                return {}
        previous=os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                report=reconcile(Fake(),f,START-dt.timedelta(seconds=1),apply=True)
            finally:
                os.chdir(previous)
        self.assertEqual(report['changes'],[])

if __name__=='__main__': unittest.main()
