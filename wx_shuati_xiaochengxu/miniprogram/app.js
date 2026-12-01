const localBankStore = require("./utils/localBankStore")

const BUILT_IN_BANK_READY = "quiz_built_in_bank_ready"

function initializeBuiltInBank() {
  if (wx.getStorageSync(BUILT_IN_BANK_READY)) return

  const bank = require("./data/builtInBiochemistryBank")
  const bankId = bank.bankInfo.bankId
  const existing = localBankStore.getLocalBankIndex().some(item => item.bankId === bankId)
  if (!existing) {
    const result = localBankStore.saveBankPackage(bank, { prepend: true })
    if (!result.ok) {
      console.warn("内置题库初始化失败", result.message)
      return
    }
  }

  wx.setStorageSync(BUILT_IN_BANK_READY, true)
}

App({
  onLaunch() {
    try {
      initializeBuiltInBank()
    } catch (error) {
      console.warn("内置题库初始化失败", error.message)
    }

    /*
     * TODO：后续待办功能
     *
     * 1. WebDAV 备份 / 恢复
     *    当前阶段先暂停，不在小程序启动时自动备份。
     *
     * 2. AI 解释
     *    后续通过云函数调用 Gemini，前端不直接暴露 API Key。
     *
     * 3. 微信登录
     *    后续用于区分不同用户的数据。
     *
     * 4. 云端数据库保存题库
     *    后续用于题库云端存储。
     *
     * 5. 多设备实时同步
     *    后续基于微信登录 + 云数据库实现。
     */
  },

  globalData: {}
})
