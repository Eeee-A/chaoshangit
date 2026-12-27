const LYH_marks = new Set([
  'bowl', 'roof', 'lantern', 'inn', 'pin', 'route', 'exchange', 'book', 'calendar',
  'cup', 'mail', 'gallery', 'chat', 'sun', 'person', 'bookmark', 'alert',
])

export function LYH_journeyMarkHref(name) {
  return '/images/journey-marks.svg#' + (LYH_marks.has(name) ? name : 'pin')
}

// AMap covers and HTML info windows are mounted outside Vue.
export function LYH_journeyMarkHtml(name) {
  return `<svg class="journey-mark" aria-hidden="true" focusable="false" fill="none" stroke="currentColor"
    stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"><use href="${LYH_journeyMarkHref(name)}"/></svg>`
}

export const LYH_activityMarks = {
  food: 'bowl', scenery: 'pin', culture: 'roof', hotel: 'inn',
  shopping: 'bookmark', transport: 'route', rest: 'cup',
}
