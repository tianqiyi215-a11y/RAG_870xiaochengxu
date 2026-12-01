module.exports = {
  schemaVersion: "1.0.0",
  packageType: "quiz_bank_package",
  bankInfo: {
    bankId: "biochemistry_practice_sample",
    bankName: "生物化学示例题库",
    description: "用于体验作答、判分和查看解析的原创示例题。",
    sourceType: "manual_json"
  },
  subjects: [
    { subjectId: 8700, subjectName: "生物化学示例", sortOrder: 1, enabled: true }
  ],
  chapters: [
    { subjectId: 8700, chapterId: "01", chapterName: "基础概念", sortOrder: 1, enabled: true }
  ],
  questions: [
    {
      id: "8700_01_001",
      subjectId: 8700,
      chapterId: "01",
      questionNo: 1,
      type: "single",
      question: "当氨基酸的平均净电荷为零时，溶液的 pH 称为什么？",
      options: [
        { key: "A", text: "等电点" },
        { key: "B", text: "最适温度" },
        { key: "C", text: "等渗点" }
      ],
      answer: ["A"],
      analysis: "等电点是氨基酸平均净电荷为零时的 pH。"
    },
    {
      id: "8700_01_002",
      subjectId: 8700,
      chapterId: "01",
      questionNo: 2,
      type: "multiple",
      question: "通常哪些因素会影响酶的催化活性？",
      options: [
        { key: "A", text: "温度" },
        { key: "B", text: "pH" },
        { key: "C", text: "样品瓶上的编号" }
      ],
      answer: ["A", "B"],
      analysis: "温度和 pH 都会影响酶的催化活性。样品瓶编号用于标识样品。"
    },
    {
      id: "8700_01_003",
      subjectId: 8700,
      chapterId: "01",
      questionNo: 3,
      type: "judge",
      question: "蛋白质的一级结构描述多肽链中的氨基酸排列顺序。",
      options: [
        { key: "A", text: "正确" },
        { key: "B", text: "错误" }
      ],
      answer: ["A"],
      analysis: "一级结构描述氨基酸残基在多肽链中的线性排列顺序。"
    }
  ]
}
