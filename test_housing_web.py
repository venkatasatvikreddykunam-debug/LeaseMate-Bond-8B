import unittest
from unittest.mock import patch
from housing_web import parse_page,discover,canonical
from coordinator import Coordinator
from engine import Store
import tempfile

HTML='''<html><title>Juniper apartments, Portland</title><main>
<script type="application/ld+json">{"@type":"Apartment","name":"Juniper","address":{"addressLocality":"Portland"},"image":["/living-room.jpg","/logo.png"],"offers":{"price":1450,"priceCurrency":"USD","unitText":"month"}}</script>
<img src="/bedroom.jpg" alt="Bedroom" width="900" height="600"><img src="/icon.png" alt="logo"><img alt="missing">
<a href="/resident-lease.pdf">Sample rental agreement</a><a href="/application.pdf">Application PDF</a>
<p>Available now. Confirm with manager.</p><p>Lease minimum 12 months.</p><p>Electricity paid by tenant.</p>
<a href="/rentals/unit-2">Available apartment</a></main></html>'''

class HousingWebTests(unittest.TestCase):
    def test_explicit_new_housing_request_searches_instead_of_old_demo(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);bond=Coordinator(store)
            bond.run("test","/demo")
            with patch.object(bond,'search_housing',return_value={"results":[]}) as search, patch('services.bond_call',return_value="I couldn't verify any new homes from these sources."):
                result=bond.run("test","Find houses near Boston under $1700")
            search.assert_called_once_with("test","Find houses near Boston under $1700")
            self.assertNotIn('Executed:',result)
            store.db.close()

    def test_two_evidence_sets_and_provenance(self):
        x=parse_page(HTML,'https://example.com/property')
        self.assertTrue(x['is_property_candidate']);self.assertEqual(x['city'],'Portland');self.assertEqual(x['monthly_rent'],1450)
        self.assertEqual(len(x['photo_sources']),2);self.assertEqual(len(x['lease_pdf_sources']),1)
        self.assertIn('applicability',x['lease_pdf_sources'][0]['relationship'])
        self.assertTrue(x['lease_web_terms']);self.assertIn('not independently',x['availability']['status'])
    def test_no_public_pdf_is_not_fabricated(self):
        x=parse_page('<title>Property info</title><p>Lease length 12 months</p>','https://example.com')
        self.assertEqual(x['lease_pdf_sources'],[]);self.assertFalse(x['is_property_candidate']);self.assertEqual(x['photo_sources'],[])
    def test_sales_price_not_copied(self):
        x=parse_page(HTML.replace('"unitText":"month"','"unitText":"sale"'),'https://example.com')
        self.assertIsNone(x['monthly_rent'])
    def test_unknown_availability(self):
        x=parse_page('<title>Home</title>','https://example.com');self.assertEqual(x['availability']['status'],'unknown')
    def test_query_diversity_and_dedup(self):
        with patch('services.discover_listings',return_value=[{'url':'https://example.com/one#x','title':'One'}]) as mock:
            leads,attempts=discover('Near Cambridge UK station under 1500 GBP')
        self.assertEqual(len(attempts),2);self.assertEqual(mock.call_count,2);self.assertEqual(len(leads),1)
        for call in mock.call_args_list:self.assertIn('Cambridge UK',call.args[0])
    def test_partial_search_failure_keeps_working_sources(self):
        def call(q):
            if 'Current rental listings' in q:raise ValueError('unavailable')
            return [{'url':'https://example.com/one','title':'One'}]
        with patch('services.discover_listings',side_effect=call):leads,attempts=discover('Tokyo rentals')
        self.assertEqual(len(leads),1);self.assertTrue(attempts[0].get('error_type'))
    def test_general_page_is_lead_not_fake_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);bond=Coordinator(store)
            result=bond.import_page('test',parse_page('<title>Housing resources</title>','https://example.com'))
            self.assertNotIn('id',result);self.assertEqual(store.load('test')['listings'],{})
            store.db.close()
    def test_candidate_collects_photo_and_lease_groups(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);bond=Coordinator(store);page=parse_page(HTML,'https://example.com')
            with patch('services.robots_allowed',return_value=False):result=bond.import_page('test',page)
            self.assertEqual(result['id'],'L1');self.assertIn('pictures',result);self.assertIn('lease_information',result)
            self.assertIsNone(result['lease_information']['pdf']);self.assertEqual(len(result['asset_failures']),3)
            # Re-importing the exact source must not produce a duplicate home.
            with patch('services.robots_allowed',return_value=False):bond.import_page('test',page)
            self.assertEqual(len(store.load('test')['listings']),1);store.db.close()

if __name__=='__main__':unittest.main()
