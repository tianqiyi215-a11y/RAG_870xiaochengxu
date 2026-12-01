const subjectStore = require("./subjectStore")
const questionStore = require("./questionStore")
const recordStore = require("./recordStore")

function getEnabledSubjects() {
  return subjectStore.getEnabledSubjects()
}

function getModeTitle(mode) {
  if (mode === "wrong") return "错题练习"
  if (mode === "favorite") return "收藏题目"
  return "顺序练习"
}

function getModeCountLabel(mode) {
  if (mode === "wrong") return "错题"
  if (mode === "favorite") return "收藏"
  return "进度"
}

function getModeQuestionPool(questionList, mode) {
  const wrongMap = recordStore.getWrongMap()
  const favoriteMap = recordStore.getFavoriteMap()

  const deletedMap = recordStore.getDeletedMap()

  return questionList.filter(q => {
    const deleted = deletedMap[q.id]
    const status = deleted && deleted.deleteStatus
    const normalMode = mode === "sequence" || mode === "wrong"
    if ((normalMode || mode === "favorite") && status === "hard_deleted") return false
    if (normalMode && status === "recycle") return false

    if (mode === "wrong") {
      return !!wrongMap[q.id]
    }

    if (mode === "favorite") {
      return !!favoriteMap[q.id]
    }

    return true
  })
}

function getDoneCount(questionPool, progressMap) {
  return questionPool.filter(q => {
    return progressMap[q.id] && progressMap[q.id].done
  }).length
}

function buildChapters(modeQuestionPool, progressMap) {
  const chapterMap = {}

  modeQuestionPool.forEach(q => {
    if (!chapterMap[q.chapterId]) {
      chapterMap[q.chapterId] = {
        chapterId: q.chapterId,
        chapterName: q.chapterName,
        totalCount: 0,
        doneCount: 0,
        percent: 0
      }
    }

    chapterMap[q.chapterId].totalCount += 1
    const progress = progressMap[q.id]
    if (progress && progress.done) chapterMap[q.chapterId].doneCount += 1
  })

  const chapters = Object.values(chapterMap).sort((a, b) => {
    return Number(a.chapterId) - Number(b.chapterId)
  })

  chapters.forEach(chapter => {
    chapter.percent = chapter.totalCount === 0
      ? 0
      : Math.round((chapter.doneCount / chapter.totalCount) * 100)
  })

  return chapters
}

function buildSubjectProgressList(mode) {
  const enabledSubjects = getEnabledSubjects()

  const progressMap = recordStore.getModeProgressMap(mode)

  return enabledSubjects.map(subject => {
    const allSubjectQuestions = questionStore.getQuestionsBySubject(subject.subjectId)
    const modeQuestionPool = getModeQuestionPool(allSubjectQuestions, mode)

    const totalCount = modeQuestionPool.length
    const doneCount = getDoneCount(modeQuestionPool, progressMap)
    const percent = totalCount === 0 ? 0 : Math.round((doneCount / totalCount) * 100)

    return {
      subjectId: subject.subjectId,
      subjectName: subject.subjectName,
      sortOrder: subject.sortOrder,
      totalCount,
      doneCount,
      percent,
      expanded: false,
      chapterExpanded: false,
      chapters: buildChapters(modeQuestionPool, progressMap)
    }
  })
}

module.exports = {
  getModeTitle,
  getModeCountLabel,
  buildSubjectProgressList
}
