import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient

from app.rag.index import StudyIndex
from app.core.config import BACKEND_DIR
from app.services.answer import AskService, ReferenceExcerpt, TextbookExcerpt
from app.services.chat_model import (
    ChatModel, ChoiceAnswer, JudgmentAnswer, ModelAnswer, ModelError, QuizExplanation, ReferenceQuizExplanation,
)
from main import create_app


HIT = {
    "source": "教材.pdf",
    "chapter": "氨基酸",
    "pdf_page": 33,
    "page_label": "9",
    "chunk": 4,
    "extraction": "ocr",
    "text": "使氨基酸净电荷为零的 pH 称为等电点。",
    "distance": 0.2,
}


class GroundingTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock(spec=ChatModel)
        self.service = AskService(Path("unused"), self.model)
        self.model.generate.return_value = ModelAnswer(
            status="supported", answer="这个 pH 就是等电点。", quote="这里是模型改述",
            citation_ids=[1],
        )

    def test_paraphrase_cites_real_indexed_text(self):
        self.model.verify.return_value = True
        answer = self.service._supported_answer("这个 pH 叫什么？", self.model, [HIT])
        self.assertEqual(answer.citations[0].evidence, HIT["text"])
        self.assertEqual(answer.citations[0].pdf_page, 33)

    def test_valid_quote_cannot_support_an_unrelated_answer(self):
        self.model.generate.return_value.quote = "氨基酸净电荷为零的 pH"
        self.model.verify.return_value = False
        self.assertIsNone(self.service._supported_answer("运输速率？", self.model, [HIT]))

    def test_invalid_candidate_is_never_verified(self):
        self.model.generate.return_value.citation_ids = [2]
        self.assertIsNone(self.service._supported_answer("等电点是什么？", self.model, [HIT]))
        self.model.verify.assert_not_called()

    def test_selected_option_is_expanded_for_verification(self):
        self.model.choose.return_value = ChoiceAnswer(
            status="supported", choice="B", answer="该 pH 下氨基酸的净电荷为零。",
            quote="", citation_ids=[1],
        )
        self.model.verify.return_value = True
        question = "这种 pH 叫什么？\nＡ．中性点\nＢ．等电点"
        result = self.service._supported_answer(question, self.model, [HIT])
        self.assertTrue(result.answer.startswith("B. 等电点"))
        self.model.verify.assert_called_once_with(
            "这种 pH 叫什么？", "等电点。该 pH 下氨基酸的净电荷为零。", HIT["text"]
        )

    def test_adjacent_lookup_is_scoped_to_same_pdf_page(self):
        index = object.__new__(StudyIndex)
        index.collection = Mock()
        index.collection.get.return_value = {
            "metadatas": [{"chunk": 5}, {"chunk": 4}], "documents": ["同页后文", HIT["text"]],
        }
        self.assertEqual(index.adjacent_text(HIT), f"{HIT['text']}\n同页后文")
        predicates = index.collection.get.call_args.kwargs["where"]["$and"]
        self.assertIn({"source": "教材.pdf"}, predicates)
        self.assertIn({"pdf_page": 33}, predicates)
        self.assertIn({"chunk": {"$gte": 3}}, predicates)
        self.assertIn({"chunk": {"$lte": 5}}, predicates)

    def test_verdict_is_returned_with_verified_reason(self):
        self.model.judge.return_value = JudgmentAnswer(
            status="supported", verdict="错误", answer="等电点时的净电荷为零。",
            quote="", citation_ids=[1],
        )
        self.model.verify.return_value = True
        self.model.compare_assertion.return_value = "contradicted"
        result = self.service._supported_answer("判断该说法。\n等电点时净电荷不为零。", self.model, [HIT])
        self.assertEqual(result.answer, "错误。等电点时的净电荷为零。")

    def test_failed_single_chunk_can_use_verified_same_page_context(self):
        context = f"{HIT['text']}\n该页的相邻片段补足了依据。"
        self.model.verify.side_effect = [False, True]
        with patch.object(self.service, "_page_context", return_value=context):
            result = self.service._supported_answer("这个 pH 叫什么？", self.model, [HIT])
        self.assertEqual(result.citations[0].pdf_page, HIT["pdf_page"])
        self.assertEqual(result.citations[0].evidence, context)

    def test_judgment_checks_original_fact_before_explaining(self):
        self.model.compare_assertion.return_value = "contradicted"
        self.model.explain_evidence.return_value = "在等电点，氨基酸的净电荷为零。"
        self.model.verify_explanation.return_value = True
        result = self.service._compare_passages("等电点时氨基酸净电荷不为零。", self.model, [HIT])
        self.assertEqual(result.answer, "错误。在等电点，氨基酸的净电荷为零。")
        self.assertEqual(result.citations[0].evidence, HIT["text"])

    def test_unverified_judgment_explanation_uses_original_evidence(self):
        self.model.compare_assertion.return_value = "contradicted"
        self.model.explain_evidence.return_value = "未经教材确认的结论。"
        self.model.verify_explanation.return_value = False
        result = self.service._compare_passages("等电点时氨基酸净电荷不为零。", self.model, [HIT])
        self.assertEqual(result.answer, f"错误。教材依据是：{HIT['text']}")

    def test_blank_input_and_model_timeout(self):
        app = create_app()
        with TestClient(app) as client:
            self.assertEqual(client.post("/ask", json={"question": "  "}).status_code, 422)
            with patch.object(app.state.ask_service, "answer", side_effect=ModelError("超时", 504)):
                self.assertEqual(client.post("/ask", json={"question": "等电点？"}).status_code, 504)

    def test_quiz_returns_only_verified_explanation_and_printed_page(self):
        passage = HIT["text"] + "低于等电点时氨基酸带净正电荷。"
        index = object.__new__(StudyIndex)
        index.textbook = {"pdf_page_offset": 24, "last_printed_page": 720}
        index.excerpt = Mock(return_value=passage)
        self.service._index = index
        self.model.explain_quiz.return_value = QuizExplanation(
            answer="净电荷为零对应等电点。",
            answer_quote=HIT["text"],
            knowledge_points=[HIT["text"], "低于等电点时氨基酸带净正电荷。"],
            citation_ids=[1],
        )
        self.model.verify_quiz.side_effect = [True, False]
        app = create_app()
        app.state.ask_service = self.service
        payload = {
            "question": "净电荷为零时的 pH 是什么？", "type": "single",
            "options": {"A": "中性点", "B": "等电点"}, "correct": ["B"],
        }
        with TestClient(app) as client, patch.object(self.service, "_search") as search:
            search.return_value = [{**HIT, "page_label": "33"}, HIT]
            result = client.post("/explain", json=payload).json()
            self.assertEqual(result["status"], "answered")
            self.assertEqual(result["evidence"], {"printed_page": 9, "text": passage})
            self.assertEqual(len(result["knowledge_points"]), 2)
            self.model.explain_quiz.assert_called_once()
            self.assertEqual(self.model.explain_quiz.call_args.args[1], [passage])
            self.assertEqual(self.model.verify_quiz.call_args.args[2], result["knowledge_points"])
            self.assertEqual(self.model.verify_quiz.call_args.args[3], HIT["text"])
            rejected = client.post("/explain", json=payload).json()
            self.assertEqual(rejected["status"], "insufficient_evidence")
            self.assertIsNone(rejected["evidence"])
            self.assertEqual(rejected["knowledge_points"], [])
            self.model.explain_quiz.return_value.knowledge_points[1] = "低于等电点时氨基酸带净负电荷。"
            self.assertEqual(client.post("/explain", json=payload).json()["status"], "insufficient_evidence")
            self.assertEqual(self.model.verify_quiz.call_count, 2)
            self.assertEqual(client.post("/explain", json={**payload, "correct": ["C"]}).status_code, 422)

    def test_elution_uses_textbook_order_and_calculates_the_correct_extreme(self):
        source = (BACKEND_DIR / "textbook-excerpts/page-087.txt").read_text(encoding="utf-8").strip()
        evidence = TextbookExcerpt(printed_page=87, text=source)
        last = "下须蛋白质通过凝胶过滤层析柱时，最后被洗脱的是（）"
        first = last.replace("最后", "最先")
        options = {"A": "蛋白质甲(Mr:40000)", "B": "蛋白质乙（Mr:5700)", "C": "蛋白质丙(Mr:35000)"}
        explain = self.service._explain_elution_order
        result = explain(last, options, ["B"], "single", [evidence])
        self.assertEqual(result.evidence, evidence)
        self.assertIn("蛋白质乙的相对分子质量最小（5700）", result.answer)
        self.assertEqual(len(result.knowledge_points), 3)
        result = explain(first, options, ["A"], "single", [evidence])
        self.assertIn("蛋白质甲的相对分子质量最大（40000）", result.answer)
        self.assertEqual(explain(last, options, ["A"], "single", [evidence]).status, "insufficient_evidence")
        self.assertIsNone(explain(last, options, ["B"], "single", []))

    def test_quiz_uses_supplements_only_after_textbook_evidence_is_insufficient(self):
        points = [HIT["text"], "低于等电点时氨基酸带净正电荷。"]
        textbook = TextbookExcerpt(printed_page=9, text="这一页仅提到等电点。")
        supplement = ReferenceExcerpt(title="辅导讲义", printed_page=10, text="".join(points))
        self.model.explain_quiz.return_value = QuizExplanation(
            answer="净电荷为零对应等电点。",
            answer_quote=points[0],
            knowledge_points=points,
            citation_ids=[1],
        )
        self.model.explain_reference.return_value = ReferenceQuizExplanation(
            answer="净电荷为零对应等电点。", citation_ids=[1], point_ids=[1, 2]
        )
        self.model.verify_quiz.return_value = True
        with (
            patch.object(self.service, "_search", return_value=[]),
            patch.object(self.service, "_quiz_passages", return_value=[textbook]) as primary,
            patch.object(self.service, "_reference_passages", return_value=[supplement]) as fallback,
        ):
            options = {"A": "中性点", "B": "等电点"}
            result = self.service.explain_quiz("净电荷为零时的 pH 是什么？", options, ["B"], "single")
            self.assertEqual(result.status, "answered")
            self.assertEqual(result.knowledge_points, points)
            self.assertEqual(result.model_dump()["evidence"]["title"], supplement.title)
            self.assertEqual(result.model_dump()["evidence"]["printed_page"], 10)
            fallback.assert_called_once()
            fallback.reset_mock()
            primary.return_value = [TextbookExcerpt(printed_page=9, text=supplement.text)]
            result = self.service.explain_quiz("净电荷为零时的 pH 是什么？", options, ["B"], "single")
            self.assertEqual(result.model_dump()["evidence"], {"printed_page": 9, "text": supplement.text})
            fallback.assert_not_called()

    def test_reference_points_must_include_queried_quantity_names(self):
        stem = "酶的竞争性抑制改变哪些动力学参数？"
        answer = "Vmax不变，Km增大"
        passage = ReferenceExcerpt(
            title="辅导讲义", printed_page=32,
            text="Vmax 不变，Km 增大。增加底物浓度可以解除竞争性抑制。抑制剂和底物竞争酶的结合部位。",
        )
        self.model.explain_reference.return_value = ReferenceQuizExplanation(
            answer=answer, citation_ids=[1], point_ids=[2, 3]
        )
        result = self.service._verify_reference_passages(stem, [passage], self.model, stem, answer)
        self.assertIsNone(result)
        self.model.verify_quiz.assert_not_called()

    def test_upstream_timeout_translates_to_model_error(self):
        with patch("httpx.Client.post", side_effect=httpx.ReadTimeout("upstream timeout")):
            fake_settings = Mock(llm_base_url="http://127.0.0.1:18082/v1", llm_api_key=None)
            fake_settings.llm_model = "qwen-local"
            with self.assertRaises(ModelError) as caught:
                ChatModel(fake_settings).generate("等电点？", [HIT])
            self.assertEqual(caught.exception.status_code, 504)


if __name__ == "__main__":
    unittest.main()
