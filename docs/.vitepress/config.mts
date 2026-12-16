import { defineConfig } from 'vitepress'

export default defineConfig({
  lang: 'zh-CN',
  title: 'AWS Unite',
  description: 'Windows 桌面端 AWS SSO 凭证与数据库端口转发指南',
  themeConfig: {
    nav: [
      { text: '首页', link: '/' },
      { text: '使用指南', link: '/guide/start', activeMatch: '^/guide/' },
      { text: '开发指南', link: '/development/architecture', activeMatch: '^/development/' }
    ],
    sidebar: [
      { text: '使用指南', items: [
        { text: '快速开始', link: '/guide/start' },
        { text: '登录与刷新凭证', link: '/guide/credentials' },
        { text: '数据库端口对照表', link: '/guide/connections' },
        { text: 'DBHub MCP', link: '/guide/dbhub' },
        { text: '配置与脚本导入', link: '/guide/configuration' },
        { text: '常见问题', link: '/guide/troubleshooting' }
      ] },
      { text: '开发指南', items: [
        { text: '项目技术方案', link: '/development/architecture' },
        { text: '目录与代码入口', link: '/development/structure' },
        { text: '界面与功能设计', link: '/development/design' },
        { text: '前端实现', link: '/development/frontend' },
        { text: '后端实现与本地接口', link: '/development/backend' },
        { text: '桌面窗口与进程管理', link: '/development/desktop' },
        { text: '开发、测试与打包', link: '/development/building' }
      ] }
    ],
    search: { provider: 'local' },
    outline: { label: '本页目录', level: [2, 3] },
    docFooter: { prev: '上一页', next: '下一页' },
    returnToTopLabel: '回到顶部',
    sidebarMenuLabel: '文档目录'
  }
})
