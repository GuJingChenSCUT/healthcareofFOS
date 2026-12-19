import json
import tempfile
from pathlib import Path
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import policy, wire
from backend.authority import Store, Verified
from backend.integration import build
from backend.local_help import explain


class FiveLayerTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = 16*3600 - 5
        self.store = Store(Path(folder.name)/'qa.db', clock=lambda: self.now)
        self.session = self.store.bind(Verified('sim','first','device',self.now+600))
        self.client = TestClient(build(self.store,examples=True))
        self.addCleanup(self.client.close)
        self.client.headers.update({'Authorization':'Bearer '+self.session,'X-Device':'device'})

    def snapshot(self):
        r = self.client.get('/ledger')
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.headers['content-type'].startswith('text/event-stream'))
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertEqual(r.headers['X-Accel-Buffering'],'no')
        self.assertEqual(len(r.text.split('\n')),4)
        self.assertTrue(r.text.startswith('event: ledger\ndata: '))
        return json.loads(r.text.splitlines()[1][6:])

    def grant(self,text):
        n=self.client.post('/turn',json=dict(kind='text')).json()['turn']
        return self.client.post('/decision',json=dict(original=text,edited=text,turn=n)).json()

    def finish(self,text):
        card = self.grant(text)
        self.assertEqual(card['status'],'card')
        data = dict(confirmed=True,event=uuid4().hex,decision=card['decision'])
        a = self.client.post('/finish',json=data)
        self.assertEqual(a.status_code,200)
        self.assertEqual(a.json(),self.client.post('/finish',json=data).json())
        return data

    def test_three_engines_ledger_day_and_reversal(self):
        self.assertEqual(self.snapshot()['curve'],[])
        one=self.finish('我总忘记喝水')
        self.finish('我今天坐了一下午')
        self.finish('我睡前总刷手机')
        ledger=self.snapshot()
        self.assertEqual(ledger['today'],dict(nut=1,mov=1,rec=1))
        self.assertEqual((ledger['count'],ledger['cells'],ledger['curve']),(3,1,[1,2,3]))
        with self.store.transaction() as db:
            owner=self.store.auth(db,self.session,'device')['owner']
        self.store.correct(owner,one['event'],uuid4().hex,lambda *a:True)
        self.assertEqual(self.snapshot()['today']['nut'],0)
        self.now+=10
        ledger=self.snapshot()
        self.assertEqual(ledger['today'],dict(nut=0,mov=0,rec=0))
        self.assertEqual((ledger['count'],ledger['cells'],ledger['curve']),(2,0,[1,2,3,2]))

    def test_only_clear_intent_can_receive_general_card(self):
        r = self.grant('我想做一件小事')
        self.assertEqual((r['status'],r['reference'],r['engine']),('card','通用','rec'))
        self.assertNotIn('code',r)
        self.assertNotIn('pattern',r)
        self.assertEqual(self.grant('说不清')['status'],'clarify')
        for q in ['我不想做任务','如果我想做一件小事','我妈妈想做一件小事','我想做一件小事，突然胸痛','我想做一件小事，医嘱禁止负重']:
            self.assertNotEqual(policy.select(q)['status'],'card')
        self.assertEqual(self.snapshot()['count'],0)

    def test_local_help_only_explains_the_ledger(self):
        self.assertIn('每完成三件',explain('亮格'))
        self.assertIn('不表示健康水平',explain('曲线'))
        self.assertEqual(explain('xyz'),'')
        self.assertEqual(self.snapshot()['curve'],[])

    def test_ledger_denies_other_device_and_departure(self):
        self.assertEqual(self.client.get('/ledger',headers={'X-Device':'new'}).status_code,401)
        self.assertEqual(self.client.post('/logout',json={}).status_code,204)
        self.assertEqual(self.client.get('/ledger').status_code,401)

    def test_changed_display_never_selects_a_rule(self):
        a=self.grant('我总忘记喝水')
        b=self.grant('睡前总刷手机')
        self.assertTrue(a['reference'].startswith('示例 · KE-'))
        self.assertNotEqual(a['reference'],b['reference'])
        with self.assertRaises(ValueError):
            wire.Action(**(a | dict(reference='KE-123')))
        self.assertNotEqual(self.client.post('/finish',json=dict(
            decision=a['decision'],event=uuid4().hex,confirmed=True)).status_code,200)
        self.assertEqual(self.snapshot()['count'],0)


    def test_rule_before_wording_and_recheck_after_delay(self):
        import httpx
        traces = []
        def choose(request):
            traces.append(request.content)
            self.store.start(self.session,"device","cancel")
            return httpx.Response(200,content=b'{"pick":2}')
        with TestClient(build(self.store,examples=True,transport=httpx.MockTransport(choose))) as c:
            c.headers.update({'Authorization':'Bearer '+self.session,'X-Device':'device'})
            def ask(text):
                n=c.post('/turn',json=dict(kind='text')).json()['turn']
                return c.post('/decision',json=dict(original=text,edited=text,turn=n))
            self.assertEqual(ask('我总忘记喝水').status_code,409)
            self.assertEqual(ask('突然胸痛').json()['status'],'urgent')
        self.assertEqual(traces,[b'{"template_ids":[0,1,2]}'])
        self.assertEqual(self.snapshot()['count'],0)
