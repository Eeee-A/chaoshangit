/**
 * API 模块统一导出 — ⚠️ 已弃用（DEPRECATED），仅向后兼容。
 *
 * 🚫 新代码请直接从具体模块导入：
 *    import { foodApi } from '@/api/food'
 *    import { authApi } from '@/api/auth'
 *
 * 此文件中的所有 re-export 已于 2026-07-14 移除。
 * 请在各使用文件中直接从对应的 API 模块导入并 bind 所需方法。
 *
 * 映射关系参考：
 *    foodApi      → @/api/food      (list, detail, categories, recommend, images)
 *    heritageApi  → @/api/heritage   (list, detail, images)
 *    eventApi     → @/api/event      (list, detail)
 *    authApi      → @/api/auth       (login, register, sendCode)
 *    userApi      → @/api/user       (getProfile, updateProfile, getFavorites, addFavorite, removeFavorite, checkFavorite)
 *    chatApi      → @/api/chat       (history, session)
 *    tripApi      → @/api/trip       (create, list, detail, delete)
 *    communityApi → @/api/community  (posts, postDetail, create, getComments, addComment, like, unlike)
 *    messageApi   → @/api/message    (conversations, withUser, send)
 *    dashboardApi → @/api/dashboard  (weather)
 *    hotelApi     → @/api/hotel
 *    adminApi     → @/api/admin
 *    searchApi    → @/api/search
 */
