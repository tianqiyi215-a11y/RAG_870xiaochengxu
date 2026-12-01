const study = require("../../utils/study")

Page({
  data: {
    summary: {
      examCountdown: study.getExamCountdown(),
      todayAnswered: 0,
      totalAnswered: 0,
      accuracyRate: 0
    }
  },

  onShow() {
    this.loadSummary()
  },

  loadSummary() {
    this.setData({
      summary: study.getHomeSummary()
    })
  },

  goSequence() {
    wx.navigateTo({
      url: "/pages/subjectList/subjectList?mode=sequence"
    })
  },

  goWrong() {
    wx.navigateTo({
      url: "/pages/subjectList/subjectList?mode=wrong"
    })
  },

  goFavorite() {
    wx.navigateTo({
      url: "/pages/subjectList/subjectList?mode=favorite"
    })
  },

  goMine() {
    wx.navigateTo({
      url: "/pages/mine/mine"
    })
  }
})