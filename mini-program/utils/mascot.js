/* ============================================================
 * 智约双猪 IP — 手绘 SVG 插画库
 * 奶油手绘校园风：深咖描边 + 粉/白身体 + 酒红/浅蓝装饰
 * 所有插画输出为 data URI，供小程序 <image> 直接使用。
 * 两只猪基础形象固定：
 *   左猪（粉猪）：戴酒红色贝雷帽
 *   右猪（白猪）：戴白色厨师帽
 * ============================================================ */

// —— base64 编码（小程序无 btoa）——
function encodeBase64(str) {
  const utf8 = unescape(encodeURIComponent(str))
  let out = ''
  let i = 0
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
  while (i < utf8.length) {
    const c1 = utf8.charCodeAt(i++)
    const c2 = i < utf8.length ? utf8.charCodeAt(i++) : NaN
    const c3 = i < utf8.length ? utf8.charCodeAt(i++) : NaN
    const e1 = c1 >> 2
    const e2 = ((c1 & 3) << 4) | (isNaN(c2) ? 0 : c2 >> 4)
    const e3 = ((c2 & 15) << 2) | (isNaN(c3) ? 0 : c3 >> 6)
    const e4 = c3 & 63
    out += chars.charAt(e1) + chars.charAt(e2)
    out += isNaN(c2) ? '=' : chars.charAt(e3)
    out += isNaN(c3) ? '=' : chars.charAt(e4)
  }
  return out
}

function svgUri(svg) {
  return 'data:image/svg+xml;base64,' + encodeBase64(svg)
}

// —— 颜色常量 ——
const C = {
  coffee: '#653D30',   // 描边
  wine: '#B8303A',     // 酒红
  pink: '#FFC6C9',     // 粉猪身体
  pinkDeep: '#F39FAF', // 粉猪耳朵
  cream: '#FFF9F1',    // 白猪身体
  creamDeep: '#F0E6D8',// 白猪阴影
  sky: '#A9CBE2',      // 浅蓝
  butter: '#F7E2C2',   // 奶黄
  mint: '#D9EAD3',     // 浅绿
  white: '#FFFFFF',
  blush: '#FFB3BA',    // 腮红
}

const SW = '2.5' // 描边宽度

/* —— 左猪（粉猪·贝雷帽）单个，viewBox 0 0 120 120 —— */
function pigLeft(extra) {
  // 主体：圆胖身体 + 贝雷帽 + 小耳朵 + 眼睛 + 鼻子
  return `
  <g transform="translate(10,10)">
    <!-- 身体 -->
    <ellipse cx="50" cy="65" rx="38" ry="35" fill="${C.pink}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 左耳 -->
    <path d="M22 42 Q18 28 30 30 Q34 36 32 44 Z" fill="${C.pinkDeep}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 右耳 -->
    <path d="M78 42 Q82 28 70 30 Q66 36 68 44 Z" fill="${C.pinkDeep}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 贝雷帽 -->
    <ellipse cx="50" cy="32" rx="30" ry="12" fill="${C.wine}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <ellipse cx="50" cy="30" rx="28" ry="8" fill="${C.wine}" opacity="0.85"/>
    <circle cx="42" cy="26" r="4" fill="${C.wine}" stroke="${C.coffee}" stroke-width="1.5"/>
    <!-- 腮红 -->
    <ellipse cx="30" cy="68" rx="6" ry="4" fill="${C.blush}" opacity="0.6"/>
    <ellipse cx="70" cy="68" rx="6" ry="4" fill="${C.blush}" opacity="0.6"/>
    <!-- 眼睛 -->
    <circle cx="38" cy="55" r="3" fill="${C.coffee}"/>
    <circle cx="62" cy="55" r="3" fill="${C.coffee}"/>
    <circle cx="39" cy="54" r="1" fill="${C.white}"/>
    <circle cx="63" cy="54" r="1" fill="${C.white}"/>
    <!-- 鼻子 -->
    <ellipse cx="50" cy="68" rx="12" ry="8" fill="${C.blush}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <ellipse cx="46" cy="68" rx="2" ry="3" fill="${C.coffee}"/>
    <ellipse cx="54" cy="68" rx="2" ry="3" fill="${C.coffee}"/>
    <!-- 嘴 -->
    <path d="M44 78 Q50 82 56 78" fill="none" stroke="${C.coffee}" stroke-width="1.8" stroke-linecap="round"/>
    ${extra || ''}
  </g>`
}

