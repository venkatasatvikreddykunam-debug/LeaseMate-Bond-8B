import tempfile,unittest
from unittest.mock import patch
from engine import Store
from scout_batch import review,BASELINE
class CacheTests(unittest.TestCase):
 def test_saved_photos_reviewed_once_then_cached(self):
  with tempfile.TemporaryDirectory() as d:
   st=Store(d);x=st.add_listing('a','Example','San Jose',1200)
   x['photos']=[{'id':'P1','path':'unused','sha256':'abc'}];st.update_listing('a',x)
   response={'reports':[{'listing_id':'L1','findings':[{'criterion':BASELINE[0]['text'],'status':'met','photo_ids':['P1'],'observation':'Wide-looking window','uncertainty':'medium'}]}]}
   with patch('services.image_part',return_value={'type':'text','text':'fixture'}),patch('services.asi_call',return_value=response) as api:
    first=review(st,'a');second=review(st,'a')
   self.assertEqual(api.call_count,1);self.assertEqual(first['api_calls'],1);self.assertEqual(second['api_calls'],0)
   self.assertEqual(review(st,'other')['reports'],[]);st.db.close()

 def test_no_search_visual_followup_routes_to_scout(self):
  from coordinator import Coordinator
  with tempfile.TemporaryDirectory() as d:
   st=Store(d);st.add_listing('a','Example','San Jose',1200)
   with patch('scout_batch.review',return_value={'reports':[],'api_calls':0}) as scout,patch('services.bond_call',return_value='No photos available.'),patch.object(Coordinator,'plan',side_effect=AssertionError('Must not plan a new search')):
    result=Coordinator(st).run('a','I prefer larger windows. From the saved homes, use pictures; do not search again.')
   self.assertEqual(scout.call_count,1);self.assertIn('No photos',result);st.db.close()
