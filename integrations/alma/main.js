exports.activate = async context => {
  const cmd = context.commands.register('mnemedock.guide', () => {
    context.ui.showNotification('請在 MCP 啟用 mnemedock，再用 dock_list_jobs 查單。草稿必須在主機批准。')
  })
  return {dispose: () => cmd.dispose()}
}