/* —— 右猪（白猪·厨师帽）单个 —— */
function pigRight(extra) {
  return `
  <g transform="translate(10,10)">
    <!-- 身体 -->
    <ellipse cx="50" cy="65" rx="38" ry="35" fill="${C.cream}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 左耳 -->
    <path d="M22 42 Q18 28 30 30 Q34 36 32 44 Z" fill="${C.creamDeep}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 右耳 -->
    <path d="M78 42 Q82 28 70 30 Q66 36 68 44 Z" fill="${C.creamDeep}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 厨师帽 -->
    <ellipse cx="50" cy="30" rx="24" ry="10" fill="${C.white}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <circle cx="38" cy="24" r="9" fill="${C.white}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <circle cx="50" cy="20" r="10" fill="${C.white}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <circle cx="62" cy="24" r="9" fill="${C.white}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <rect x="34" y="32" width="32" height="6" rx="2" fill="${C.butter}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <!-- 腮红 -->
    <ellipse cx="30" cy="68" rx="6" ry="4" fill="${C.blush}" opacity="0.6"/>
    <ellipse cx="70" cy="68" rx="6" ry="4" fill="${C.blush}" opacity="0.6"/>
    <!-- 眼睛 -->
    <circle cx="38" cy="55" r="3" fill="${C.coffee}"/>
    <circle cx="62" cy="55" r="3" fill="${C.coffee}"/>
    <circle cx="39" cy="54" r="1" fill="${C.white}"/>
    <circle cx="63" cy="54" r="1" fill="${C.white}"/>
    <!-- 鼻子 -->
    <ellipse cx="50" cy="68" rx="12" ry="8" fill="${C.blush}" stroke="${C.coffee}" stroke-width="${SW}"/>
    <ellipse cx="46" cy="68" rx="2" ry="3" fill="${C.coffee}"/>
    <ellipse cx="54" cy="68" rx="2" ry="3" fill="${C.coffee}"/>
    <!-- 嘴 -->
    <path d="M44 78 Q50 82 56 78" fill="none" stroke="${C.coffee}" stroke-width="1.8" stroke-linecap="round"/>
    ${extra || ''}
  </g>`
}

