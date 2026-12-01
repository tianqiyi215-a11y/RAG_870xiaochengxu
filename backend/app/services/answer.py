from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Literal
from unicodedata import normalize

from pydantic import BaseModel, Field

from app.rag.references import CATALOG, ReferenceDocument, read_references
from app.services.chat_model import ChatModel

if TYPE_CHECKING:
    from app.rag.index import SearchHit, StudyIndex

OCR_SPACING = re.compile(r"[\s,。;:]+")
OCR_CONTENT = re.compile(r"[^\s,。;:]")
OPTION_LINE = re.compile(r"(?m)^[ \t]*([A-EＡ-Ｅ])[.．、:：][ \t]*")
BARE_VERDICT = re.compile(r"^(?:正确|错误|对|错|不正确|是|否)[。！!]?$")
JUDGMENT_HEADER = re.compile(r"^判断[^\n]*\n")
PROPERTY_ASSERTION = re.compile(r"^(.+?(?:方向|位置|数目|数量))\s*(?:是|为|均为|都为)")
CHAIN_QUANTITY = re.compile(r"(?:的)?(?:一条|另一条|两条)(?:新|母|子)?链")
OCR_SENTENCE = re.compile(r"(?<=[。！？；])")
TERM_RUN = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")
REVIEWED_DISTANCE_MARGIN = 0.07
ELUTION_ORDER = re.compile(
    r"(?:下列|下须|以下|这些|各)?\s*蛋白质通过凝胶过滤层析柱时[，,]\s*"
    r"(最先|首先|最早|最后|最晚)(?:被)?(?:洗脱|流出)(?:出来)?的是[\s()（）？?。]*"
)
RELATIVE_MASS = re.compile(r"(.+?)\s*\(\s*M\s*r\s*:\s*(\d+(?:\.\d+)?)\s*\)", re.IGNORECASE)
REFERENCE_POINT_BREAK = re.compile(
    r"(?<=[。！？；])|\n{2,}|\n(?=[ \t]*(?:[①-⑳☞【]|[（(]?\d{1,3}[.、)）]|\S{2,10}[ \t]+[A-Za-z]\b))"
)
REFERENCE_VALUE = re.compile(r"(?<![A-Za-z])[A-Za-z][A-Za-z0-9]{1,}(?=\s*(?:增[大加]|减[小少]|不变|升高|降低|[↑↓=]))")
REFERENCE_POINTER = re.compile(
    r"(?:根据|按照|依据)\s*资料\s*\d+(?:\s*的?\s*片段\s*\d+)?[，,：:]?\s*"
    r"|资料\s*\d+(?:\s*的?\s*片段\s*\d+)?\s*(?:中|里)?\s*(?:提到|指出|表明)[：:]?\s*"
)

MOCK_ANSWERS = {
    "什么是氨基酸的等电点，等电点时净电荷是多少": (
        "等电点是氨基酸平均净电荷为零时的 pH。",
        ("等电点", "净电荷", "为零"),
    ),
    "蛋白质二级结构由什么作用稳定": (
        "蛋白质二级结构主要由多肽主链之间的氢键稳定。",
        ("二级结构", "主链", "氢键"),
    ),
    "α螺旋的主链氢键连接相隔几个残基": (
        "α 螺旋中，第 n 位残基主链的羰基氧与第 n+4 位残基主链的酰胺氢形成氢键。",
        ("螺旋", "羰基", "氢键", "n+4"),
    ),
}


class Citation(BaseModel):
    source: str
    chapter: str | None = None
    pdf_page: int | None = None
    page_label: str | None = None
    chunk: int
    evidence: str | None = None


