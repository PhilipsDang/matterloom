import unittest
from io import BytesIO

from docx import Document
import test_core as core
from matterloom.drafting import Drafts
from matterloom.review import Review, ConflictError


class DraftTests(unittest.TestCase):
    setUp = core.WorkspaceTests.setUp

    def fact(self, confirm=True):
        d = self.store.ingest(self.matter, core.PDF.name, core.PDF.read_bytes(), False)['document']
        r = Review(self.store)
        r.extract(self.matter, d['id'])
        f = next(f for f in r.facts(self.matter)['facts'] if f['current']['kind']=='amount')
        if confirm:
            f = r.edit(self.matter, f['id'], dict(f['current'], version=f['version'], status='confirmed', reviewer_note='模拟'))
        return f

    def run_action(self, action, **data):
        return Drafts(self.store).handle(self.matter, action, data)

    def test_pending_and_foreign_sources(self):
        f = self.fact(False)
        with self.assertRaises(ValueError):
            self.run_action('generate', version=0, fact_ids=[f['id']])
        f = self.fact()
        other = self.store.create_matter('另一个事项')
        with self.assertRaises(ValueError):
            Drafts(self.store).handle(other,'generate',dict(version=0,fact_ids=[f['id']]))

    def test_withdrawn_fact_blocks_export(self):
        f = self.fact()
        self.run_action('generate',version=0,fact_ids=[f['id']])
        Review(self.store).edit(self.matter,f['id'],dict(f['current'],version=f['version'],status='pending',reviewer_note=''))
        self.assertEqual(self.run_action('read')['stale'],[1])
        with self.assertRaises(ConflictError):
            self.run_action('export',version=1)

    def test_revisions_use_latest_saved_text_and_citations(self):
        f = self.fact()
        self.run_action('generate',version=0,fact_ids=[f['id']])
        body = self.run_action('read')['body']
        self.run_action('edit',version=1,body=body.replace('初稿','人工核对稿'))
        self.run_action('revise',version=2,instruction='把金额记录放在最前面')
        self.run_action('revise',version=3,instruction='新增待补充：付款凭证')
        doc=Document(BytesIO(self.run_action('export',version=4)))
        text=[p.text for p in doc.paragraphs]
        self.assertIn('人工核对稿',text[0])
        self.assertEqual(text[1],'金额记录')
        self.assertIn('待补充：付款凭证',text)
        self.assertTrue(any(core.PDF.name in t for t in text))
        self.run_action('revise',version=4,instruction='删除第1条')
        doc=Document(BytesIO(self.run_action('export',version=5)))
        self.assertNotIn('引用原文',[p.text for p in doc.paragraphs])

    def test_conflicts_bad_citations_and_unknown_requests_preserve_text(self):
        f = self.fact()
        self.run_action('generate',version=0,fact_ids=[f['id']])
        with self.assertRaises(ConflictError):
            self.run_action('edit',version=0,body='旧稿')
        with self.assertRaises(ValueError):
            self.run_action('edit',version=1,body='引用〔888〕')
        with self.assertRaises(ValueError):
            self.run_action('revise',version=1,instruction='编造付款记录')
        self.assertEqual(self.run_action('read')['version'],1)
