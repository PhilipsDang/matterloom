import json
import tempfile
import unittest
from unittest.mock import patch

import test_core as core
from matterloom import extraction as ex, retrieval
from matterloom.qa import QA, ModelAnswer, validate_citations
from matterloom.review import ConflictError
from matterloom.store import Store


class QATests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.store=Store(self.temp.name); self.matter=self.store.create_matter("问答测试")
        self.qa=QA(self.store)

    def ingest(self,path=core.PDF,matter=None):
        return self.store.ingest(matter or self.matter,path.name,path.read_bytes(),False)["document"]

    def ask(self,question="合同总价是多少？",**kwargs):
        return self.qa.ask(self.matter,{"question":question,**kwargs})

    def model(self,messages):
        self.sent=json.loads(messages[1]["content"])
        source=self.sent["sources"][0]
        return json.dumps({"status":"supported","claims":[{"text":"引用所示的记录。","citations":[{"source_id":source["source_id"],"quote":source["text"]}]}],"missing_information":[]}),"mock-returned-model"

    def test_empty_matter_abstains_and_persists(self):
        answer=self.ask()
        self.assertEqual(answer["payload"]["status"],"insufficient")
        self.assertFalse(answer["payload"]["claims"])
        self.assertEqual(self.qa.history(self.matter)["answers"][0]["id"],answer["id"])

    def test_local_mode_never_calls_model_and_keeps_exact_quotes(self):
        self.ingest()
        with patch.object(ex,"glm_completion") as call:
            answer=self.ask()
        call.assert_not_called()
        self.assertEqual(answer["payload"]["status"],"evidence_only")
        for c in answer["payload"]["claims"]:
            for e in c["citations"]:
                unit=next(u for u in self.store.units(self.matter,e["document_id"]) if u["id"]==e["unit_id"])
                self.assertIn(e["quote"],unit["text"])

    def test_matter_search_does_not_return_other_matters(self):
        other=self.store.create_matter("另一个事项")
        doc=self.ingest(matter=other)
        self.assertFalse(self.qa.search(self.matter,"合同总价")['sources'])
        self.assertTrue(self.qa.search(other,"合同总价")['sources'])
        with self.assertRaises(LookupError): self.qa.history("f"*32)

    def test_scan_is_reported_as_unavailable(self):
        self.ingest(core.SCAN)
        answer=self.ask("送货签收时间？")
        self.assertEqual(answer["payload"]["status"],"insufficient")
        self.assertEqual(answer["payload"]["retrieval"]["coverage"]["searchable_documents"],0)
        self.assertEqual(len(answer["payload"]["retrieval"]["coverage"]["unavailable"]),1)

    def test_local_legal_judgment_abstains_even_with_matches(self):
        self.ingest()
        answer=self.ask("设备合同起诉能否胜诉，应承担法律责任吗？")
        self.assertTrue(answer["payload"]["retrieval"]["sources"])
        self.assertEqual(answer["payload"]["status"],"insufficient")

    def test_table_neighbors_keep_labels_and_amount_separate(self):
        self.ingest(core.DOCX)
        result=self.qa.search(self.matter,"账面差额60,000元")
        self.assertTrue(any(s["text"]=="60,000元" for s in result["sources"]))
        self.assertTrue(any(s["text"]=="账面差额" for s in result["sources"]))
        self.assertTrue(all(s["page_number"] is None for s in result["sources"]))
        rows=[s["locator"].split("行")[0] for s in result["sources"] if not s["context_only"] and s["locator"].startswith("表格")]
        self.assertEqual(len(rows),len(set(rows)))
        answer=self.ask("账面差额60,000元")
        self.assertTrue(any(c["text"]=="60,000元" for c in answer["payload"]["claims"]))

    def test_numeric_normalization_does_not_modify_quoted_original(self):
        self.ingest(core.DOCX)
        self.assertIn("60000",retrieval.tokens("６０，０００元"))
        sources=self.qa.search(self.matter,"60000")['sources']
        self.assertTrue(any(s["text"]=="60,000元" for s in sources))

    def test_long_page_tail_is_searchable_and_bounded(self):
        doc=self.ingest()
        with self.store.db() as db:
            db.execute("UPDATE units SET text=? WHERE document_id=? AND sequence=1",("背景文字"*1000+"独特尾部证据XYZ991",doc["id"]))
        result=self.qa.search(self.matter,"XYZ991")
        self.assertTrue(any("XYZ991" in s["text"] and s["start"]>0 for s in result["sources"]))
        self.assertLessEqual(len(result["sources"]),16)
        self.assertLessEqual(sum(len(s["text"]) for s in result["sources"]),9000)

    def test_quotes_must_belong_to_selected_passage_and_source(self):
        self.ingest()
        sources=self.qa.search(self.matter,"合同总价")['sources']
        for reference in ({"source_id":"foreign","quote":sources[0]["text"]}, {"source_id":sources[0]["source_id"],"quote":"伪造不存在的文字"}):
            with self.assertRaises(ValueError): validate_citations({"claims":[{"text":"结论","citations":[reference]}]},sources)

    def test_every_model_claim_requires_citations_and_status_is_consistent(self):
        for raw in [
            {"status":"supported","claims":[],"missing_information":[]},
            {"status":"insufficient","claims":[],"missing_information":[]},
            {"status":"partial","claims":[],"missing_information":["缺少记录"]},
            {"status":"supported","claims":[{"text":"猜测","citations":[]}],"missing_information":[]}]:
            with self.assertRaises(ValueError): ex.validate(ModelAnswer,raw)

    def test_strict_question_validation(self):
        for data in [{"question":" "},{"question":"x"*1001},{"question":"正常问题","mode":"other"},{"question":"正常问题","allow_external":"true"},{"question":"正常问题","extra":"bad"}]:
            with self.assertRaises(ValueError): self.qa.ask(self.matter,data)

    def test_glm_requires_explicit_consent_without_network_call(self):
        with patch.object(ex,"glm_completion") as call:
            with self.assertRaisesRegex(ValueError,"同意"): self.ask(mode="glm")
        call.assert_not_called()

    @patch.dict("os.environ",{"GLM_API_KEY":"", "MATTERLOOM_GLM_MODEL":""})
    def test_glm_requires_configuration(self):
        with self.assertRaisesRegex(ValueError,"配置"): self.ask(mode="glm",allow_external=True)

    @patch.dict("os.environ",{"GLM_API_KEY":"test-key-never-save", "MATTERLOOM_GLM_MODEL":"mock-requested-model"})
    def test_model_receives_only_current_question_and_selected_matter_sources(self):
        self.ingest()
        other=self.store.create_matter("机密事项")
        self.ingest(core.ROOT/"samples/employment/B01_劳动合同.pdf",other)
        self.ask("先前问题不会发送？")
        with patch.object(ex,"glm_completion",side_effect=self.model) as call:
            answer=self.ask(mode="glm",allow_external=True)
        self.assertEqual(call.call_count,1)
        self.assertEqual(set(self.sent),{"question","sources","coverage"})
        sent=json.dumps(self.sent,ensure_ascii=False)
        for forbidden in ("林澄","先前问题","test-key-never-save","expected_answer"):
            self.assertNotIn(forbidden,sent)
        self.assertEqual(answer["payload"]["requested_model"],"mock-requested-model")
        self.assertEqual(answer["payload"]["returned_model"],"mock-returned-model")
        self.assertNotIn("test-key-never-save",json.dumps(answer))

    @patch.dict("os.environ",{"GLM_API_KEY":"test-only", "MATTERLOOM_GLM_MODEL":"mock"})
    def test_incomplete_corpus_downgrades_supported_model_answer(self):
        self.ingest(); self.ingest(core.SCAN)
        with patch.object(ex,"glm_completion",side_effect=self.model): answer=self.ask(mode="glm",allow_external=True)
        self.assertEqual(answer["payload"]["status"],"partial")
        self.assertTrue(answer["payload"]["missing_information"])
        self.assertNotIn(core.SCAN.name,json.dumps(self.sent,ensure_ascii=False))

    @patch.dict("os.environ",{"GLM_API_KEY":"test-only", "MATTERLOOM_GLM_MODEL":"mock"})
    def test_invalid_model_response_is_saved_as_error_not_abstention(self):
        self.ingest()
        invalid=["not json",json.dumps({"status":"supported","claims":[{"text":"猜测","citations":[{"source_id":"unknown","quote":"假原文"}]}],"missing_information":[]})]
        for response in invalid:
            with patch.object(ex,"glm_completion",return_value=(response,"mock")):
                answer=self.ask(mode="glm",allow_external=True)
            self.assertEqual(answer["payload"]["status"],"error")
            self.assertFalse(answer["payload"]["claims"])
        self.assertEqual(len(self.qa.history(self.matter)["answers"]),2)

    @patch.dict("os.environ",{"GLM_API_KEY":"test-only", "MATTERLOOM_GLM_MODEL":"mock"})
    def test_service_failure_is_not_retried(self):
        self.ingest()
        with patch.object(ex,"glm_completion",side_effect=ValueError("模型服务超时")) as call:
            answer=self.ask(mode="glm",allow_external=True)
        self.assertEqual(call.call_count,1)
        self.assertEqual(answer["payload"]["status"],"error")

    @patch.dict("os.environ",{"GLM_API_KEY":"test-only", "MATTERLOOM_GLM_MODEL":"mock"})
    def test_corpus_change_while_model_runs_discards_answer(self):
        self.ingest()
        def changing(messages):
            self.ingest(core.DOCX)
            return self.model(messages)
        with patch.object(ex,"glm_completion",side_effect=changing): answer=self.ask(mode="glm",allow_external=True)
        self.assertFalse(answer["sources_current"])
        self.assertEqual(answer["payload"]["status"],"error")
        self.assertFalse(answer["payload"]["claims"])

    def test_upload_invalidates_history_and_next_search_sees_new_document(self):
        self.ingest(); answer=self.ask()
        doc=self.ingest(core.DOCX)
        self.assertFalse(self.qa.history(self.matter)["answers"][0]["sources_current"])
        self.assertTrue(any(s["document_id"]==doc["id"] for s in self.qa.search(self.matter,"账面差额60000")['sources']))
        self.assertEqual(self.qa.history(self.matter)["answers"][0]["payload"],answer["payload"])

    def test_reparse_marks_old_qa_snapshot_stale(self):
        doc=self.ingest(); self.ask()
        with self.store.db() as db: db.execute("UPDATE units SET text=text || '更新' WHERE document_id=?",(doc["id"],))
        self.assertFalse(self.qa.history(self.matter)["answers"][0]["sources_current"])

    def test_feedback_persists_conflicts_and_cannot_cross_matters(self):
        answer=self.ask(); other=self.store.create_matter("其他")
        data={"version":1,"label":"retrieval_error","note":"漏掉第二笔付款"}
        with self.assertRaises(LookupError): self.qa.feedback(other,answer["id"],data)
        saved=self.qa.feedback(self.matter,answer["id"],data)
        self.assertEqual(saved["version"],2)
        with self.assertRaises(ConflictError): self.qa.feedback(self.matter,answer["id"],data)
        reopened=QA(Store(self.temp.name)).history(self.matter)["answers"][0]
        self.assertEqual(reopened["feedback"]["note"],data["note"])

    def test_upgrade_adds_qa_table_without_losing_existing_documents(self):
        doc=self.ingest()
        with self.store.db() as db: db.execute("DROP TABLE qa_answers")
        reopened=Store(self.temp.name)
        self.assertEqual(reopened.document(self.matter,doc["id"])["name"],core.PDF.name)
        self.assertFalse(QA(reopened).history(self.matter)["answers"])

    def test_history_returns_latest_thirty_without_deleting_older_records(self):
        for i in range(32): self.ask(f"问题{i}")
        self.assertEqual(len(self.qa.history(self.matter)["answers"]),30)
        with self.store.db() as db: self.assertEqual(db.execute("SELECT count(*) FROM qa_answers").fetchone()[0],32)


