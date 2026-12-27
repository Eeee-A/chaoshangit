import { LYH_CHAOSHAN_LANDMARKS } from './chaoshanLandmarks.js'

// 只接受能在手绘目录中唯一对应的完整地名，保留用户手选坐标。
const LYH_index = new Map()
for (const LYH_place of LYH_CHAOSHAN_LANDMARKS) {
  LYH_index.set(LYH_place.name, LYH_index.has(LYH_place.name) ? null : LYH_place.position)
}
const LYH_alias = new Map([['汕头小公园','小公园'], ['潮州广济桥','广济桥'], ['潮州开元寺','开元寺']])
const LYH_key = LYH_name => LYH_alias.get(LYH_name) || LYH_name


const LYH_ambiguous = new Set(['天后宫','关帝庙','中山公园','人民广场','城隍庙','观音庙','文庙','妈祖庙'])
const LYH_split = LYH_part => LYH_index.has(LYH_part.trim()) ? [LYH_part.trim()] :
  LYH_part.split(/(?:、|以及|还有|和|及|与|然后去|再去|接着去|顺便去)/).map(LYH_item => LYH_item.trim()
    .replace(/^(?:先去|再去|到|游览|去)/,'').replace(/(?:打卡|逛逛|拍照|看看|游玩|参观|走走|一趟|一下|吧|就好)$/,'').trim()).filter(Boolean)

export function LYH_collectStops(LYH_text = '', LYH_selected = [], LYH_choices = {}) {
  const LYH_points = new Map()
  const LYH_skip = new Set()
  const LYH_pending = new Set()
  for (const LYH_item of LYH_selected) {
    if (!LYH_item.activated) continue
    const { name, lng, lat, reason } = LYH_item
    LYH_points.set(LYH_key(name), {name, lng, lat, reason:reason || null})
  }
  const LYH_clauses = LYH_text.split(/[，,；;。！？\n]/)
  for (const LYH_part of LYH_clauses) {
    const LYH_avoid = LYH_part.match(/(?:不想去|不去|别去|不要去|避开|不要安排|别安排|不考虑|不必去|不想参观)\s*(.+)/)
    if (LYH_avoid) for (const LYH_name of LYH_split(LYH_avoid[1])) LYH_skip.add(LYH_key(LYH_name))
  }
  let LYH_continue = false
  const LYH_brief = LYH_text.replace(/[^，,；;。！？\n]+/g, (LYH_part, LYH_offset) => {
    const LYH_match = LYH_part.match(/^(.*?)(一定要去|一定去|必须去|必去|想要去|想去|先去|再去|顺便去|想游览|想参观|打卡|保留|前往|希望去|想逛逛|游览)[：:\s]*(.+)$/)
    const LYH_tail = LYH_match?.[3] || LYH_part.trim()
    const LYH_list = LYH_split(LYH_tail)
    const LYH_follow = LYH_continue && /[，,]/.test(LYH_text[LYH_offset-1]) &&
      LYH_list.every(LYH_name => LYH_index.has(LYH_key(LYH_name)))
    LYH_continue = false
    if ((!LYH_match && !LYH_follow) || /(?:不|没|别|无须|不用|不太|不一定|并非|可选|如果.*)$/.test(LYH_match?.[1] || '') ||
        /(?:或者|二选一|任选|有空再|如果有时间)/.test(LYH_part)) return LYH_part
    LYH_continue = true
    for (const LYH_name of LYH_list) {
      const LYH_id = LYH_key(LYH_name)
      if (LYH_skip.has(LYH_id) || LYH_points.has(LYH_id)) continue
      const LYH_pos = !LYH_ambiguous.has(LYH_name) && LYH_index.get(LYH_id)
      const LYH_choice = Object.hasOwn(LYH_choices,LYH_name) ? LYH_choices[LYH_name] : null
      if (LYH_pos) LYH_points.set(LYH_id, {name:LYH_name,lng:LYH_pos[0],lat:LYH_pos[1],reason:'行程要求'})
      else {
        LYH_pending.add(LYH_name)
        if (LYH_choice) LYH_points.set(LYH_id, {name:LYH_choice.name,lng:LYH_choice.lng,lat:LYH_choice.lat,reason:LYH_choice.address || '已确认地点'})
      }
    }
    if (LYH_match && /^(一定|必)/.test(LYH_match[2]) && LYH_list.length &&
        LYH_list.every(LYH_v => LYH_points.has(LYH_key(LYH_v)))) {
      return LYH_match[1] + LYH_match[2] + LYH_list.map(LYH_v => LYH_points.get(LYH_key(LYH_v)).name).join('、')
    }
    return LYH_part
  })
  return {LYH_brief, user_waypoints:[...LYH_points.values()], pending:[...LYH_pending]}
}
