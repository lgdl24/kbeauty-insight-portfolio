import tempfile, unittest, json
from pathlib import Path
from datetime import date,timedelta
from urllib.error import HTTPError
from strategy_market import refresh, approved_store_snapshot, wiki_rows, news_rows, week_stats
from import_reviews import evaluate, validate

class StrategyTests(unittest.TestCase):
    def test_fails_preserve_last_good_never_fabricate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'strategy.json'
            def good(u):
                if 'wikimedia' in u:
                    topic=u.split('/')[-4]
                    return {'items':[{'article':topic,'project':'en.wikipedia','timestamp':'2026120800','views':12}]}
                return {'timeline':[{'series':'Article Count','data':[{'date':'20261208T000000Z','value':2}]}]}
            r=refresh(p,good,lambda _:None,date(2026,12,9))
            self.assertTrue(all(v['rows'] for v in r['series'].values()))
            def fail(u):raise HTTPError(u,429,'limit',{},None)
            r2=refresh(p,fail,lambda _:None,date(2026,12,9))
            self.assertEqual(r2['status'],'ALL_FAILED')
            for k,v in r2['series'].items():
                self.assertEqual(v['rows'],r['series'][k]['rows']);self.assertIsNone(v['week']);self.assertEqual(v['error'],'HTTP 429')
    def test_complete_week_required(self):
        end=date(2026,12,8);rows=[dict(day=(end-timedelta(days=i)).isoformat(),value=1 if i<7 else 2) for i in range(14)]
        self.assertEqual(week_stats(rows,end)['change_pct'],-50.0)
        self.assertIsNone(week_stats(rows[:-1],end))
    def test_approval_and_robots_block_before_product_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'private.json';urls=[]
            def get(u,a):urls.append(u);return 'User-agent: *\nDisallow: /product/'
            with self.assertRaises(PermissionError):approved_store_snapshot(p,get,lambda _:None)
            self.assertFalse(urls)
            d=approved_store_snapshot(p,get,lambda _:None,True)
            self.assertEqual(len(urls),1);self.assertFalse(d['observations'])
    def test_import_server_returns_only_metrics_with_mock(self):
        rows=[dict(market='US',channel='TEST',product='Test',review_date='2025-01-01',text='Good texture',rating=5,label='긍정')]
        def mock(inputs,provider,budget_usd):
            self.assertNotIn('label',inputs[0]);self.assertEqual(budget_usd,.2)
            return ([dict(id='1',status='OK',sentiment='긍정',aspects=[],flags=[])],dict(cost_usd=.001))
        d=evaluate(rows,mock);self.assertEqual(d['label_accuracy'],1);self.assertNotIn('Good texture',json.dumps(d))
        with self.assertRaises(ValueError):validate([{**rows[0],'email':'example@example.com'}])
if __name__=='__main__':unittest.main()
