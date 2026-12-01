const KEY_SETTINGS = "quiz_user_settings"
const KEY_CHECKIN = "quiz_checkin_records"
const KEY_STATS = "quiz_study_stats"
const DEFAULT_EXAM_DATE = "2026-12-19"
const DEFAULT_EXAM_END_DATE = "2026-12-20"
const LEGACY_DEFAULT_EXAM_DATE = "2026-12-01"
const DAY_MS = 24 * 60 * 60 * 1000
const BEIJING_OFFSET_MS = 8 * 60 * 60 * 1000

function getTodayString() {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, "0")
  const d = String(now.getDate()).padStart(2, "0")
  return `${y}-${m}-${d}`
}

function getSettings() {
  const settings = wx.getStorageSync(KEY_SETTINGS)

  if (settings) {
    if (!settings.examDate || (settings.examDate === LEGACY_DEFAULT_EXAM_DATE && !settings.updateTime)) {
      const updated = { ...settings, examDate: DEFAULT_EXAM_DATE }
      saveSettings(updated)
      return updated
    }

    return settings
  }

  const defaultSettings = {
    examDate: DEFAULT_EXAM_DATE,
    createTime: new Date().toISOString()
  }

  wx.setStorageSync(KEY_SETTINGS, defaultSettings)
  return defaultSettings
}

function saveSettings(settings) {
  wx.setStorageSync(KEY_SETTINGS, settings)
}

function getExamCountdown(now = new Date()) {
  const configuredDate = getSettings().examDate
  const configuredTime = Date.parse(`${configuredDate}T00:00:00Z`)
  const startDate = Number.isFinite(configuredTime) ? configuredDate : DEFAULT_EXAM_DATE
  const endDate = startDate === DEFAULT_EXAM_DATE ? DEFAULT_EXAM_END_DATE : startDate
  const today = Math.floor((now.getTime() + BEIJING_OFFSET_MS) / DAY_MS)
  const start = Date.parse(`${startDate}T00:00:00Z`) / DAY_MS
  const end = Date.parse(`${endDate}T00:00:00Z`) / DAY_MS
  const [year, month, day] = startDate.split("-").map(Number)
  const dateText = startDate === endDate
    ? `${year} 年 ${month} 月 ${day} 日`
    : `${year} 年 ${month} 月 ${day} 日–${Number(endDate.slice(-2))} 日`

  if (today < start) {
    return { label: "距考研初试", status: "upcoming", days: start - today, dateText }
  }

  const statusText = today <= end ? "初试进行中" : "初试已结束"
  return { label: "考研初试", status: "started", days: 0, statusText, dateText }
}

function getCountdownDays() {
  return getExamCountdown().days
}

function getCheckinRecords() {
  return wx.getStorageSync(KEY_CHECKIN) || {}
}

function isTodayChecked() {
  const records = getCheckinRecords()
  const today = getTodayString()
  return !!records[today]
}

function checkinToday() {
  const records = getCheckinRecords()
  const today = getTodayString()

  records[today] = {
    date: today,
    checked: true,
    checkinTime: new Date().toISOString()
  }

  wx.setStorageSync(KEY_CHECKIN, records)
}

function getLearningDays() {
  const records = getCheckinRecords()
  return Object.keys(records).length
}

function getDefaultStats() {
  return {
    totalAnswered: 0,
    totalCorrect: 0,
    dailyStats: {}
  }
}

function getStats() {
  const stats = wx.getStorageSync(KEY_STATS) || getDefaultStats()

  if (!stats.dailyStats) {
    stats.dailyStats = {}
  }

  if (typeof stats.totalAnswered !== "number") {
    stats.totalAnswered = 0
  }

  if (typeof stats.totalCorrect !== "number") {
    stats.totalCorrect = 0
  }

  return stats
}

function getTodayStats() {
  const stats = getStats()
  const today = getTodayString()

  return stats.dailyStats[today] || {
    date: today,
    answered: 0,
    correct: 0
  }
}

function getAccuracyRate() {
  const stats = getStats()

  if (!stats.totalAnswered) {
    return 0
  }

  return Math.round((stats.totalCorrect / stats.totalAnswered) * 100)
}

function getTodayAccuracyRate() {
  const todayStats = getTodayStats()

  if (!todayStats.answered) {
    return 0
  }

  return Math.round((todayStats.correct / todayStats.answered) * 100)
}

function getHomeSummary() {
  const stats = getStats()
  const todayStats = getTodayStats()

  return {
    examCountdown: getExamCountdown(),
    learningDays: getLearningDays(),
    todayChecked: isTodayChecked(),

    todayAnswered: todayStats.answered,
    todayCorrect: todayStats.correct,
    todayAccuracyRate: getTodayAccuracyRate(),

    totalAnswered: stats.totalAnswered,
    totalCorrect: stats.totalCorrect,
    accuracyRate: getAccuracyRate()
  }
}

module.exports = {
  getTodayString,
  getSettings,
  saveSettings,
  getCountdownDays,
  getExamCountdown,
  isTodayChecked,
  checkinToday,
  getLearningDays,
  getStats,
  getTodayStats,
  getAccuracyRate,
  getTodayAccuracyRate,
  getHomeSummary
}