/* —— 插画集合 —— */
const ILLUSTRATIONS = {

  // 双猪欢迎看书（首页 hero）
  pigWelcome: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 180">
    <!-- 装饰：闪光线 -->
    <g stroke="${C.butter}" stroke-width="2" stroke-linecap="round">
      <line x1="20" y1="30" x2="28" y2="38"/>
      <line x1="255" y1="25" x2="263" y2="33"/>
      <line x1="140" y1="8" x2="140" y2="18"/>
    </g>
    <!-- 书本堆（左侧） -->
    <g transform="translate(8,110)">
      <rect x="0" y="30" width="34" height="12" rx="2" fill="${C.wine}" stroke="${C.coffee}" stroke-width="1.8"/>
      <rect x="2" y="20" width="34" height="12" rx="2" fill="${C.sky}" stroke="${C.coffee}" stroke-width="1.8"/>
      <rect x="0" y="10" width="34" height="12" rx="2" fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.8"/>
    </g>
    <!-- 咖啡杯（右侧） -->
    <g transform="translate(232,108)">
      <path d="M0 8 L4 28 Q4 34 10 34 L22 34 Q28 34 28 28 L32 8 Z" fill="${C.wine}" stroke="${C.coffee}" stroke-width="1.8"/>
      <path d="M28 12 Q36 12 36 20 Q36 28 28 28" fill="none" stroke="${C.coffee}" stroke-width="1.8"/>
      <!-- 爱心 -->
      <path d="M14 16 Q12 12 10 14 Q8 16 14 20 Q20 16 18 14 Q16 12 14 16Z" fill="${C.white}"/>
      <!-- 蒸汽 -->
      <path d="M8 4 Q12 0 8 -4" fill="none" stroke="${C.coffee}" stroke-width="1.5" stroke-linecap="round" opacity="0.5"/>
      <path d="M18 4 Q22 0 18 -4" fill="none" stroke="${C.coffee}" stroke-width="1.5" stroke-linecap="round" opacity="0.5"/>
    </g>
    <!-- 左猪（粉猪看书） -->
    ${pigLeft(`
      <!-- 翻开的书 -->
      <path d="M30 92 L50 88 L50 104 L30 100 Z" fill="${C.sky}" stroke="${C.coffee}" stroke-width="1.8"/>
      <path d="M50 88 L70 92 L70 100 L50 104 Z" fill="${C.white}" stroke="${C.coffee}" stroke-width="1.8"/>
      <line x1="50" y1="88" x2="50" y2="104" stroke="${C.coffee}" stroke-width="1.5"/>
      <line x1="35" y1="94" x2="45" y2="92" stroke="${C.coffee}" stroke-width="1"/>
      <line x1="55" y1="92" x2="65" y2="94" stroke="${C.coffee}" stroke-width="1"/>
    `)}
    <!-- 右猪（白猪看书） -->
    ${pigRight(`
      <!-- 翻开的书（举在前面） -->
      <path d="M30 92 L50 86 L50 104 L30 98 Z" fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.8"/>
      <path d="M50 86 L70 92 L70 98 L50 104 Z" fill="${C.white}" stroke="${C.coffee}" stroke-width="1.8"/>
      <line x1="50" y1="86" x2="50" y2="104" stroke="${C.coffee}" stroke-width="1.5"/>
      <line x1="35" y1="94" x2="45" y2="90" stroke="${C.coffee}" stroke-width="1"/>
      <line x1="55" y1="90" x2="65" y2="94" stroke="${C.coffee}" stroke-width="1"/>
    `)}
  </svg>`,

  // 小猪拿放大镜（AI 找位）
  pigMagnifier: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft(`
      <!-- 放大镜 -->
      <circle cx="72" cy="78" r="14" fill="none" stroke="${C.coffee}" stroke-width="2.5"/>
      <circle cx="72" cy="78" r="14" fill="${C.sky}" opacity="0.25"/>
      <line x1="82" y1="88" x2="92" y2="98" stroke="${C.coffee}" stroke-width="3" stroke-linecap="round"/>
      <!-- 闪光线 -->
      <line x1="60" y1="68" x2="56" y2="64" stroke="${C.butter}" stroke-width="2" stroke-linecap="round"/>
      <line x1="84" y1="68" x2="88" y2="64" stroke="${C.butter}" stroke-width="2" stroke-linecap="round"/>
    `)}
  </svg>`,

  // 小猪头像（个人中心头像 / 底部导航）
  pigAvatar: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft('')}
  </svg>`,

  // 小猪白猪头像
  pigAvatarWhite: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigRight('')}
  </svg>`,

  // 信用良好——双猪庆祝
  pigCelebrate: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 140">
    <!-- 闪光星星 -->
    <g fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.5">
      <path d="M30 20 L33 28 L41 30 L33 32 L30 40 L27 32 L19 30 L27 28 Z"/>
      <path d="M170 15 L172 22 L179 24 L172 26 L170 33 L168 26 L161 24 L168 22 Z"/>
      <path d="M100 8 L102 14 L108 16 L102 18 L100 24 L98 18 L92 16 L98 14 Z"/>
    </g>
    <!-- 左猪举手 -->
    ${pigLeft(`
      <path d="M20 40 Q14 28 10 20" fill="none" stroke="${C.coffee}" stroke-width="2.5" stroke-linecap="round"/>
      <circle cx="10" cy="18" r="4" fill="${C.pink}" stroke="${C.coffee}" stroke-width="1.8"/>
    `)}
    <!-- 右猪举手 -->
    ${pigRight(`
      <path d="M80 40 Q86 28 90 20" fill="none" stroke="${C.coffee}" stroke-width="2.5" stroke-linecap="round"/>
      <circle cx="90" cy="18" r="4" fill="${C.cream}" stroke="${C.coffee}" stroke-width="1.8"/>
    `)}
  </svg>`,

  // 信用良好——小猪比赞
  pigCreditGood: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft(`
      <!-- 闪光 -->
      <line x1="10" y1="30" x2="16" y2="36" stroke="${C.butter}" stroke-width="2.5" stroke-linecap="round"/>
      <line x1="100" y1="30" x2="94" y2="36" stroke="${C.butter}" stroke-width="2.5" stroke-linecap="round"/>
      <!-- 竖大拇指 -->
      <path d="M68 82 Q72 70 72 58 Q72 52 68 52 Q64 52 62 58 L62 68 Q56 68 52 72 L52 82 Q52 86 56 86 L64 86 Q68 86 68 82Z" fill="${C.pink}" stroke="${C.coffee}" stroke-width="2"/>
    `)}
  </svg>`,

  // 信用警示——小猪思考
  pigCreditWarn: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft(`
      <!-- 思考气泡 -->
      <circle cx="92" cy="28" r="6" fill="${C.white}" stroke="${C.coffee}" stroke-width="2"/>
      <circle cx="80" cy="20" r="10" fill="${C.white}" stroke="${C.coffee}" stroke-width="2"/>
      <text x="80" y="24" text-anchor="middle" font-size="10" fill="${C.coffee}" font-weight="bold">?</text>
    `)}
  </svg>`,

  // 信用危险——小猪难过
  pigCreditDanger: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft(`
      <!-- 难过嘴 -->
      <path d="M44 82 Q50 76 56 82" fill="none" stroke="${C.coffee}" stroke-width="1.8" stroke-linecap="round"/>
      <!-- 汗滴 -->
      <path d="M86 38 Q82 38 82 44 Q82 48 86 48 Q90 48 90 44 Q90 38 86 38Z" fill="${C.sky}" stroke="${C.coffee}" stroke-width="1.5"/>
    `)}
  </svg>`,

  // 空状态——小猪等待
  pigEmpty: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 140">
    ${pigRight(`
      <!-- ZZz -->
      <text x="88" y="16" font-size="12" fill="${C.coffee}" font-weight="bold" opacity="0.5">z</text>
      <text x="94" y="10" font-size="14" fill="${C.coffee}" font-weight="bold" opacity="0.7">z</text>
      <text x="100" y="4" font-size="16" fill="${C.coffee}" font-weight="bold">Z</text>
    `)}
  </svg>`,

  // AI 思考加载
  pigThinking: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    ${pigLeft(`
      <!-- 三个思考点 -->
      <circle cx="80" cy="30" r="5" fill="${C.sky}" opacity="0.4"/>
      <circle cx="92" cy="22" r="6" fill="${C.sky}" opacity="0.6"/>
      <circle cx="104" cy="12" r="8" fill="${C.sky}" opacity="0.8"/>
    `)}
  </svg>`,

  // 预约成功——双猪庆祝（带彩带）
  pigSuccess: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 140">
    <!-- 彩带 -->
    <g stroke-width="2" stroke-linecap="round" fill="none">
      <path d="M20 10 Q30 30 25 50" stroke="${C.wine}"/>
      <path d="M60 5 Q55 25 62 45" stroke="${C.sky}"/>
      <path d="M140 5 Q145 25 138 45" stroke="${C.butter}"/>
      <path d="M180 10 Q170 30 175 50" stroke="${C.mint}"/>
    </g>
    <!-- 星星 -->
    <g fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.2">
      <path d="M100 6 L103 13 L110 15 L103 17 L100 24 L97 17 L90 15 L97 13 Z"/>
    </g>
    ${pigLeft(`
      <path d="M20 40 Q12 26 8 16" fill="none" stroke="${C.coffee}" stroke-width="2.5" stroke-linecap="round"/>
      <circle cx="8" cy="14" r="4" fill="${C.pink}" stroke="${C.coffee}" stroke-width="1.8"/>
    `)}
    ${pigRight(`
      <path d="M80 40 Q88 26 92 16" fill="none" stroke="${C.coffee}" stroke-width="2.5" stroke-linecap="round"/>
      <circle cx="92" cy="14" r="4" fill="${C.cream}" stroke="${C.coffee}" stroke-width="1.8"/>
    `)}
  </svg>`,
}

/* —— 装饰元素 —— */
const DECORATIONS = {
  // 黄色闪光线（4 角星）
  sparkle: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 2 L14 9 L21 12 L14 15 L12 22 L10 15 L3 12 L10 9 Z" fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.5" stroke-linejoin="round"/></svg>`,

  // 小星星
  star: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 3 L14.5 9.5 L21 10 L16 14.5 L17.5 21 L12 17.5 L6.5 21 L8 14.5 L3 10 L9.5 9.5 Z" fill="${C.butter}" stroke="${C.coffee}" stroke-width="1.5" stroke-linejoin="round"/></svg>`,

  // 云朵
  cloud: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 32"><path d="M8 24 Q0 24 2 16 Q4 8 14 10 Q16 2 26 4 Q36 2 38 12 Q46 12 44 22 Q42 28 34 26 L12 26 Q8 28 8 24Z" fill="${C.sky}" opacity="0.5" stroke="${C.coffee}" stroke-width="1.5"/></svg>`,

  // 爱心
  heart: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 21 C12 21 3 14 3 8 C3 5 5 3 8 3 C10 3 12 5 12 7 C12 5 14 3 16 3 C19 3 21 5 21 8 C21 14 12 21 12 21Z" fill="${C.pinkDeep}" stroke="${C.coffee}" stroke-width="1.5"/></svg>`,

  // 波浪线（分隔装饰）
  wave: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 12"><path d="M0 6 Q10 0 20 6 Q30 12 40 6 Q50 0 60 6 Q70 12 80 6" fill="none" stroke="${C.wine}" stroke-width="2" stroke-linecap="round"/></svg>`,

  // 笔刷斜线（标题装饰）
  brushStroke: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 8"><path d="M2 4 Q15 1 30 3 Q45 5 58 2" fill="none" stroke="${C.butter}" stroke-width="3" stroke-linecap="round"/></svg>`,
}

// —— 导出 ——
function mascot(name) {
  return svgUri(ILLUSTRATIONS[name] || ILLUSTRATIONS.pigAvatar)
}
function decoration(name) {
  return svgUri(DECORATIONS[name] || DECORATIONS.sparkle)
}

module.exports = {
  mascot,
  decoration,
  svgUri,
  ILLUSTRATIONS,
  DECORATIONS,
}