class QAHTTPTests(unittest.TestCase):
    setUp=core.HTTPContractTests.setUp
    request=core.HTTPContractTests.request

    def test_qa_search_history_feedback_and_asset_routes(self):
        self.store.ingest(self.matter,core.PDF.name,core.PDF.read_bytes(),False)
        base=f"/api/matters/{self.matter}"
        status,body=self.request("POST",base+"/qa",json.dumps({"question":"合同总价是多少？"}).encode())
        self.assertEqual(status,201); answer=json.loads(body)["answer"]
        self.assertEqual(self.request("GET",base+"/qa")[0],200)
        self.assertEqual(self.request("POST",base+"/search",b'{"question":"100000"}')[0],200)
        feedback=json.dumps({"version":1,"label":"useful","note":"接口测试"}).encode()
        self.assertEqual(self.request("POST",base+f"/qa/{answer['id']}/feedback",feedback)[0],200)
        self.assertEqual(self.request("POST",base+f"/qa/{answer['id']}/feedback",feedback)[0],409)
        self.assertEqual(self.request("GET","/qa.js")[0],200)

    def test_invalid_questions_and_cross_matter_feedback_are_rejected(self):
        base=f"/api/matters/{self.matter}"
        self.assertEqual(self.request("POST",base+"/qa",b'{"question":"x"}')[0],400)
        answer=QA(self.store).ask(self.matter,{"question":"测试问题"})
        other=self.store.create_matter("另一个")
        data=b'{"version":1,"label":"useful"}'
        self.assertEqual(self.request("POST",f"/api/matters/{other}/qa/{answer['id']}/feedback",data)[0],404)


if __name__=="__main__": unittest.main()
