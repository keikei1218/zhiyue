// 素材预览页 — 展示所有 UI 素材在小程序中的真实尺寸效果
Page({
  data: {
    sections: [
      {
        title: '品牌 IP 插画 (mascot)',
        items: [
          { name: 'logo.png', desc: '双猪Logo（去白底）', path: '/assets/mascot/logo.png', mode: 'aspectFit', size: '190x120' },
          { name: 'reading_duo.png', desc: '首页双猪阅读插画（保留奶油底）', path: '/assets/mascot/reading_duo.png', mode: 'aspectFit', size: '360x250' },
          { name: 'ai_search.png', desc: 'AI找位猪（去酒红底）', path: '/assets/mascot/ai_search.png', mode: 'aspectFit', size: '230x170' },
          { name: 'find_pigs.png', desc: '找空间页双猪（去粉底）', path: '/assets/mascot/find_pigs.png', mode: 'aspectFit', size: '210x120' },
          { name: 'reading_pig.png', desc: '场地详情阅读猪', path: '/assets/mascot/reading_pig.png', mode: 'aspectFit', size: '185x170' },
          { name: 'computer_pig.png', desc: '预约列表电脑猪', path: '/assets/mascot/computer_pig.png', mode: 'aspectFit', size: '150x130' },
        ]
      },
      {
        title: '空间分类图标 (category) — 保留彩色圆角底',
        items: [
          { name: 'study.png', desc: '自习空间', path: '/assets/category/study.png', mode: 'aspectFit', size: '142x83' },
          { name: 'meeting.png', desc: '小组研讨室', path: '/assets/category/meeting.png', mode: 'aspectFit', size: '150x83' },
          { name: 'activity.png', desc: '活动空间', path: '/assets/category/activity.png', mode: 'aspectFit', size: '140x83' },
          { name: 'classroom.png', desc: '普通教室', path: '/assets/category/classroom.png', mode: 'aspectFit', size: '130x83' },
          { name: 'other.png', desc: '其他场地', path: '/assets/category/other.png', mode: 'aspectFit', size: '130x83' },
        ]
      },
      {
        title: '场地与设备图标 (icons)',
        items: [
          { name: 'classroom_furniture.png', desc: '教室桌椅插画', path: '/assets/icons/classroom_furniture.png', mode: 'aspectFit', size: '185x140' },
          { name: 'meeting_furniture.png', desc: '研讨桌椅插画', path: '/assets/icons/meeting_furniture.png', mode: 'aspectFit', size: '190x130' },
          { name: 'book.png', desc: '自习书本图标（保留粉底）', path: '/assets/icons/book.png', mode: 'aspectFit', size: '110x90' },
          { name: 'people.png', desc: '研讨人物图标（保留粉底）', path: '/assets/icons/people.png', mode: 'aspectFit', size: '110x95' },
          { name: 'air_conditioner.png', desc: '空调（素材16）', path: '/assets/icons/air_conditioner.png', mode: 'aspectFit', size: '195x100' },
          { name: 'projector.png', desc: '投影仪（补齐·深咖手绘）', path: '/assets/icons/projector.png', mode: 'aspectFit', size: '100x100' },
          { name: 'whiteboard.png', desc: '白板（补齐·深咖手绘）', path: '/assets/icons/whiteboard.png', mode: 'aspectFit', size: '100x100' },
          { name: 'wifi.png', desc: '无线网络（补齐·深咖手绘）', path: '/assets/icons/wifi.png', mode: 'aspectFit', size: '100x100' },
          { name: 'computer_terminal.png', desc: '电脑终端（补齐·深咖手绘）', path: '/assets/icons/computer_terminal.png', mode: 'aspectFit', size: '100x100' },
          { name: 'power_outlet.png', desc: '电源插座（补齐·深咖手绘）', path: '/assets/icons/power_outlet.png', mode: 'aspectFit', size: '100x100' },
        ]
      },
      {
        title: '底部导航图标 (nav) — 选中酒红 / 未选中灰咖',
        items: [
          { name: 'home.png', desc: '首页·未选中（灰咖）', path: '/assets/nav/home.png', mode: 'aspectFit', size: '120x120' },
          { name: 'home_active.png', desc: '首页·选中（酒红）', path: '/assets/nav/home_active.png', mode: 'aspectFit', size: '120x120' },
          { name: 'search.png', desc: '找空间·未选中（灰咖）', path: '/assets/nav/search.png', mode: 'aspectFit', size: '120x120' },
          { name: 'search_active.png', desc: '找空间·选中（酒红）', path: '/assets/nav/search_active.png', mode: 'aspectFit', size: '120x120' },
          { name: 'mine.png', desc: '我的·未选中（灰咖小猪头）', path: '/assets/nav/mine.png', mode: 'aspectFit', size: '120x120' },
          { name: 'mine_active.png', desc: '我的·选中（酒红小猪头）', path: '/assets/nav/mine_active.png', mode: 'aspectFit', size: '120x120' },
        ]
      },
      {
        title: '装饰元素 (decorations)',
        items: [
          { name: 'calendar.png', desc: '日历装饰', path: '/assets/decorations/calendar.png', mode: 'aspectFit', size: '150x120' },
        ]
      }
    ]
  }
})
