"""调用正在运行的本机 /ask，用教材标注核验已知题与拒答案例。"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from unicodedata import normalize

import httpx


@dataclass(frozen=True)
class Case:
    name: str
    question: str
    labels: tuple[int, int] | None
    terms: tuple[str, ...] = ()
    conclusion: str | None = None


REGRESSION = (
    Case("等电点组合", "什么是氨基酸的等电点，等电点时净电荷是多少？", (9, 9), ("为零|等于零|为0", "pH")),
    Case("二级结构", "蛋白质二级结构由什么作用稳定？", (21, 21), ("主链", "氢键")),
    Case("α 螺旋", "α螺旋的主链氢键连接相隔几个残基？", (22, 22), (r"n\+4|四|(?<![\d.])4(?![\d.])",)),
    Case("等电点单问", "氨基酸的净电荷为零时，该 pH 叫什么？", (9, 9), ("等电点",)),
    Case("三羧酸循环（样本外）", "三羧酸循环的限速酶有哪些？", None),
    Case("体内氨基酸运输速率", "等电点如何影响氨基酸的体内运输速率？", None),
)

EXAM_EXPECTATIONS = {
    "870_2010_031": (
        (167, 170),
        (
            r"(?:V[_ ]?max|最大(?:反应)?速度)[^,。;]{0,12}(?:不变|保持|无影响|没有影响)",
            r"(?:K[_ ]?m|米氏常数)[^,。;]{0,12}(?:增大|增加|升高)|(?:提高|增大|增加)(?:表观)?(?:K[_ ]?m|米氏常数)",
        ),
    ),
    "870_2010_025": ((352, 359), ("异柠檬酸脱氢酶",)),
    "870_2010_022": (
        (380, 384),
        (
            r"UDP[-‐]?葡萄糖|UDPGlc|尿苷二磷酸葡萄糖",
            r"^(?!.*UDP(?:就|正)?是(?:这个|该)?产物)",
        ),
    ),
    "870_2011_033": ((308, 312), ("化学渗透假说|化学渗透学说",)),
    "870_2013_020": ((112, 124), ("B型", "错误|不正确|应为|错")),
    "870_2016_014": ((369, 374), ("正确|是对的|^对", "旁路|不可逆|绕过")),
    "870_2022_017": ((466, 478), ("错误|不正确|应为|错", r"5[′’']?(?:端)?(?:到|至|向|→|->)3")),
}


def full_cases(bank: Path) -> list[Case]:
    package = json.loads(bank.read_text(encoding="utf-8-sig"))
    questions = {row["id"]: row for row in package["questions"]}
    cases = list(REGRESSION[:4]) + [REGRESSION[-1]]
    for question_id, (labels, terms) in EXAM_EXPECTATIONS.items():
        row = questions[question_id]
        question = re.sub(r"^【[^】]+】\s*", "", row["question"])
        if row["type"] == "judge":
            question = "判断下列说法是否正确，并用教材说明理由。\n" + question
            conclusion = next(option["text"] for option in row["options"] if option["key"] == row["answer"][0])
        else:
            choices = "\n".join(f"{option['key']}. {option['text']}" for option in row["options"])
            question = f"{question}\n{choices}"
            conclusion = row["answer"][0] + "."
        cases.append(Case(question_id, question, labels, terms, conclusion))
    cases.append(Case("超出教材范围", "这本教材有没有列出本年度考研报名的截止日期？", None))
    return cases


def validate(case: Case, data: dict) -> list[str]:
    if data.get("mode") != "llm":
        return ["接口未使用真实模型"]
    if case.labels is None:
        if data.get("status") != "insufficient_evidence" or data.get("citations") != []:
            return ["预期拒答并返回空出处"]
        return []
    if data.get("status") != "answered":
        return ["有教材依据却被拒答"]

    failures = []
    answer = re.sub(r"\s+", "", normalize("NFKC", data.get("answer", "")))
    if case.conclusion and not answer.startswith(case.conclusion):
        failures.append(f"预期结论 {case.conclusion}")
    for term in case.terms:
        if not re.search(term, answer, re.IGNORECASE):
            failures.append(f"答案缺少预期要点 {term}")

    start, end = case.labels
    citations = data.get("citations") or []
    if not any(
        "杨荣武" in citation["source"]
        and str(citation.get("page_label", "")).isdigit()
        and start <= int(citation["page_label"]) <= end
        and citation["pdf_page"] == int(citation["page_label"]) + 24
        and citation.get("evidence")
        for citation in citations
    ):
        failures.append(f"预期印刷页 {start}–{end}，并带有教材依据")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("sample", "full"), required=True)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--bank",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "题库导入" / "北化870生物化学真题_客观题_按年.json",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--case", action="append", help="只运行指定名称或题库题号，可重复")
    args = parser.parse_args()
    cases = REGRESSION if args.suite == "sample" else full_cases(args.bank)
    if args.case:
        names = {case.name for case in cases}
        if unknown := set(args.case) - names:
            parser.error(f"未找到验收题 {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case.name in args.case]
    rows = []
    with httpx.Client(base_url=args.url, timeout=195, trust_env=False) as client:
        client.get("/health").raise_for_status()
        for case in cases:
            start = perf_counter()
            response = client.post("/ask", json={"question": case.question})
            data = response.json()
            errors = validate(case, data) if response.is_success else [f"HTTP {response.status_code}"]
            rows.append({
                "name": case.name,
                "question": case.question,
                "seconds": round(perf_counter() - start, 1),
                "status_code": response.status_code,
                "errors": errors,
                "response": data,
            })
            if errors:
                print(f"FAIL {case.name} {' / '.join(errors)}", flush=True)
            else:
                print(f"PASS {case.name}", flush=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    passed = sum(not row["errors"] for row in rows)
    print(f"{passed}/{len(rows)} 通过")
    return int(passed != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
