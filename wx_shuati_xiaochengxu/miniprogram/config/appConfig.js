const appConfig = {
  isDevelopment() {
    return wx.getAccountInfoSync().miniProgram.envVersion === "develop"
  },

  get useDemoBankWhenEmpty() {
    return this.isDevelopment()
  },

  // 本地题库包保存目录名
  localBankDirName: "question_banks",

  ragDevelopmentBaseUrl: "http://127.0.0.1:8000",
  ragBaseUrl: "",

  // 题库包格式版本
  bankPackageSchemaVersion: "1.0.0"
}

module.exports = appConfig