class AnswerResult(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    mode: Literal["mock", "llm"] = "mock"
    answer: str
    citations: list[Citation]


class TextbookExcerpt(BaseModel):
    printed_page: int
    text: str


class ReferenceExcerpt(BaseModel):
    title: str
    printed_page: int | None = None
    text: str


class QuizExplanationResult(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    answer: str = ""
    evidence: TextbookExcerpt | ReferenceExcerpt | None = None
    knowledge_points: list[str] = Field(default_factory=list)


class AskService:
    def __init__(
        self, persist_dir: Path, model: ChatModel | None = None, *, reference_dir: Path | None = None
    ) -> None:
        self.persist_dir = persist_dir
        self.model = model
        self.reference_dir = reference_dir
        self._index: StudyIndex | None = None
        self._reference_index: StudyIndex | None = None
        self._references: dict[str, ReferenceDocument] = {}
        self._lock = Lock()

    def answer(self, question: str) -> AnswerResult:
        if self.model is not None:
            return self._generate_answer(question, self.model)

        case = MOCK_ANSWERS.get(question.rstrip("？?。"))
        if case is not None:
            answer, terms = case
            for hit in self._search(question):
                evidence = "".join(hit["text"].split()).lower()
                if all(term in evidence for term in terms):
                    return AnswerResult(
                        status="answered",
                        answer=answer,
                        citations=[Citation.model_validate(hit)],
                    )

        return AnswerResult(
            status="insufficient_evidence",
            answer="当前模拟验收范围内没有找到可用于回答的依据。",
            citations=[],
        )

    def explain_quiz(
        self, question: str, options: dict[str, str], correct: list[str], question_type: str
    ) -> QuizExplanationResult:
        if self.model is None:
            return QuizExplanationResult(status="insufficient_evidence")

        stem = re.sub(r"^【[^】\n]+】\s*", "", question).strip() or question
        option_lines = "\n".join(f"{key}. {value}" for key, value in options.items())
        correct_options = "；".join(f"{key}. {options[key]}" for key in correct)
        task = (
            f"题型：{question_type}\n题干：{stem}\n选项：\n{option_lines}"
            f"\n题库答案：{correct_options}"
        )
        if question_type == "judge":
            query = f"判断下列说法是否正确\n{stem}"
        else:
            query = f"{stem}\n{option_lines}"
        hits = self._search(query, limit=4, exam_context=True)
        passages = self._quiz_passages(hits)
        elution = self._explain_elution_order(stem, options, correct, question_type, passages)
        if elution is not None:
            return elution
        if result := self._verify_quiz_passages(task, passages, self.model):
            return result
        reference_query = stem if question_type == "judge" else f"{stem}\n{correct_options}"
        supplements = self._reference_passages(stem, reference_query)
        return self._verify_reference_passages(task, supplements, self.model, stem, correct_options) or QuizExplanationResult(
            status="insufficient_evidence"
        )

    def _verify_quiz_passages(
        self, task: str, passages: list[TextbookExcerpt], model: ChatModel
    ) -> QuizExplanationResult | None:
        if not passages:
            return None
        generated = model.explain_quiz(task, [passage.text for passage in passages])
        number = generated.citation_ids[0] if generated.citation_ids else 0
        answer = generated.answer.strip()
        points = [point.strip() for point in generated.knowledge_points]
        if not answer or not 1 <= number <= len(passages) or not 2 <= len(points) <= 3:
            return None
        evidence = passages[number - 1]
        quote = generated.answer_quote.strip()
        source = self._quote_key(evidence.text)
        point_keys = {self._quote_key(point) for point in points}
        quoted = {self._quote_key(quote), *point_keys}
        if (
            len(point_keys) == len(points)
            and all(len(part) >= 8 and part in source for part in quoted)
            and model.verify_quiz(task, answer, points, quote)
        ):
            return QuizExplanationResult(
                status="answered", answer=answer, evidence=evidence, knowledge_points=points
            )
        return None

    def _verify_reference_passages(
        self, task: str, passages: list[ReferenceExcerpt], model: ChatModel, stem: str, correct_options: str
    ) -> QuizExplanationResult | None:
        terms = {term.lower() for term in REFERENCE_VALUE.findall(normalize("NFKC", correct_options))}
        topic_terms = self._term_pairs(f"{stem} {correct_options}")
        candidates = []
        for passage in passages:
            fragments = {}
            for part in REFERENCE_POINT_BREAK.split(passage.text):
                text = " ".join(part.split())
                key = self._quote_key(text)
                if len(key) >= 8 and len(text) <= 230 and re.search(r"[。！？；:：↑↓=（）()]", text):
                    fragments.setdefault(key, text)
            if len(fragments) >= 2 and all(term in "".join(fragments) for term in terms):
                ranked = sorted(
                    fragments,
                    key=lambda key: (sum(term in key for term in terms), len(topic_terms & self._term_pairs(fragments[key]))),
                    reverse=True,
                )
                candidates.append((passage, [fragments[key] for key in ranked[:8]]))
        if not candidates:
            return None

        generated = model.explain_reference(task, [points for _, points in candidates])
        number = generated.citation_ids[0] if generated.citation_ids else 0
        answer = REFERENCE_POINTER.sub("", generated.answer).strip()
        if not answer or not 1 <= number <= len(candidates):
            return None
        passage, fragments = candidates[number - 1]
        ids = list(dict.fromkeys(generated.point_ids))
        if len(ids) != 2 or not all(1 <= i <= len(fragments) for i in ids):
            return None
        points = [fragments[i - 1] for i in ids]
        quote = "\n".join(points)
        if (
            not all(term in self._quote_key(quote) for term in terms)
            or re.search(r"(?:资料|片段)\s*\d", answer)
            or not model.verify_quiz(task, answer, points, quote)
        ):
            return None
        return QuizExplanationResult(
            status="answered", answer=answer, evidence=passage, knowledge_points=points
        )

    def _reference_passages(self, stem: str, query: str) -> list[ReferenceExcerpt]:
        from chromadb.errors import ChromaError

        from app.rag.index import StudyIndex

        if self.reference_dir is None:
            return []
        try:
            with self._lock:
                if self._reference_index is None:
                    marker = self.reference_dir / CATALOG
                    if not marker.is_file() or not (self.reference_dir / "chroma.sqlite3").is_file():
                        return []
                    self._references = read_references(marker)
                    self._reference_index = StudyIndex(self.reference_dir)
                if not self._references:
                    return []
                index = self._reference_index
                scope = {"source": {"$in": list(self._references)}}
                hits = index.search(stem, limit=8, where=scope)
                if query != stem:
                    hits.extend(index.search(query, limit=6, where=scope))
                    hits.sort(key=lambda hit: hit["distance"])
                passages = {}
                for hit in hits:
                    page = hit.get("pdf_page")
                    if page is None or hit.get("extraction") is None:
                        continue
                    reference = self._references[hit["source"]]
                    printed = reference.printed_page(page)
                    if not reference.first_pdf_page <= page <= reference.last_pdf_page:
                        continue
                    if printed is not None and hit.get("page_label") != str(printed):
                        continue
                    key = (hit["source"], page)
                    if key not in passages:
                        passages[key] = ReferenceExcerpt(title=reference.title, printed_page=printed, text=index.excerpt(hit))
                    if len(passages) == 3:
                        break
                return list(passages.values())
        except ChromaError as exc:
            raise RuntimeError("补充资料索引读取失败。") from exc

    @staticmethod
    def _quote_key(text: str) -> str:
        return "".join(
            char.lower() for char in normalize("NFKC", text)
            if char.isalnum() or char in "+-−=<>→←↑↓↔⇌±·×÷/%≤≥′'."
        )

    @staticmethod
    def _explain_elution_order(
        stem: str, options: dict[str, str], correct: list[str], question_type: str,
        passages: list[TextbookExcerpt],
    ) -> QuizExplanationResult | None:
        # Apply the reviewed rule only to a straightforward comparison of stated relative masses.
        order = ELUTION_ORDER.fullmatch(stem)
        if question_type != "single" or order is None:
            return None
        masses = {}
        for key, option in options.items():
            match = RELATIVE_MASS.fullmatch(normalize("NFKC", option))
            if match is None:
                return None
            masses[key] = (match[1].strip(), Decimal(match[2]))

        evidence = next((
            passage for passage in passages
            if passage.printed_page == 87
            and "分子形状也起一定作用" in passage.text
            and "大分子无法进入凝胶颗粒的内部" in passage.text
            and "小分子则能自由出入凝胶颗粒内部" in passage.text
            and "花费更长的时间流过柱床" in passage.text
        ), None)
        if evidence is None:
            return None

        last = order[1] in {"最后", "最晚"}
        extreme = min if last else max
        target = extreme(mass for _, mass in masses.values())
        matching = [key for key, (_, mass) in masses.items() if mass == target]
        if len(matching) != 1 or correct != matching:
            return QuizExplanationResult(status="insufficient_evidence")

        key = matching[0]
        name, mass = masses[key]
        if last:
            reason = "小分子能进入凝胶颗粒的孔道，在柱内经过的路径较长，因此较晚洗脱。"
            application = f"按题给数据比较，{name}的相对分子质量最小（{mass}），因此最后被洗脱。"
        else:
            reason = "大分子进不了凝胶颗粒的孔道，沿颗粒间的缝隙走较短的路径，因此较早洗脱。"
            application = f"按题给数据比较，{name}的相对分子质量最大（{mass}），因此最先被洗脱。"
        return QuizExplanationResult(
            status="answered", answer=reason + application, evidence=evidence,
            knowledge_points=[
                "凝胶过滤层析主要按分子大小分离，分子形状也会影响分离。",
                "大分子被排阻在凝胶颗粒外，经颗粒间的缝隙较快流出。",
                "小分子能进出凝胶颗粒内部，路径更长，在柱内停留更久。",
            ],
        )

    def _quiz_passages(self, hits: list[SearchHit]) -> list[TextbookExcerpt]:
        from chromadb.errors import ChromaError

        if self._index is None:
            return []
        passages = {}
        try:
            with self._lock:
                for hit in hits:
                    page = self._index.printed_page(hit)
                    if page is not None and page not in passages:
                        passages[page] = TextbookExcerpt(printed_page=page, text=self._index.excerpt(hit))
                    if len(passages) == 3:
                        break
        except ChromaError as exc:
            raise RuntimeError("教材索引读取失败。") from exc
        return list(passages.values())

    def _generate_answer(self, question: str, model: ChatModel) -> AnswerResult:
        hits = self._search(question, limit=4, exam_context=True)
        if hits:
            judgment = JUDGMENT_HEADER.match(question)
            if judgment:
                answer = self._compare_passages(question[judgment.end():].strip(), model, hits)
                if answer is not None:
                    return answer
            reviewed = next(
                (
                    hit
                    for hit in hits
                    if hit.get("extraction") == "reviewed_excerpt"
                    and hit["distance"] <= min(row["distance"] for row in hits) + REVIEWED_DISTANCE_MARGIN
                ),
                None,
            )
            if reviewed is not None and len(hits) > 1:
                answer = self._supported_answer(question, model, [reviewed])
                if answer is not None:
                    return answer
            answer = self._supported_answer(question, model, hits)
            if answer is not None:
                return answer
            if len(hits) > 1 and hits[0] is not reviewed and (
                self._parse_options(question)[1] or JUDGMENT_HEADER.match(question)
            ):
                answer = self._supported_answer(question, model, hits[:1])
                if answer is not None:
                    return answer

        return AnswerResult(
            status="insufficient_evidence",
            mode="llm",
            answer="当前索引中没有找到足以回答该问题的教材依据。",
            citations=[],
        )

    @staticmethod
    def _term_pairs(text: str) -> set[str]:
        keys = set()
        for run in TERM_RUN.findall(normalize("NFKC", text).lower()):
            if run.isascii():
                if len(run) >= 2:
                    keys.add(run)
            else:
                keys.update(run[i:i + 2] for i in range(len(run) - 1))
        return keys

    def _compare_passages(
        self, assertion: str, model: ChatModel, hits: list[SearchHit]
    ) -> AnswerResult | None:
        query_terms = self._term_pairs(assertion)
        starts = []
        for hit in hits:
            text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", hit["text"])
            for sentence in OCR_SENTENCE.split(text):
                sentence = sentence.strip()
                if 18 <= len(sentence) <= 230:
                    score = len(query_terms & self._term_pairs(sentence))
                    if score:
                        starts.append((score, sentence, hit))
        starts.sort(
            key=lambda item: (item[2].get("extraction") == "reviewed_excerpt", item[0]),
            reverse=True,
        )
        checked = set()
        for _, sentence, hit in starts:
            if sentence in checked:
                continue
            checked.add(sentence)
            relation = model.compare_assertion(assertion, sentence)
            if relation != "unknown":
                verdict = "正确" if relation == "supported" else "错误"
                reason = model.explain_evidence(assertion, sentence, verdict)
                if not reason or not model.verify_explanation(assertion, reason, sentence):
                    reason = f"教材依据是：{sentence}"
                return AnswerResult(
                    status="answered",
                    mode="llm",
                    answer=f"{verdict}。{reason}",
                    citations=[Citation.model_validate({**hit, "evidence": sentence})],
                )
            if len(checked) == 2:
                break
        return None

    def _supported_answer(
        self, question: str, model: ChatModel, hits: list[SearchHit]
    ) -> AnswerResult | None:
        stem, options = self._parse_options(question)
        if options:
            choice = model.choose(question, hits)
            generated = choice
            reason = choice.answer.strip()
            if choice.choice not in options or not reason or reason in {choice.choice, options[choice.choice]}:
                return None
            answer = f"{choice.choice}. {options[choice.choice]}。{reason}"
            check_answer = f"{options[choice.choice]}。{reason}"
        elif judgment := JUDGMENT_HEADER.match(question):
            assertion = question[judgment.end():].strip()
            result = model.judge(assertion, hits)
            generated = result
            reason = result.answer.strip()
            if not result.verdict or not reason or BARE_VERDICT.fullmatch(reason):
                return None
            stem = f"判断这句话是否正确：{assertion}"
            answer = f"{result.verdict}。{reason}"
            check_answer = answer
        else:
            generated = model.generate(question, hits)
            answer = generated.answer.strip()
            check_answer = answer

        if generated.status != "supported" or not answer or not generated.citation_ids:
            return None

        number = generated.citation_ids[0]
        if not 1 <= number <= len(hits):
            return None

        quote = OCR_SPACING.sub("", normalize("NFKC", generated.quote))
        nominated = hits[number - 1]
        candidates = [hits[number - 1], *hits[:number - 1], *hits[number:]]
        matched = []
        for hit in candidates:
            text = normalize("NFKC", hit["text"])
            start = OCR_SPACING.sub("", text).find(quote)
            if len(quote) >= 8 and start >= 0:
                positions = [character.start() for character in OCR_CONTENT.finditer(text)]
                evidence = text[positions[start]:positions[start + len(quote) - 1] + 1]
                matched.append((hit, evidence))
        if not any(hit is nominated for hit, _ in matched):
            matched.append((nominated, nominated["text"]))

        for hit, evidence in matched:
            source_text = hit["text"]
            if not model.verify(stem, check_answer, source_text):
                context = self._page_context(hit)
                if context == source_text or not model.verify(stem, check_answer, context):
                    continue
                evidence = context
                source_text = context
            if not options and judgment:
                expected = "supported" if result.verdict == "正确" else "contradicted"
                if model.compare_assertion(assertion, source_text) != expected:
                    continue
            if BARE_VERDICT.fullmatch(answer):
                clarified = model.generate(question, [{**hit, "text": source_text}], explain=True)
                explanation = clarified.answer.strip()
                if (
                    clarified.status != "supported" or clarified.citation_ids != [1]
                    or not explanation or BARE_VERDICT.fullmatch(explanation)
                    or not model.verify(stem, explanation, source_text)
                ):
                    continue
                answer = explanation
            return AnswerResult(
                status="answered",
                mode="llm",
                answer=answer,
                citations=[Citation.model_validate({**hit, "evidence": evidence})],
            )
        return None

    def _page_context(self, hit: SearchHit) -> str:
        from chromadb.errors import ChromaError

        try:
            with self._lock:
                return self._index.adjacent_text(hit) if self._index is not None else hit["text"]
        except ChromaError as exc:
            raise RuntimeError("教材索引读取失败。") from exc

    @staticmethod
    def _parse_options(question: str) -> tuple[str, dict[str, str]]:
        parts = OPTION_LINE.split(question)
        options = {
            normalize("NFKC", parts[i]): parts[i + 1].strip()
            for i in range(1, len(parts), 2)
        }
        if not parts[0].strip() or len(options) < 2 or not all(options.values()):
            return question, {}
        return parts[0].strip(), options

    def _search(
        self, question: str, limit: int = 3, *, exam_context: bool = False
    ) -> list[SearchHit]:
        from chromadb.errors import ChromaError

        from app.rag.index import StudyIndex

        try:
            with self._lock:
                if self._index is None:
                    self._index = StudyIndex(self.persist_dir)
                if exam_context:
                    return self._exam_search(question, self._index, limit)
                return self._index.search(question, limit=limit)
        except ChromaError as exc:
            raise RuntimeError("教材索引读取失败。") from exc

    @staticmethod
    def _exam_search(question: str, index: StudyIndex, limit: int) -> list[SearchHit]:
        stem, options = AskService._parse_options(question)
        stem = stem if len(stem) >= 8 else question
        judgment = JUDGMENT_HEADER.match(stem)
        topic_query = None
        if judgment:
            stem = stem[judgment.end():].strip() or stem
            assertion = PROPERTY_ASSERTION.match(stem)
            if assertion:
                topic_query = CHAIN_QUANTITY.sub("", assertion[1]).strip() or assertion[1]
        normalized_stem = "".join(stem.lower().split())
        named_chapters = []
        for title in index.chapter_titles:
            topic = "".join(title.partition(" ")[2].lower().split())
            if len(topic) >= 4 and topic in normalized_stem:
                named_chapters.append((-len(topic), normalized_stem.index(topic), title))

        hits = index.search(stem, limit=limit)
        if not index.chapter_titles and stem == question:
            return hits

        preferred = []
        alternative = index.search(topic_query, limit=2) if topic_query else []
        if hits and index.chapter_titles:
            review_query = topic_query or stem
            closest = (alternative or hits)[0]["distance"]
            reviewed = index.search(review_query, limit=1, where={"extraction": "reviewed_excerpt"})
            candidate_pages = {hit.get("pdf_page") for hit in [*hits, *alternative]}
            if reviewed and (
                reviewed[0]["distance"] <= closest + REVIEWED_DISTANCE_MARGIN
                or reviewed[0].get("pdf_page") in candidate_pages
            ):
                preferred.extend(reviewed)
        if named_chapters:
            chapter = min(named_chapters)[2]
            preferred.extend(index.search(stem, limit=2, where={"chapter": chapter}))
        if options:
            preferred += index.search(question, limit=2)
        preferred.extend(alternative)

        unique = {}
        for hit in [*preferred, *hits]:
            key = (hit["source"], hit.get("pdf_page"), hit.get("extraction"), hit["chunk"])
            unique.setdefault(key, hit)
        return list(unique.values())[:limit]
