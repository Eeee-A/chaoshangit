<template>
  <div class="trip-full-page trip-atlas-page">
    <BackButton />
    <!-- 常驻播报区：不能放进条件渲染分支（卡片到达 / 进度 / 重连不抢焦点） -->
    <div class="sr-only" role="status" aria-live="polite" aria-atomic="true">{{ LYH_announcement }}</div>
    <!-- ===== 悬浮侧边栏 ===== -->
    <aside
      class="map-sidebar"
      aria-label="行程规划"
      :class="{
        'sidebar--expanded': !isMobile && sidebarExpanded,
        'sidebar--wide': hasResult,
        'sidebar--mobile-open': mobilePanelOpen,
        'sidebar--dragging': sheetDragging,
      }"
      :style="sheetStyle"
    >
      <div class="sidebar-collapsed">
        <button type="button" class="pin-btn sidebar-open" aria-label="展开行程面板"
          ref="LYH_openButton" aria-controls="LYH_tripPanel" :aria-expanded="sidebarExpanded"
          @click="LYH_setPanel(true)">
          <el-icon aria-hidden="true"><Guide /></el-icon>
          <span>行程</span>
          <el-icon class="sidebar-open__arrow" aria-hidden="true"><ArrowRight /></el-icon>
        </button>
      </div>

      <!-- 展开态：表单 + 结果 -->
      <div id="LYH_tripPanel" class="sidebar-expanded" :inert="!sidebarExpanded">
        <!-- 移动端手柄：拖拽调节面板高度，轻点收起（桌面端隐藏） -->
        <button
          class="mobile-panel-close"
          type="button"
          aria-label="拖动调节高度，轻点收起"
          @touchstart="onSheetTouchStart"
          @click.stop="onSheetHandleClick"
        >
          <span class="mobile-panel-close__bar"></span>
        </button>
        <template v-if="!hasResult">
          <div class="sidebar-header">
            <div class="sidebar-heading">
              <h2>潮汕行程</h2>
              <p>从汕头骑楼到韩江两岸，想先去哪里？</p>
            </div>
            <button type="button" class="LYH_foldPanel" aria-label="收起行程面板"
              aria-controls="LYH_tripPanel" :aria-expanded="sidebarExpanded" @click="LYH_setPanel(false)">
              <el-icon aria-hidden="true"><ArrowLeft /></el-icon>收起
            </button>
          </div>

          <!-- 单页滚动表单 -->
          <nav class="LYH_chapters" aria-label="跳转到行程设置" :style="{ '--chapter': LYH_chapter }">
            <button v-for="(LYH_name, LYH_i) in ['行期','同行','心愿']" :key="LYH_name" type="button"
              @click="LYH_turn(LYH_i)" :aria-current="LYH_chapter===LYH_i?'step':undefined">
              <i>{{ ['壹','贰','叁'][LYH_i] }}</i>{{ LYH_name }}
            </button>
          </nav>
          <div ref="LYH_paper" class="sidebar-form" @scroll.passive="LYH_readPosition">
            <div class="sidebar-fields">
              <div class="form-group">
                <label for="trip-origin">出发城市</label>
                <el-input id="trip-origin" v-model="form.origin" placeholder="如：深圳、广州" maxlength="20" size="large" />
              </div>
              <div class="form-group">
                <label for="trip-day-count">行程天数</label>
                <el-input-number id="trip-day-count" v-model="form.days" :min="1" :max="14" size="large" controls-position="right" />
              </div>
            </div>

            <div class="form-group">
              <div class="sidebar-field-heading">
                <label>人均预算</label>
                <span class="sidebar-budget-label">{{ budgetTypeLabel }}</span>
              </div>
              <div class="budget-slider-wrap">
                <el-slider
                  v-model="form.budgetAmount"
                  :min="500"
                  :max="6000"
                  :step="100"
                  show-input
                  aria-label="人均全程预算"
                  :format-tooltip="formatBudgetTooltip"
                  size="large"
                />
              </div>
              <span class="field-hint">¥500–6,000 · 按每人全程估算</span>
            </div>

            <div class="form-group">
              <label>出行人数</label>
              <div class="crowd-number-grid" role="group" aria-label="出行人数">
                <button
                  v-for="n in crowdNumberOptions" :key="n.value"
                  type="button"
                  :aria-label="n.label"
                  :aria-pressed="form.crowd_type === n.value"
                  :class="['crowd-number-btn', { selected: form.crowd_type === n.value }]"
                  @click="form.crowd_type = n.value"
                >
                  {{ n.value === '7+' ? '7+' : n.label }}
                </button>
              </div>
            </div>

            <div class="form-group">
              <label>兴趣偏好 <small>可多选</small></label>
              <div class="pref-grid" role="group" aria-label="兴趣偏好">
                <button
                  v-for="p in prefOptions" :key="p.value"
                  type="button"
                  :aria-pressed="form.preferences.includes(p.value)"
                  :class="['pref-card', { on: form.preferences.includes(p.value) }]"
                  @click="togglePref(p.value)"
                >
                  <span class="pref-label">{{ p.label }}</span>
                </button>
              </div>
              <div v-if="form.preferences.length === 0" class="pref-warning">
                请至少选择一项偏好
              </div>
            </div>

            <div class="form-group">
              <label for="trip-title">行程名称</label>
              <el-input id="trip-title" v-model="form.title" placeholder="如：潮汕三日美食之旅" maxlength="100" size="large" />
            </div>
            <div class="form-group">
              <LYH_Pace v-if="form.days > 1" v-model:start="form.LYH_startClock" v-model:buffer="form.LYH_buffer" v-model:rest="form.LYH_rest" />
              <label for="trip-brief">必去地点与其他要求</label>
              <el-input id="trip-brief" v-model="form.LYH_brief" type="textarea" :rows="2" maxlength="1200"
                placeholder="例如：一定去广济桥，想吃卤鹅，第二天下午留空" />
              <div v-if="LYH_stops.user_waypoints.length" class="folio-stops" aria-live="polite">
                <strong>已定位</strong>
                <span v-for="LYH_stop in LYH_stops.user_waypoints" :key="LYH_stop.name">{{ LYH_stop.name }}</span>
              </div>
              <LYH_StopPicker :pending="LYH_stops.pending" :choices="LYH_choices" @choose="LYH_chooseStop" />
            </div>

          </div>
          <div class="sidebar-submit">
            <button type="button" class="generate-btn" :disabled="!canGenerate || generating" @click="generatePlan">
              <span>{{ generating ? '正在生成行程' : '生成行程' }}</span>
              <el-icon v-if="generating" class="is-loading" aria-hidden="true"><Loading /></el-icon>
              <el-icon v-else aria-hidden="true"><ArrowRight /></el-icon>
            </button>
          </div>
        </template>

        <!-- AI 结果区 -->
        <div v-else class="sidebar-result">
          <div class="result-header">
            <button class="back-btn" @click="resetForm">
              ← 返回编辑
            </button>
            <div class="atlas-result-actions">
              <button v-if="LYH_hasSlotInfo" class="atlas-redo" :disabled="LYH_groupControlsLocked"
                @click="regeneratePlan">整组重做</button>
              <div class="atlas-run-status">
                <span class="atlas-run-meter" aria-hidden="true">
                  <i v-for="LYH_slot in 3" :key="LYH_slot" :class="{ 'is-ready': LYH_slot <= LYH_completeCount }"></i>
                </span>
                <span class="result-header__status">{{ LYH_statusText }}</span>
              </div>
            </div>
            <button type="button" class="LYH_foldPanel" aria-label="收起行程面板"
              aria-controls="LYH_tripPanel" :aria-expanded="sidebarExpanded" @click="LYH_setPanel(false)">
              <el-icon aria-hidden="true"><ArrowLeft /></el-icon>收起
            </button>
          </div>

          <div class="atlas-book-title">
            <h1>{{ form.title?.trim() || `潮汕${form.days}日行` }}</h1>
          </div>

          <section v-if="LYH_attention" class="LYH_noteTime" aria-label="路书时间提醒">
            <p><strong>第{{ LYH_attention.day }}天待核</strong>　{{ LYH_attention.detail }}</p>
            <div v-if="LYH_otherPlans.length">查看无时间冲突的方案
              <button type="button" v-for="LYH_choice of LYH_otherPlans" :key="LYH_choice.plan_id"
                @click="onLegendClick(LYH_choice.plan_id)">方案 {{ LYH_choice.plan_id }} ↗</button>
            </div>
          </section>
          <div v-if="LYH_displayRows.length" class="LYH_roadTable" aria-label="每日车程，含住宿接驳">
            <button v-for="LYH_row of LYH_displayRows" type="button" :disabled="LYH_row.pending" :key="LYH_row.route.day"
              :aria-pressed="LYH_dayPick===LYH_row.route.day" @click="LYH_frameDay(LYH_row.route)"
              :title="LYH_row.route.title+' · 车程含住宿接驳'">
              <b>第{{ LYH_row.route.day }}天</b><span>{{ LYH_row.stops }} 站</span>
              <i><em :style="{ transform:'scaleX('+LYH_row.share+')' }"></em></i>
              <span>{{ LYH_row.label }}</span>
            </button>
          </div>
          <LYH_MealBook v-if="currentResultPlan" :key="currentResultPlan.plan_id" :plan="currentResultPlan" />
          <div class="LYH-road-progress" v-if="LYH_pendingClock.size && LYH_progress.total > LYH_progress.done">
            <span>已核实　{{ LYH_progress.done }} / {{ LYH_progress.total }} 段<small v-if="LYH_progress.retried"> · 重试 {{ LYH_progress.retried }} 次</small></span>
            <progress aria-label="本轮已处理路段" :max="LYH_progress.total" :value="LYH_progress.done" />
          </div>
          <div v-if="LYH_progress.failed || LYH_gaps" class="LYH_recheck" role="status">
            <span>虚线仅示方向，{{ LYH_progress.failed ? LYH_progress.failed + ' 段' : '部分路段' }}待核实。</span>
            <button type="button" :disabled="generating || !!LYH_pendingClock.size" @click="LYH_recheck">补查缺段</button>
          </div>
          <div v-if="generating" class="LYH_journeyProgress" aria-label="各方案生成进度">
            <div v-for="LYH_id in ['A','B','C']" :key="LYH_id" :class="LYH_progressState(LYH_id)">
              <b>{{ LYH_id }}</b>
              <span>{{ ({complete:'已成行',failed:'未成行',missing:'待补齐'})[LYH_progressState(LYH_id)] || '排程中' }}</span>
            </div>
          </div>

          <div class="result-map">
            <MapContainer
              ref="resultMapRef"
              :LYH_paperMap="true"
              height="168px"
              :center="mapResultData.center"
              :markers="streamPlans.length ? LYH_emptyAtlasMarkers : mapResultData.markers"
              :heatmapData="mapResultData.heatmapData"
              :enableZoomFilter="true"
              :enableHoverInfo="true"
              :heatmapMinZoom="15"
              :interactive="true"
              :showRouteLegend="false"
              :showCongestionLegend="false"
              @plan-legend-click="onLegendClick"
              @ready="onResultMapReady"
            />
          </div>

          <!-- 流式叙述文本 -->
          <div v-if="generating && streamNarration" class="stream-narration">
            <p>{{ streamNarration }}</p>
          </div>

          <!-- 离线方案警告 -->
          <div v-if="planResult?._offline" class="offline-banner">
            AI 暂不可用，当前为离线演示方案，部分信息可能不准确
          </div>

          <template v-if="LYH_hasSlotInfo">
            <details class="atlas-brief">
              <summary>共同要求</summary>
              <LYH_Pace v-if="form.days > 1" v-model:start="form.LYH_startClock" v-model:buffer="form.LYH_buffer" v-model:rest="form.LYH_rest" :disabled="LYH_groupControlsLocked" />
              <el-input v-model="form.LYH_brief" type="textarea" :rows="2" maxlength="1200"
                :disabled="LYH_groupControlsLocked" aria-label="三套路线的共同要求"
                placeholder="例如：保留广济桥，18:00 前回酒店" />
              <div v-if="LYH_stops.user_waypoints.length" class="folio-stops" aria-live="polite">
                <strong>已定位</strong>
                <span v-for="LYH_stop in LYH_stops.user_waypoints" :key="LYH_stop.name">{{ LYH_stop.name }}</span>
              </div>
              <LYH_StopPicker :pending="LYH_stops.pending" :choices="LYH_choices" @choose="LYH_chooseStop" />
            </details>
            <TripCard
              :plans="planResult.plans"
              :LYH_dayLayout="true"
              :LYH_atlasLayout="true"
              :savingEnabled="savingEnabled"
              :activePlanId="activeResultPlanId"
              :saved="hasBeenSaved"
              :sendingEmail="sendingEmail"
              :regeneratingPlanId="regeneratingPlanId"
              :refiningActivity="activityRefining"
              :operationLocked="isOperationLocked || LYH_pendingClock.has(currentResultPlan?.plan_id)"
              :LYH_checking="LYH_pendingClock.has(currentResultPlan?.plan_id)"
              :LYH_review="LYH_activeReview(currentResultPlan)"
              :LYH_writing="LYH_writing || !draftId || hasBeenSaved"
              @apply-times="LYH_adoptTimes"
              :LYH_groupActive="LYH_groupActive"
              @save="savePlan"
              @refresh="regenerateSinglePlan"
              @refine="openRefinePanel"
              @refine-activity="onRefineActivity"
              @export="exportPlanImage"
              @plan-change="onPlanTabChange"
              @send-email="sendTripEmail"
            />

            <!-- Refinement 调整面板（内嵌于结果区，避免破坏 v-if 链） -->
            <div v-if="showRefinePanel && activeResultPlanId === refiningPlanId" ref="refinePanelEl" class="refine-panel">
              <div class="refine-panel__header">
                <span>调整方案</span>
                <button class="refine-close-btn" @click="closeRefinePanel">✕</button>
              </div>

              <!-- 调整范围：整个方案 / 某天 / 某活动 -->
              <div class="refine-scope">
                <el-radio-group v-model="refineScope.type" size="small" :disabled="refining">
                  <el-radio-button value="plan">整个方案</el-radio-button>
                  <el-radio-button value="day">指定某天</el-radio-button>
                  <el-radio-button value="activity">指定活动</el-radio-button>
                </el-radio-group>
                <div v-if="refineScope.type !== 'plan'" class="refine-scope__selects">
                  <el-select v-model="refineScope.day" placeholder="选择哪一天" size="small" :disabled="refining">
                    <el-option v-for="d in refineDayOptions" :key="d.value" :label="d.label" :value="d.value" />
                  </el-select>
                  <el-select
                    v-if="refineScope.type === 'activity'"
                    v-model="refineScope.activityName"
                    placeholder="选择要调整的活动"
                    size="small"
                    :disabled="refining || !refineScope.day"
                  >
                    <el-option v-for="a in refineActivityOptions" :key="a" :label="a" :value="a" />
                  </el-select>
                </div>
                <div v-if="LYH_scopeIncomplete" class="refine-hint">
                  {{ LYH_scopeIncompleteHint }}
                </div>
              </div>

              <!-- 参数微调（折叠区，默认收起） -->
              <el-collapse v-model="refineCollapse" class="refine-params-collapse">
                <el-collapse-item title="参数微调（天数 / 预算 / 人数 / 偏好）" name="params">
                  <div class="refine-param-row">
                    <label>
                      天数
                      <span v-if="refineScope.type !== 'plan'" class="refine-param-hint">（仅整套调整可修改）</span>
                    </label>
                    <el-input-number
                      v-model="refineParams.days"
                      :min="1"
                      :max="14"
                      size="small"
                      controls-position="right"
                      :disabled="refineScope.type !== 'plan' || refining"
                    />
                  </div>
                  <div class="refine-param-row refine-param-row--slider">
                    <label>预算</label>
                    <el-slider
                      v-model="refineParams.budgetAmount"
                      :min="500"
                      :max="6000"
                      :step="100"
                      :marks="budgetMarks"
                      :format-tooltip="formatBudgetTooltip"
                      :disabled="refining"
                    />
                  </div>
                  <div class="refine-param-row">
                    <label>人数</label>
                    <div class="crowd-number-grid crowd-number-grid--compact">
                      <button
                        v-for="n in crowdNumberOptions" :key="n.value"
                        :class="['crowd-number-btn', { selected: refineParams.crowd_type === n.value }]"
                        :disabled="refining"
                        @click="refineParams.crowd_type = n.value"
                      >
                        {{ n.label }}
                      </button>
                    </div>
                  </div>
                  <div class="refine-param-row">
                    <label>偏好</label>
                    <div class="pref-grid pref-grid--compact">
                      <div
                        v-for="p in prefOptions" :key="p.value"
                        :class="['pref-card', { on: refineParams.preferences.includes(p.value) }]"
                        @click="!refining && toggleRefinePref(p.value)"
                      >
                        <span class="pref-label">{{ p.label }}</span>
                      </div>
                    </div>
                  </div>
                </el-collapse-item>
              </el-collapse>

              <!-- 快捷操作按钮 -->
              <div class="refine-quick-actions">
                <button
                  v-for="q in quickRefineOptions"
                  :key="q.label"
                  class="refine-quick-btn"
                  :disabled="refining"
                  @click="fillRefineInput(q.text)"
                ><JourneyMark :name="q.icon" /> {{ q.label }}</button>
              </div>

              <!-- 自由文本输入 -->
              <div class="refine-input-row">
                <el-input
                  v-model="refineInput"
                  placeholder="试试：把第二天的酒店换成300以内的"
                  maxlength="500"
                  :disabled="refining"
                  @keyup.enter="sendRefine"
                />
                <el-button
                  type="primary"
                  size="small"
                  :disabled="!canSendRefine || refining"
                  :loading="refining"
                  @click="sendRefine"
                >发送→</el-button>
              </div>

              <!-- 流式进度与取消 -->
              <div v-if="refining" class="refine-progress">
                <span class="refine-progress__spinner" />
                <span class="refine-progress__text">{{ LYH_refineProgress || '正在调整方案…' }}</span>
                <el-button size="small" plain @click="LYH_cancelRefine">取消调整</el-button>
              </div>

              <!-- 失败/超时/取消：面板内持久状态 -->
              <div
                v-if="LYH_refineStatus.message"
                :class="['refine-status', 'refine-status--' + LYH_refineStatus.state]"
                role="alert"
              >
                <div class="refine-status__text">{{ LYH_refineStatus.message }}</div>
                <div
                  v-if="LYH_refineStatus.state === 'error' || LYH_refineStatus.state === 'timeout'"
                  class="refine-status__actions"
                >
                  <el-button size="small" @click="sendRefine">重试</el-button>
                </div>
              </div>

              <!-- 调整结果预览 -->
              <div v-if="refineStreamPlan" class="refine-result">
                <div v-if="refineStreamPlan.LYH_preview_summary" class="refine-result__preview-label">
                  {{ refineStreamPlan.LYH_preview_summary }}
                </div>
                <div class="refine-result__summary">{{ refineStreamPlan.summary || '调整完成' }}</div>
                <div v-if="refineStreamPlan.LYH_budget_check">
                  {{ refineStreamPlan.LYH_budget_check.status }} · 已有参考费用 ¥{{ refineStreamPlan.LYH_budget_check.reference }}
                </div>

                <!-- 逐日差异：旧方案 → 预览方案 -->
                <div v-if="LYH_refineDiff" class="refine-diff">
                  <div class="refine-diff__title">
                    变更对比（旧方案 → 本次预览）
                    <span class="refine-diff__count">
                      {{ LYH_refineDiff.changedDays.length }} 天有改动 · {{ LYH_refineDiff.unchangedDays.length }} 天未改动
                    </span>
                  </div>
                  <div
                    v-for="day in LYH_refineDiff.days"
                    :key="day.day"
                    :class="['refine-diff__day', { 'refine-diff__day--unchanged': day.unchangedDay }]"
                  >
                    <div class="refine-diff__day-head">
                      <span>Day {{ day.day }} · {{ day.title }}</span>
                      <span v-if="day.unchangedDay" class="refine-diff__tag refine-diff__tag--same">未改动</span>
                      <span v-else class="refine-diff__tag refine-diff__tag--changed">已调整</span>
                    </div>
                    <template v-if="!day.unchangedDay">
                      <div
                        v-for="(item, idx) in day.added"
                        :key="'add-' + idx"
                        class="refine-diff__line refine-diff__line--added"
                      >＋ {{ item.time }} {{ item.name }}</div>
                      <div
                        v-for="(item, idx) in day.removed"
                        :key="'del-' + idx"
                        class="refine-diff__line refine-diff__line--removed"
                      >－ {{ item.time }} {{ item.name }}</div>
                      <div
                        v-for="(item, idx) in day.adjusted"
                        :key="'adj-' + idx"
                        class="refine-diff__line refine-diff__line--adjusted"
                      >～ {{ item.before.time }} {{ item.before.name }} → {{ item.after.time }} {{ item.after.name }}</div>
                      <div v-if="day.unchanged.length" class="refine-diff__line refine-diff__line--same">
                        未改动：{{ day.unchanged.map(a => a.name).join('、') }}
                      </div>
                    </template>
                  </div>
                </div>

                <div class="refine-result__actions">
                  <el-button size="small" @click="undoRefine">撤销</el-button>
                  <el-button
                    size="small"
                    type="primary"
                    :disabled="!LYH_refineConfirmable"
                    @click="confirmRefine"
                  >确认替换</el-button>
                </div>
              </div>
            </div>
          </template>

          <div v-else-if="planResult?.days?.length" class="plan-fallback">
            <div class="plan-days-compact">
              <div v-for="day in planResult.days" :key="day.day" class="plan-day-compact">
                <div class="plan-day-head">
                  <span class="day-badge">Day {{ day.day }}</span>
                  <strong>{{ day.title }}</strong>
                </div>
                <div class="plan-day-spots">
                  <div v-for="spot in day.spots" :key="spot.name" class="plan-spot">
                    <span class="spot-dur">{{ spot.duration }}</span>
                    <span class="spot-name">{{ spot.name }}</span>
                    <el-tag size="small">{{ spot.type }}</el-tag>
                  </div>
                </div>
              </div>
            </div>
            <div class="result-actions">
              <el-button type="primary" @click="savePlan()">保存行程</el-button>
              <el-button @click="regeneratePlan">重新生成</el-button>
            </div>
          </div>

          <!-- 生成中 loading 态：不显示失败提示 -->
          <div v-else-if="generating" class="plan-generating">
            <div class="plan-generating__icon">
              <el-icon class="is-loading" :size="36"><Loading /></el-icon>
            </div>
            <p class="plan-generating__title">AI 正在为您生成方案，请稍候...</p>
            <p class="plan-generating__hint">正在按主题选点并核对日程，可先查看生成进度。</p>
          </div>
          <!-- 真正失败：生成已完成但无结果 -->
          <div v-else class="plan-empty">
            <p>AI 未能成功生成方案，请重试</p>
            <el-button type="primary" @click="regeneratePlan">重新生成</el-button>
          </div>
        </div>
      </div>
    </aside>

    <!-- ===== 全屏地图 ===== -->
    <div class="map-main" :class="{ 'atlas-map--itinerary': hasResult, 'atlas-comparing': showAllRoutes }">
      <!-- 左上角搜索 — 跟随侧边栏宽度动态偏移 -->
      <div class="map-search-wrapper">
        <MapSearch :map-instance="discoveryMapInst" @select="onLocationSelect" />
      </div>

      <!-- 右上角地点列表 -->
      <SearchLocationList
        :locations="tripStore.searchedLocations"
        @toggle="onLocationToggle"
        @delete="onLocationDelete"
      />

      <div v-if="discoveryLoading" class="map-loading-overlay">
        <el-icon class="is-loading" :size="40"><Loading /></el-icon>
        <p>正在加载探索地图...</p>
      </div>
      <MapContainer
        :LYH_paperMap="true"
        v-else
        ref="discoveryMapRef"
        height="100%"
        :center="discoveryMapData.center"
        :zoom="11"
        :markers="hasResult && !LYH_atlasShowPlaces ? LYH_emptyAtlasMarkers : discoveryMapData.markers"
        :LYH_illustratedMap="true"
        :heatmapData="discoveryMapData.heatmapData"
        :enableZoomFilter="true"
        :enableHoverInfo="true"
        :heatmapMinZoom="15"
        :interactive="true"
        :showCongestionLegend="discoveryDriving.hasCongestion.value"
        @ready="onDiscoveryMapReady"
      />

      <button v-if="hasResult && !sidebarExpanded && !LYH_showNights && !LYH_focus"
        class="LYH_mapFolio" type="button" @click="LYH_setPanel(true)">
        <b>{{ showAllRoutes ? '合览' : '方案 '+activeResultPlanId }}</b>
        <span v-if="LYH_progress.failed || LYH_gaps">有待核路段 · 查看</span>
        <span v-else-if="LYH_pendingClock.size && LYH_progress.total">核路中　{{ LYH_progress.done }} / {{ LYH_progress.total }}</span>
        <span v-else-if="LYH_attention">第{{ LYH_attention.day }}天时间待核 · 查看</span>
        <span v-else-if="LYH_currentRow">第{{ LYH_dayPick }}天 · {{ LYH_currentRow.stops }} 站 · {{ LYH_currentRow.label }}</span>
        <span v-else>{{ form.days }} 日路书 · 展开行程</span>
        <span aria-hidden="true">›</span>
      </button>
      <button v-if="hasResult" type="button" class="atlas-discovery-toggle" :aria-pressed="LYH_atlasShowPlaces"
        @click="LYH_atlasShowPlaces = !LYH_atlasShowPlaces">周边地点</button>
      <div v-if="hasResult" class="atlas-map-key" :style="{ '--plan-ink': showAllRoutes ? '#215661' : LYH_ATLAS_PLAN_COLORS[activeResultPlanId] }" aria-hidden="true">
        <span><i class="atlas-key-line"></i> 行程路线</span>
        <span><i class="atlas-key-point"></i> 游览点</span>
        <span v-if="LYH_mapNights.length"><i class="folio-leg-key"></i> 住宿转场</span>
        <span v-if="LYH_gaps"><i class="folio-gap"></i> 虚线为示意</span>
      </div>

      <button type="button" v-if="LYH_focus && !LYH_showNights" class="folio-focus" @click="LYH_frameDay(null)" aria-label="回到全程">
        <strong>{{ LYH_focus.title }}</strong><span>{{ LYH_focus.status }}　×</span>
      </button>
      <section v-if="LYH_showNights && LYH_mapNights.length" class="folio-night-sheet" aria-label="住宿转场" @keydown.esc="LYH_showNights = false">
        <header>住宿转场<button type="button" aria-label="关闭住宿转场" @click="LYH_showNights=false">×</button></header>
        <article v-for="LYH_stay in LYH_mapNights" :key="LYH_stay.day">
          <strong>第{{ LYH_stay.day }}晚 · {{ LYH_stay.hotel?.name || LYH_stay.issue }}</strong>
          <p v-if="LYH_stay.issue && LYH_stay.hotel">{{ LYH_stay.issue }}</p>
          <template v-if="!LYH_stay.issue">
            <button v-for="LYH_leg in LYH_stay.links" :key="LYH_leg.key" type="button"
              :disabled="!LYH_leg.line" @click="LYH_frameDay({polylines:[LYH_leg.line]}, LYH_leg)">
              <span>{{ LYH_leg.label }}</span><small>{{ LYH_leg.status }}</small>
            </button>
          </template>
        </article>
      </section>
      <!-- 方案路线切换条 -->
      <div v-if="hasResult" class="route-switcher" role="group" aria-label="地图方案"
        :style="{ '--choices': routeLegend.length + 1, '--selection': showAllRoutes ? 0 : routeLegend.findIndex(LYH_item => LYH_item.planId === activeResultPlanId) + 1 }">
        <div v-if="LYH_daysOnMap.length > 1" class="folio-days" role="group" aria-label="缩放到当天路线">
          <button type="button"  :aria-pressed="!LYH_dayPick && !LYH_focus" @click="LYH_frameDay(null)">全程</button>
          <button v-if="LYH_mapNights.length" type="button" class="folio-stay-toggle" :aria-expanded="LYH_showNights" @click="LYH_showNights=!LYH_showNights">住宿</button>
          <button v-for="LYH_day in LYH_daysOnMap" :key="LYH_day.day" type="button"
            :aria-pressed="LYH_dayPick===LYH_day.day" :title="LYH_day.title" @click="LYH_frameDay(LYH_day)">第{{ LYH_day.day }}天</button>
        </div>
        <button
          :class="['rs-btn', { 'rs-btn--active': showAllRoutes }]"
          :aria-pressed="showAllRoutes" @click="showAllPlans()"
        >全部方案</button>
        <button
          v-for="item in routeLegend"
          :key="item.planId"
          :class="['rs-btn', { 'rs-btn--active': !showAllRoutes && activeResultPlanId === item.planId }]"
          :aria-pressed="!showAllRoutes && activeResultPlanId === item.planId" @click="onLegendClick(item.planId)"
        >
          <span class="rs-dot" :style="{ background: item.color }"></span>
          {{ item.label }}
        </button>
      </div>
      <!-- 底部统计栏 -->
      <dl class="map-stats-bar" aria-label="平台资源总数，包括尚未定位的条目">
        <div><dt><JourneyMark name="bowl" /> 美食</dt><dd>{{ discoveryStats.foodCount }}<span>条</span></dd></div>
        <div><dt><JourneyMark name="roof" /> 非遗</dt><dd>{{ discoveryStats.heritageCount }}<span>项</span></dd></div>
        <div><dt><JourneyMark name="lantern" /> 民俗</dt><dd>{{ discoveryStats.eventCount }}<span>场</span></dd></div>
        <div><dt><JourneyMark name="inn" /> 酒店</dt><dd>{{ discoveryStats.hotelCount }}<span>家</span></dd></div>
      </dl>
    </div>

    <!-- ===== 移动端底部标签栏 ===== -->
    <div class="mobile-tab-bar" @click="mobilePanelOpen = !mobilePanelOpen">
      <span><JourneyMark name="route" /> 出发</span>
      <span><JourneyMark name="person" /> 人群</span>
      <span><JourneyMark name="bowl" /> 偏好</span>
      <span :class="{ 'tab-generate': canGenerate }"><JourneyMark name="book" /> {{ generating ? '规划中' : '生成' }}</span>
    </div>

    <!-- ===== 跨区域确认弹窗 ===== -->
    <el-dialog
      v-model="regionConfirmVisible"
      title="该地点超出潮汕区域"
      width="420px"
      :close-on-click-modal="false"
      center
    >
      <div class="region-dialog-body">
        <p>
          <strong>"{{ pendingRegionLoc?.name }}"</strong>
          位于{{ pendingRegionLoc?.address || '非潮汕地区' }}，不在潮汕地区
          （汕头/潮州/揭阳/汕尾）范围内。
        </p>
        <p>是否仍然将其加入行程？</p>
        <div class="region-reason-input">
          <label>加入原因（选填）：</label>
          <el-input
            v-model="regionReason"
            placeholder="例如：参加朋友婚礼、商务出差..."
            maxlength="200"
            type="textarea"
            :rows="2"
          />
        </div>
      </div>
      <template #footer>
        <el-button @click="onRegionCancel">取消</el-button>
        <el-button type="primary" @click="onRegionConfirm">仍然加入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import LYH_MealBook from '@/components/business/LYH_MealBook.vue'
import { ref, shallowRef, reactive, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRouter, onBeforeRouteLeave } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, ArrowRight, Guide, Loading } from '@element-plus/icons-vue'
import { foodApi } from '@/api/food'
import { heritageApi } from '@/api/heritage'
import { eventApi } from '@/api/event'
import { hotelApi } from '@/api/hotel'
import { dashboardApi } from '@/api/dashboard'
import { tripApi } from '@/api/trip'
import { userApi } from '@/api/user'
import { useUserStore } from '@/stores/user'
import { useSSE, streamFetch } from '@/composables/useSSE'
import { LYH_makePreferenceSnapshot } from '@/utils/LYH_routePreferences'
import { LYH_createRefineGate } from '@/utils/LYH_refineGate'
import { exportTripWithMap } from '@/composables/useExport'
import TripCard from '@/components/business/TripCard.vue'
import MapContainer from '@/components/common/MapContainer.vue'
import BackButton from '@/components/common/BackButton.vue'
import MapSearch from '@/components/business/MapSearch.vue'
import SearchLocationList from '@/components/business/SearchLocationList.vue'
import { LYH_saveTimes } from '@/utils/LYH_syncTimes.js'
import { LYH_schedule, LYH_reviewRoads } from '@/utils/LYH_schedule.js'
import { LYH_nights, LYH_withStays, LYH_legView } from '@/utils/LYH_overnight.js'
import LYH_StopPicker from '@/components/business/LYH_StopPicker.vue'
import { LYH_collectStops } from '@/utils/LYH_collectStops.js'
import { planToMapData, platformDataToMapData, extractPlanWaypoints, extractPlanMicroStops, extractPlanServicePoints, extractDailyActivityNodes, extractHotelsForMap, extractPlanDaySegments } from '@/utils/mapAdapter'
import { useRouteDriving, LYH_ATLAS_PLAN_COLORS, LYH_setRouteRound } from '@/composables/useRouteDriving'
import {
  LYH_SLOT_IDS,
  LYH_isCompleteCard,
  LYH_slotStateOf,
  LYH_orderedPlans,
  LYH_draftPlans,
  LYH_slotActionsEnabled,
  LYH_enrichmentEntry,
  LYH_createRoundTracker,
} from '@/utils/LYH_planRound'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { LYH_journeyMarkHtml } from '@/utils/journeyMarks'
import { useTripStore } from '@/stores/trip'
import { isInChaoshanRegion } from '@/utils/geo'
import { loadAMap } from '@/utils/loadAmap'

const router = useRouter()
const tripStore = useTripStore()

// ── 侧边栏状态 ──
const isMobile = useMediaQuery('(max-width: 768px)')
const LYH_chapter = ref(0)
const LYH_paper = ref(null)
function LYH_offsets() {
  const LYH_body = LYH_paper.value
  const LYH_top = LYH_body.getBoundingClientRect().top
  return [0, ...['.crowd-number-grid', '#trip-title'].map(LYH_field => {
    const LYH_node = LYH_body.querySelector(LYH_field).closest('.form-group')
    return Math.min(LYH_body.scrollHeight - LYH_body.clientHeight,
      LYH_node.getBoundingClientRect().top - LYH_top + LYH_body.scrollTop - 8)
  })]
}
function LYH_readPosition() {
  if (!LYH_paper.value) return
  const LYH_pos = LYH_paper.value.scrollTop
  LYH_chapter.value = LYH_pos < 2 ? 0 : LYH_offsets().findLastIndex(LYH_at => LYH_pos + 3 >= LYH_at)
}
function LYH_turn(LYH_i) {
  LYH_paper.value.scrollTo({ top:LYH_offsets()[LYH_i], behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
  LYH_chapter.value = LYH_i
}
watch(LYH_paper, () => { LYH_chapter.value = 0 })

const LYH_desktopOpen = ref(true)
const LYH_openButton = ref(null)
const mobilePanelOpen = ref(false)

// ── 移动端面板拖拽调节高度（仅手柄触摸触发；手柄桌面端 display:none，不影响桌面） ──
const sheetHeight = ref(null)     // px；null = 使用 CSS 默认 55vh
const sheetDragging = ref(false)
let sheetStartY = 0
let sheetStartH = 0
let sheetMoved = false            // 区分轻点（收起）与拖拽（调高度）

const sheetStyle = computed(() => {
  if (!isMobile.value || !mobilePanelOpen.value || sheetHeight.value == null) return {}
  return { height: sheetHeight.value + 'px' }
})

function onSheetTouchStart(e) {
  if (!mobilePanelOpen.value) return
  const sidebar = e.currentTarget.closest('.map-sidebar')
  sheetStartH = sidebar ? sidebar.getBoundingClientRect().height : window.innerHeight * 0.55
  sheetStartY = e.touches[0].clientY
  sheetMoved = false
  sheetDragging.value = true
  document.addEventListener('touchmove', onSheetTouchMove, { passive: false })
  document.addEventListener('touchend', onSheetTouchEnd)
}

function onSheetTouchMove(e) {
  const dy = e.touches[0].clientY - sheetStartY
  if (Math.abs(dy) > 5) sheetMoved = true
  if (!sheetMoved) return
  e.preventDefault() // 拖拽时禁止页面滚动
  const maxH = window.innerHeight - 80   // 顶部至少留 80px 可见地图
  sheetHeight.value = Math.min(maxH, Math.max(80, sheetStartH - dy))
}

function onSheetTouchEnd() {
  sheetDragging.value = false
  document.removeEventListener('touchmove', onSheetTouchMove)
  document.removeEventListener('touchend', onSheetTouchEnd)
  // 拖到很低 → 视为收起，下次打开恢复默认高度
  if (sheetMoved && sheetHeight.value !== null && sheetHeight.value < 140) {
    mobilePanelOpen.value = false
    sheetHeight.value = null
  }
}

function onSheetHandleClick() {
  if (sheetMoved) { sheetMoved = false; return } // 拖拽结束后的合成 click，忽略
  mobilePanelOpen.value = false
}

// 桌面面板和移动底栏分别记住开合状态，不随指针移动切换。
const sidebarExpanded = computed(() => isMobile.value ? mobilePanelOpen.value : LYH_desktopOpen.value)
function LYH_setPanel(LYH_open) {
  if (isMobile.value) mobilePanelOpen.value = LYH_open
  else LYH_desktopOpen.value = LYH_open
  nextTick(() => {
    const LYH_button = LYH_open
      ? LYH_openButton.value?.closest('.map-sidebar')?.querySelector('.LYH_foldPanel')
      : LYH_openButton.value
    LYH_button?.focus({ preventScroll: true })
  })
}

// ── 表单（从 localStorage 恢复或使用默认值）──
const form = reactive({
  title: tripStore.hasSavedPlans ? tripStore.form.title : '',
  origin: tripStore.hasSavedPlans ? tripStore.form.origin : '广州',
  days: tripStore.hasSavedPlans ? tripStore.form.days : 3,
  budgetAmount: tripStore.hasSavedPlans && tripStore.form.budgetAmount ? tripStore.form.budgetAmount : 2000,
  LYH_brief: tripStore.form.LYH_brief || '',
  LYH_startClock: tripStore.form.LYH_startClock || '',
  LYH_buffer: tripStore.form.LYH_buffer ?? 15,
  LYH_rest: tripStore.form.LYH_rest ?? 9,
  LYH_choices: tripStore.form.LYH_choices || {},
  crowd_type: tripStore.hasSavedPlans ? tripStore.form.crowd_type : '2',
  preferences: tripStore.hasSavedPlans && tripStore.form.preferences?.length
    ? tripStore.form.preferences : ['美食', '非遗'],
  get budget() {
    if (this.budgetAmount <= 2000) return 'low'
    if (this.budgetAmount <= 4500) return 'mid'
    return 'high'
  },
})

const budgetTypeLabel = computed(() => {
  if (form.budget === 'low') return '经济型'
  if (form.budget === 'mid') return '舒适型'
  return '豪华型'
})

const budgetMarks = {
  500: '500',
  2000: '2000',
  4500: '4500',
  6000: '6000',
}

function formatBudgetTooltip(val) {
  return '¥' + val + ' / 人'
}

const canGenerate = computed(() =>
  form.days >= 1 && form.days <= 14 &&
  form.crowd_type &&
  form.preferences.length > 0 &&
  form.title.trim()
)

// ── AI 生成（SSE 流式）──
const { streamTripPlan, abort: abortSSE } = useSSE()
const discoveryMapRef = ref(null)
const discoveryMapInst = shallowRef(null)
const resultMapInst = shallowRef(null)
const resultMapRef = ref(null)
const generating = ref(false)
const streamPlans = ref(tripStore.hasSavedPlans ? [...tripStore.streamPlans] : [])
const streamNarration = ref(tripStore.streamNarration || '')
const savingEnabled = ref(tripStore.hasSavedPlans)
const hasBeenSaved = ref(false)
const savedTripId = ref(null)        // 保存成功后记录 plan ID，供发送邮件使用
const sendingEmail = ref(false)      // 邮件发送中 loading 状态
const draftId = ref(tripStore.draftId || null)
let LYH_savePending = false
let LYH_draftRequest = Promise.resolve()
const offlineFallback = ref(null)
const activeResultPlanId = ref(tripStore.activeResultPlanId || null)
const showAllRoutes = ref(!activeResultPlanId.value)

// ── RP-003：轮次与固定槽位 ──
const LYH_tracker = LYH_createRoundTracker()   // 轮次号 + 本轮计数 + 增量缓存
const LYH_groupActive = ref(false)             // 整组进行中（含重连中）→ TripCard 的 LYH_groupActive
const LYH_reconnect = ref(null)                // { attempt, max } | null
const LYH_streamError = ref('')                // 流内 error 文案（不结束整组）
const LYH_endReason = ref('')                  // 'done' | 'exhausted' | 'cancelled'
const LYH_roundKnown = ref(false)              // 本会话是否跑过一轮（恢复的旧卡片沿用现状文案）
const LYH_announcement = ref('')               // 常驻播报区文本
const LYH_lastCompletePlanId = ref(null)       // 小地图保持的上一张完整卡片
let LYH_roundPreviousCount = 0                 // 本轮开始时保留的上一版套数

// 打点埋点：仅本地 console + 内存环形缓冲，不上报网络
const LYH_traceLog = []
function LYH_trace(LYH_event, LYH_detail) {
  if (LYH_traceLog.length >= 200) LYH_traceLog.shift()
  LYH_traceLog.push({ t: Date.now(), event: LYH_event, ...(LYH_detail || {}) })
  console.debug('[RP-003]', LYH_event, LYH_detail || '')
}

function LYH_announce(LYH_text) {
  if (LYH_text) LYH_announcement.value = LYH_text
}

/** 重连成功后收到新事件：状态行回到正常进度文案。 */
function LYH_clearReconnect(LYH_round) {
  if (LYH_reconnect.value && LYH_tracker.clearReconnect(LYH_round)) {
    LYH_reconnect.value = null
  }
}

// ── 用户搜索地点 → 地图标记管理 ──
const locationMarkers = new Map() // id → AMap.Marker
const interestMarkers = [] // { marker, type: 'favorite' | 'folk_event' }

/** HTML 转义，防止名称含特殊字符时破坏标记渲染 */
function _escapeHtml(str) {
  if (!str) return ''
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

// 用户兴趣数据（收藏+点击）
const userInterests = ref({
  favorited_foods: [],
  favorited_heritages: [],
  top_communities: [],
  top_folk_events: [],
})
const userStore = useUserStore()

// 跨区域确认弹窗状态
const regionConfirmVisible = ref(false)
const pendingRegionLoc = ref(null)
const pendingRegionIndex = ref(-1)
const regionReason = ref('')

/** 手选地点的状态通过图标和边框一起区分。 */
function _buildLocationMarkerHTML(activated) {
  const LYH_size = isMobile.value ? 24 : 32
  const LYH_state = activated ? ' is-active' : ''
  return `<span class="journey-poi journey-poi--selected${LYH_state}" style="--poi-size:${LYH_size}px">${LYH_journeyMarkHtml('pin')}</span>`
}

/** 创建/获取地点在地图上的 AMap.Marker */
async function _ensureLocationMarker(loc) {
  if (locationMarkers.has(loc.id)) return locationMarkers.get(loc.id)

  const map = discoveryMapInst.value
  if (!map) return null

  try {
    const AMap = await loadAMap()
    const content = _buildLocationMarkerHTML(loc.activated)
    const half = isMobile.value ? -12 : -16
    const marker = new AMap.Marker({
      position: [loc.lng, loc.lat],
      content,
      offset: new AMap.Pixel(half, half),
      zIndex: 90,
    })
    marker.on('click', () => {
      const info = [_escapeHtml(loc.name), _escapeHtml(loc.address)].filter(Boolean).join(' — ')
      const reasonHTML = loc.reason
        ? `<br><span style="color:#999;font-size:12px">用户说明：${_escapeHtml(loc.reason)}</span>`
        : ''
      const infoWindow = new AMap.InfoWindow({
        content: `<div style="padding:4px 8px;font-size:13px;max-width:240px">${info}${reasonHTML}</div>`,
        offset: new AMap.Pixel(0, -36),
      })
      infoWindow.open(map, marker.getPosition())
    })
    map.add(marker)
    locationMarkers.set(loc.id, marker)
    return marker
  } catch (e) {
    console.warn('[TripCreate] 创建标记失败:', e)
    return null
  }
}

/** 更新地点标记颜色 */
async function _updateLocationMarker(loc) {
  const marker = locationMarkers.get(loc.id)
  if (!marker) return
  try {
    marker.setContent(_buildLocationMarkerHTML(loc.activated))
    // 跨断点（如旋转屏幕）后尺寸变化，锚点偏移需同步刷新
    const AMap = await loadAMap()
    const half = isMobile.value ? -12 : -16
    marker.setOffset(new AMap.Pixel(half, half))
  } catch (e) {
    console.warn('[TripCreate] 更新标记失败:', e)
  }
}

/** 移除地点标记 */
function _removeLocationMarker(id) {
  const marker = locationMarkers.get(id)
  if (marker) {
    try { marker.remove() } catch { /* ignore */ }
    locationMarkers.delete(id)
  }
}

// ── 用户兴趣标记（收藏+民俗）──

/** 收藏和民俗沿用地图的单色印记。 */
function _buildInterestMarkerHTML(type) {
  const LYH_size = isMobile.value ? 24 : 32
  const LYH_favorite = type === 'favorite'
  const LYH_kind = LYH_favorite ? 'saved' : 'festival'
  const LYH_mark = LYH_favorite ? 'bookmark' : 'lantern'
  return `<span class="journey-poi journey-poi--${LYH_kind}" style="--poi-size:${LYH_size}px">${LYH_journeyMarkHtml(LYH_mark)}</span>`
}

/** 清除所有兴趣标记 */
function _clearInterestMarkers() {
  for (const item of interestMarkers) {
    try { item.marker.remove() } catch { /* ignore */ }
  }
  interestMarkers.length = 0
}

/** 获取用户兴趣数据并在全屏地图上渲染标记 */
async function fetchUserInterests() {
  if (!userStore.isLoggedIn || !discoveryMapInst.value) return

  try {
    const data = await userApi.getTripInterests()
    userInterests.value = data

    // 清除旧标记
    _clearInterestMarkers()

    // 渲染收藏的美食 ⭐
    for (const f of (data.favorited_foods || [])) {
      if (f.lat == null || f.lng == null) continue
      try {
        const marker = new discoveryMapInst.value.AMap.Marker({
          position: [f.lng, f.lat],
          content: _buildInterestMarkerHTML('favorite'),
          offset: new discoveryMapInst.value.AMap.Pixel(isMobile.value ? -12 : -16, isMobile.value ? -12 : -16),
          zIndex: 80,
        })
        discoveryMapInst.value.add(marker)
        interestMarkers.push({ marker, type: 'favorite' })
        // 点击弹窗
        marker.on('click', () => {
          const info = new discoveryMapInst.value.AMap.InfoWindow({
            content: `<div style="padding:4px 8px;font-size:13px;"><strong>${_escapeHtml(f.name)}</strong><br/><span style="color:#999;">已收藏的美食${f.address ? ' · ' + _escapeHtml(f.address) : ''}</span></div>`,
            offset: new discoveryMapInst.value.AMap.Pixel(0, -36),
          })
          info.open(discoveryMapInst.value, marker.getPosition())
        })
      } catch (e) { /* ignore single marker failure */ }
    }

    // 渲染收藏的非遗 ⭐
    for (const h of (data.favorited_heritages || [])) {
      if (h.lat == null || h.lng == null) continue
      try {
        const marker = new discoveryMapInst.value.AMap.Marker({
          position: [h.lng, h.lat],
          content: _buildInterestMarkerHTML('favorite'),
          offset: new discoveryMapInst.value.AMap.Pixel(isMobile.value ? -12 : -16, isMobile.value ? -12 : -16),
          zIndex: 80,
        })
        discoveryMapInst.value.add(marker)
        interestMarkers.push({ marker, type: 'favorite' })
        marker.on('click', () => {
          const info = new discoveryMapInst.value.AMap.InfoWindow({
            content: `<div style="padding:4px 8px;font-size:13px;"><strong>${_escapeHtml(h.name)}</strong><br/><span style="color:#999;">已收藏的非遗${h.address ? ' · ' + _escapeHtml(h.address) : ''}</span></div>`,
            offset: new discoveryMapInst.value.AMap.Pixel(0, -36),
          })
          info.open(discoveryMapInst.value, marker.getPosition())
        })
      } catch (e) { /* ignore */ }
    }

    // 渲染 Top 民俗活动 🔵
    for (const ev of (data.top_folk_events || [])) {
      if (ev.lat == null || ev.lng == null) continue
      try {
        const marker = new discoveryMapInst.value.AMap.Marker({
          position: [ev.lng, ev.lat],
          content: _buildInterestMarkerHTML('folk_event'),
          offset: new discoveryMapInst.value.AMap.Pixel(isMobile.value ? -12 : -16, isMobile.value ? -12 : -16),
          zIndex: 81,
        })
        discoveryMapInst.value.add(marker)
        interestMarkers.push({ marker, type: 'folk_event' })
        marker.on('click', () => {
          const info = new discoveryMapInst.value.AMap.InfoWindow({
            content: `<div style="padding:4px 8px;font-size:13px;"><strong>${_escapeHtml(ev.name)}</strong><br/><span style="color:#999;">感兴趣的民俗活动 · 浏览${ev.click_count || 1}次</span></div>`,
            offset: new discoveryMapInst.value.AMap.Pixel(0, -36),
          })
          info.open(discoveryMapInst.value, marker.getPosition())
        })
      } catch (e) { /* ignore */ }
    }
  } catch (e) {
    console.warn('[TripCreate] 获取用户兴趣数据失败:', e)
    // 静默降级，不影响主流程
  }
}

/** 用户从搜索建议中选中一个地点 */
async function onLocationSelect(loc) {
  // 校验坐标有效性
  if (loc.lng == null || loc.lat == null || isNaN(loc.lng) || isNaN(loc.lat)) {
    console.warn('[TripCreate] 无效坐标:', loc)
    return
  }

  // 补充区域判定
  const enriched = {
    ...loc,
    outOfRegion: !isInChaoshanRegion(loc.lng, loc.lat),
    address: loc.address || '',
  }

  // 去重
  const added = tripStore.addLocation(enriched)
  if (!added) {
    // 已存在 → 直接定位
    const map = discoveryMapInst.value
    if (map) {
      map.setCenter([loc.lng, loc.lat])
      map.setZoom(15)
    }
    return
  }

  // 创建红色标记
  const stored = tripStore.searchedLocations.find(l => l.id === loc.id)
  if (stored) {
    await _ensureLocationMarker(stored)
  }

  // 地图定位
  const map = discoveryMapInst.value
  if (map) {
    map.setCenter([loc.lng, loc.lat])
    map.setZoom(15)
  }
}

/** 用户点击列表行 → 切换激活状态 */
async function onLocationToggle(index) {
  const loc = tripStore.searchedLocations[index]
  if (!loc) return

  // 跨区域激活 → 弹窗确认
  if (loc.outOfRegion && !loc.activated) {
    pendingRegionLoc.value = loc
    pendingRegionIndex.value = index
    regionReason.value = ''
    regionConfirmVisible.value = true
    return
  }

  // 区域内直接切换
  tripStore.toggleLocation(index)
  const updated = tripStore.searchedLocations[index]
  if (updated) {
    await _ensureLocationMarker(updated)
    await _updateLocationMarker(updated)
  }
}

/** 跨区域弹窗：取消 */
function onRegionCancel() {
  regionConfirmVisible.value = false
  pendingRegionLoc.value = null
  pendingRegionIndex.value = -1
  regionReason.value = ''
}

/** 跨区域弹窗：仍然加入 */
async function onRegionConfirm() {
  const index = pendingRegionIndex.value
  const reason = regionReason.value.trim() || null

  tripStore.activateLocation(index, reason)

  const updated = tripStore.searchedLocations[index]
  if (updated) {
    await _ensureLocationMarker(updated)
    await _updateLocationMarker(updated)
  }

  regionConfirmVisible.value = false
  pendingRegionLoc.value = null
  pendingRegionIndex.value = -1
  regionReason.value = ''
}

/** 用户删除地点 */
function onLocationDelete(index) {
  const loc = tripStore.searchedLocations[index]
  if (loc) {
    _removeLocationMarker(loc.id)
  }
  tripStore.removeLocation(index)
}

// ── 自动持久化：关键状态变更 → 写入 store → localStorage ──
watch(form, () => { tripStore.form = { ...form } }, { deep: true })
watch(streamPlans, () => { tripStore.streamPlans = [...streamPlans.value] }, { deep: true })
watch(streamNarration, (val) => { tripStore.streamNarration = val })
watch(activeResultPlanId, (val) => { tripStore.activeResultPlanId = val })

// 路线绘制统一由 LYH_drawPlanRoute 负责（每套方案每张地图一次）；
// 地图就绪后的恢复由 onDiscoveryMapReady / onResultMapReady 负责，
// 不再监听 streamPlans 长度重复调用 addPlanRoute（RP-003 D-01：与 nextTick 绘制并发导致图层重复）。

// 路线驾驶实例（全屏地图 + 侧边栏小地图）
import LYH_Pace from '@/components/business/LYH_Pace.vue'
const LYH_pendingClock = reactive(new Map())
const LYH_reviews = reactive(new Map())
const LYH_writing = ref(false)
function LYH_activeReview(LYH_plan) {
  const LYH_entry = LYH_reviews.get(LYH_plan?.plan_id)
  return LYH_entry?.key === LYH_planMainKey(LYH_plan) ? LYH_entry.review : null
}
async function LYH_adoptTimes() {
  const LYH_before = currentResultPlan.value
  const LYH_review = LYH_activeReview(LYH_before)
  if (!LYH_review?.plan || LYH_writing.value || isOperationLocked.value || !draftId.value) return
  const LYH_valid = () => LYH_activeReview(currentResultPlan.value) === LYH_review
  LYH_writing.value = true
  try {
    await LYH_draftRequest
    const LYH_saved = await LYH_saveTimes(draftId.value,LYH_before,LYH_review.plan,LYH_valid,tripStore)
    if (!LYH_valid()) return
    streamPlans.value = streamPlans.value.map(LYH_p=>LYH_p.plan_id === LYH_saved.plan_id ? LYH_saved : LYH_p)
    LYH_reviews.delete(LYH_saved.plan_id)
    ElMessage.success('路书已按本次车程更新')
  } catch (LYH_error) { ElMessage.warning(LYH_error.message || '更新失败，已保留原路书') }
  finally { LYH_writing.value = false }
}
const discoveryDriving = useRouteDriving(discoveryMapInst, { LYH_atlas: true, LYH_draft: draftId })
const LYH_progress = discoveryDriving.LYH_progress
const LYH_atlasShowPlaces = ref(false)
const LYH_emptyAtlasMarkers = []
const resultDriving = useRouteDriving(resultMapInst, { LYH_mini: true, LYH_draft: draftId })

const planResult = computed(() => {
  if (offlineFallback.value) return offlineFallback.value
  if (streamPlans.value.length > 0 || generating.value) {
    // 固定 A/B/C 槽位顺序；非法 plan_id 不渲染
    return { plans: LYH_orderedPlans(streamPlans.value) }
  }
  return null
})

const hasResult = computed(() => planResult.value !== null)

/** 任一槽位有信息（有卡片，含失败占位） */
const LYH_hasSlotInfo = computed(() => streamPlans.value.length > 0)

/** 进度与成功数 = 本轮 complete 槽位数；重复事件不累加，previous 不计入 */
const LYH_completeCount = computed(() =>
  LYH_orderedPlans(streamPlans.value)
    .filter(LYH_plan => LYH_slotStateOf(LYH_plan, LYH_groupActive.value) === 'complete')
    .length
)

/** 根据本轮实际完成的方案数显示进度。 */
const LYH_statusText = computed(() => {
  if (LYH_groupActive.value) {
    if (LYH_reconnect.value) {
      return `连接中断，正在重连... (${LYH_reconnect.value.attempt}/${LYH_reconnect.value.max})`
    }
    const LYH_count = LYH_completeCount.value
    if (LYH_count === 0) return 'AI 正在生成...'
    if (LYH_count >= 3) return '已就绪 3/3，正在收尾...'
    return `已就绪 ${LYH_count}/3...`
  }
  if (!LYH_roundKnown.value) return '生成结果'
  const LYH_count = LYH_completeCount.value
  if (LYH_count >= 3) return '生成结果 · 3/3 套'
  if (LYH_count >= 1) {
    return LYH_endReason.value === 'exhausted'
      ? `生成结果 · 已完成 ${LYH_count}/3 套（连接中断）`
      : `生成结果 · 本轮完成 ${LYH_count}/3 套`
  }
  return '生成结果 · 本轮未生成方案'
})

function LYH_progressState(LYH_id) {
  const LYH_card = streamPlans.value.find(LYH_plan => LYH_plan.plan_id === LYH_id)
  return LYH_card ? LYH_slotStateOf(LYH_card, LYH_groupActive.value) : 'working'
}

// ── 结果地图 ──
function onPlanTabChange(plan) {
  const planId = plan?.plan_id || null
  const LYH_slotState = plan?.LYH_slot_state || (plan?.error ? 'failed' : null)
  const LYH_isPlaceholder = LYH_slotState === 'failed' || LYH_slotState === 'missing'
  activeResultPlanId.value = planId
  // 占位槽位（失败 / 未生成）：两张地图回到「全部」高亮，小地图保持上一张完整卡片
  if (!planId || LYH_isPlaceholder) {
    showAllRoutes.value = true
    discoveryDriving.resetHighlight()
    resultDriving.resetHighlight()
  } else {
    showAllRoutes.value = false
    discoveryDriving.highlightPlan(planId)
    resultDriving.highlightPlan(planId)
  }
}

// 地图路线图例点击 → 同步到 TripCard Tab
function onLegendClick(planId) {
  showAllRoutes.value = false
  activeResultPlanId.value = planId
  discoveryDriving.highlightPlan(planId)
  resultDriving.highlightPlan(planId)
}

// "全部"按钮 → 显示所有路线，侧边栏保持当前方案
function showAllPlans() {
  showAllRoutes.value = true
  discoveryDriving.resetHighlight()
  resultDriving.resetHighlight()
}

// 两张地图分别从当前方案恢复路线，避免依赖另一张地图的异步绘制结果。
function LYH_restoreMapRoutes(LYH_driving) {
  if (!showAllRoutes.value && activeResultPlanId.value) LYH_driving.highlightPlan(activeResultPlanId.value)
  const LYH_round = LYH_tracker.seq
  for (const LYH_plan of streamPlans.value) {
    if (!LYH_plan.plan_id || LYH_plan.error) continue
    const LYH_waypoints = extractPlanWaypoints(LYH_plan)
    if (LYH_waypoints.length < 2) continue
    const LYH_opts = LYH_routeOptions(LYH_plan, true, LYH_round)
    const LYH_draw = LYH_driving.addPlanRoute(LYH_plan.plan_id, LYH_waypoints, form.origin, LYH_opts)
    if (LYH_driving === discoveryDriving && (LYH_plan.LYH_schedule || draftId.value)) {
      LYH_applyRoadTimes(LYH_plan, LYH_round, LYH_draw, !!LYH_plan.LYH_schedule)
    }
  }
}

// 全屏地图就绪后恢复兴趣标记和路线
function onDiscoveryMapReady(map) {
  discoveryMapInst.value = map
  for (const loc of tripStore.searchedLocations) {
    _ensureLocationMarker(loc)
  }
  fetchUserInterests()
  LYH_restoreMapRoutes(discoveryDriving)
}

function onResultMapReady(map) {
  resultMapInst.value = map
  LYH_restoreMapRoutes(resultDriving)
}

const currentResultPlan = computed(() => {
  const LYH_plans = planResult.value?.plans
  if (!LYH_plans?.length) return null
  // 选中的是真实卡片 → 小地图跟随选中项（卡片原位更新不改变选中项）
  const LYH_active = activeResultPlanId.value
    ? LYH_plans.find(LYH_plan => LYH_plan.plan_id === activeResultPlanId.value)
    : null
  if (LYH_active && !LYH_active.error) return LYH_active
  // 选中的是占位槽位或尚未选中 → 保持上一张完整卡片
  const LYH_last = LYH_lastCompletePlanId.value
    ? LYH_plans.find(LYH_plan => LYH_plan.plan_id === LYH_lastCompletePlanId.value && !LYH_plan.error)
    : null
  if (LYH_last) return LYH_last
  return LYH_plans.find(LYH_plan => !LYH_plan.error) || null
})

const mapResultData = computed(() => {
  if (!currentResultPlan.value) return { center: [116.68, 23.35], markers: [], routeLine: [], heatmapData: [] }
  return planToMapData(currentResultPlan.value)
})

// 路线方案图例数据：顺序固定为 A/B/C，与 Tab 一致
const routeLegend = computed(() =>
  LYH_SLOT_IDS
    .filter(LYH_planId => streamPlans.value.some(LYH_plan => LYH_plan?.plan_id === LYH_planId && !LYH_plan.error))
    .map(LYH_planId => ({
      planId: LYH_planId,
      color: LYH_ATLAS_PLAN_COLORS[LYH_planId] || '#3366FF',
      label: `方案${LYH_planId}`,
    }))
)

// ── 选项数据 ──
const crowdNumberOptions = [
  { value: '1', label: '1人' },
  { value: '2', label: '2人' },
  { value: '3', label: '3人' },
  { value: '4', label: '4人' },
  { value: '5', label: '5人' },
  { value: '6', label: '6人' },
  { value: '7+', label: '7人及以上' },
]

const prefOptions = [
  { value: '美食', label: '美食探索' },
  { value: '非遗', label: '非遗文化' },
  { value: '自然', label: '自然风光' },
  { value: '历史', label: '历史古迹' },
  { value: '民俗', label: '民俗体验' },
  { value: '购物', label: '特产购物' },
]

function togglePref(val) {
  const idx = form.preferences.indexOf(val)
  if (idx > -1) form.preferences.splice(idx, 1)
  else form.preferences.push(val)
}

// ── 平台探索数据 ──
async function LYH_allPlaces(LYH_api) {
  const LYH_batch = 100
  const LYH_places = new Map()
  for (let LYH_page=1; ; LYH_page++) {
    const LYH_data = await LYH_api.list({page:LYH_page,page_size:LYH_batch})
    const LYH_count = LYH_places.size
    for (const LYH_item of LYH_data?.items || []) LYH_places.set(LYH_item.id,LYH_item)
    if (LYH_places.size === LYH_count || !(LYH_page*LYH_batch < LYH_data?.total)) break
  }
  return Array.from(LYH_places.values())
}
const discoveryLoading = ref(true)
const discoveryData = reactive({
  foods: [],
  heritages: [],
  events: [],
  hotels: [],
  weather: [],
})

const discoveryMapData = computed(() => platformDataToMapData(discoveryData))

const discoveryStats = computed(() => ({
  foodCount: discoveryData.foods.length,
  heritageCount: discoveryData.heritages.length,
  eventCount: discoveryData.events.length,
  hotelCount: discoveryData.hotels.length,
}))

// 四个城市的固定坐标（weatherGeo 不返回坐标，需前端补充）
const WEATHER_CITIES = [
  { lat: 23.3541, lng: 116.6822, name: '汕头' },
  { lat: 23.6640, lng: 116.6390, name: '潮州' },
  { lat: 23.5480, lng: 116.3700, name: '揭阳' },
  { lat: 22.7860, lng: 115.3750, name: '汕尾' },
]

onMounted(async () => {
  try {
    const [foodsRes, heritagesRes, eventsRes, hotelsRes,
      swRes, czRes, jyRes, sw2Res] = await Promise.all([
      LYH_allPlaces(foodApi),
      LYH_allPlaces(heritageApi),
      LYH_allPlaces(eventApi),
      LYH_allPlaces(hotelApi),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[0].lat, lng: WEATHER_CITIES[0].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[1].lat, lng: WEATHER_CITIES[1].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[2].lat, lng: WEATHER_CITIES[2].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[3].lat, lng: WEATHER_CITIES[3].lng }),
    ])

    discoveryData.foods = foodsRes
    discoveryData.heritages = heritagesRes
    discoveryData.events = eventsRes
    discoveryData.hotels = hotelsRes

    // 天气数据补充坐标
    const weatherResults = [swRes, czRes, jyRes, sw2Res]
    discoveryData.weather = weatherResults
      .map((res, i) => res ? { ...res, lat: WEATHER_CITIES[i].lat, lng: WEATHER_CITIES[i].lng } : null)
      .filter(Boolean)
  } catch (e) {
    console.warn('探索地图数据加载失败:', e)
  } finally {
    discoveryLoading.value = false
  }
})

// ── 清除方案和地图路线 ──
function clearPlansAndRoutes() {
  // 中断生成流并让旧轮次回调全部失效
  abortSSE()
  LYH_setRouteRound(LYH_tracker.cancel())
  LYH_groupActive.value = false
  LYH_reconnect.value = null
  LYH_streamError.value = ''
  LYH_announcement.value = ''
  LYH_lastCompletePlanId.value = null
  streamPlans.value = []
  streamNarration.value = ''
  activeResultPlanId.value = null
  draftId.value = null
  offlineFallback.value = null
  hasBeenSaved.value = false
  generating.value = false
  tripStore.clearAll()
  discoveryDriving.clearAll()
  resultDriving.clearAll()
  for (const [id] of locationMarkers) {
    _removeLocationMarker(id)
  }
  _clearInterestMarkers()
}

// ── 离开确认 ──
onBeforeRouteLeave((to, from, next) => {
  // 整组生成或任意单套/微调 SSE 进行中 → 强制阻止
  if (LYH_groupActive.value || generating.value) {
    ElMessage.warning('AI 正在生成方案中，请等待完成后再离开')
    next(false)
    return
  }
  if (activeOperation.value) {
    const op = activeOperation.value
    const msgs = {
      generate: 'AI 正在生成方案中，请等待完成后再离开',
      regenerate: `方案${op.planId}正在重新生成中，请等待完成后再离开`,
      refine: `方案${op.planId}正在调整中，请等待完成后再离开`,
    }
    ElMessage.warning(msgs[op.type] || '操作正在进行中，请等待完成后再离开')
    next(false)
    return
  }
  // 无结果、已手动保存、或已离开过一次 → 放行
  if (!hasResult.value || hasBeenSaved.value || tripStore.leaveWarningShown) {
    next()
    return
  }
  // 有未保存方案且首次离开 → 三选项对话框
  ElMessageBox.confirm(
    '当前行程方案尚未保存。离开后方案可在下次访问时继续编辑，不会丢失。点击右上角 × 直接离开不保存。',
    '提示',
    {
      confirmButtonText: '保存并离开',
      cancelButtonText: '返回编辑',
      distinguishCancelAndClose: true,
      type: 'warning',
    }
  ).then(async () => {
    // 保存并离开 → 保存后清除方案再离开
    try {
      await savePlan()
      clearPlansAndRoutes()
      tripStore.leaveWarningShown = true
      tripStore.saveToStorage()
      next()
    } catch {
      ElMessage.error('保存失败，请重试')
      next(false)
    }
  }).catch((action) => {
    if (action === 'cancel') {
      // 返回编辑 → 删除方案 + 留在页面（下次离开仍然提示）
      clearPlansAndRoutes()
      next(false)
    } else {
      // 直接离开（关闭按钮）→ 提示一次 + 保留方案 + 不再提示
      ElMessage.warning('当前方案未保存')
      tripStore.leaveWarningShown = true
      tripStore.saveToStorage()
      next()
    }
  })
})

// ── 清理 ──
onBeforeUnmount(() => {
  LYH_reviews.clear()
  LYH_pendingClock.clear()
  // SSE abort is handled by useSSE
  // 中断生成流并让旧轮次回调全部失效
  abortSSE()
  LYH_setRouteRound(LYH_tracker.cancel())
  // 中断进行中的单套换一换
  regenAbort?.abort()
  // 中断进行中的微调请求，避免迟到回调
  LYH_abortRefineRequest('idle', '', true)
  // 清理搜索地点标记
  for (const [id] of locationMarkers) {
    _removeLocationMarker(id)
  }
  // 清理用户兴趣标记
  _clearInterestMarkers()
  // 清理路线（含 AMap.Driving 实例 + polylines + markers）
  discoveryDriving.clearAll()
  resultDriving.clearAll()
  // 拖拽中途卸载时移除 document 监听
  document.removeEventListener('touchmove', onSheetTouchMove)
  document.removeEventListener('touchend', onSheetTouchEnd)
})

// ── 自动保存草稿 ──
function autoSaveDraft() {
  const LYH_round = LYH_tracker.seq
  // 将创建和后续更新串行，执行时读取当前卡片，避免较早的快照最后写入。
  LYH_draftRequest = LYH_draftRequest.then(async () => {
    if (!LYH_tracker.isCurrent(LYH_round) || LYH_groupActive.value || hasBeenSaved.value || LYH_savePending) return
    const LYH_plans = LYH_draftPlans(streamPlans.value)
    if (!LYH_plans.length) return
    const LYH_content = { plans: LYH_plans, origin: form.origin }
    try {
      if (draftId.value) {
        await tripApi.updatePlan(draftId.value, { plan_content: LYH_content })
        return
      }
      const LYH_draft = await tripApi.saveDraft({
        title: form.title,
        days: form.days,
        crowd_type: form.crowd_type,
        preferences: form.preferences,
        plan_content: LYH_content,
      })
      if (!LYH_tracker.isCurrent(LYH_round)) return
      draftId.value = LYH_draft.id
      tripStore.draftId = LYH_draft.id
    } catch (LYH_error) {
      console.warn('[TripCreate] 草稿同步失败', LYH_error)
    }
  })
}

// ── 生成逻辑（SSE 流式）──

/** 地图绘制选项（微节点 / 服务点 / 必经节点 / 住宿 / 按天分段）。 */
function LYH_routeOptions(LYH_plan, LYH_hasRouteGeo, LYH_round) {
  const LYH_mandatoryNodes = tripStore.searchedLocations
    .filter(LYH_location => LYH_location.activated)
    .map(LYH_location => ({ lng: LYH_location.lng, lat: LYH_location.lat, name: LYH_location.name }))

  const LYH_stays = LYH_nights(LYH_plan)
  const LYH_assigned = new Set(LYH_stays.filter(LYH_s => LYH_s.arrival).map(LYH_s => LYH_s.hotel))
  let LYH_allMandatoryNodes = LYH_mandatoryNodes
  if (LYH_mandatoryNodes.length <= 1) {
    LYH_allMandatoryNodes = [...LYH_mandatoryNodes, ...extractDailyActivityNodes(LYH_plan).slice(0, 5)]
  }

  return {
    microStops: extractPlanMicroStops(LYH_plan),
    servicePoints: extractPlanServicePoints(LYH_plan),
    mandatoryNodes: LYH_allMandatoryNodes,
    hotels: extractHotelsForMap({...LYH_plan, hotels:(LYH_plan.hotels || []).filter(LYH_h => !LYH_assigned.has(LYH_h))}),
    days: LYH_withStays(extractPlanDaySegments(LYH_plan), LYH_stays),
    useDriving: LYH_hasRouteGeo || LYH_plan.days?.some(LYH_day => LYH_day.activities?.some(LYH_a => LYH_a.lng != null && LYH_a.lat != null)),
    LYH_round,
  }
}

/**
 * 卡片渲染后再启动该套地图绘制（nextTick）；绘制入口与回调都带轮次号，
 * 旧轮次既不绘制也不清除新图层；地图异常不得影响卡片渲染。
 */
async function LYH_applyRoadTimes(LYH_plan, LYH_round, LYH_draw, LYH_restore = false) {
  const LYH_id = LYH_plan.plan_id
  const {LYH_startClock, LYH_buffer, LYH_rest} = form
  if (!LYH_restore && LYH_plan.days.length > 1 && !LYH_startClock) return
  const LYH_ticket = Symbol()
  const LYH_key = LYH_planMainKey(LYH_plan)
  LYH_pendingClock.set(LYH_id, LYH_ticket)
  try {
    const LYH_segments = await LYH_draw
    if (!LYH_tracker.isCurrent(LYH_round) || LYH_pendingClock.get(LYH_id) !== LYH_ticket) return
    const LYH_current = streamPlans.value.find(LYH_p => LYH_p.plan_id === LYH_id)
    if (!LYH_current || LYH_planMainKey(LYH_current) !== LYH_key || !LYH_current.days?.length) return
    if (LYH_restore) {
      const LYH_review = LYH_reviewRoads(LYH_current,LYH_segments)
      if (LYH_review) LYH_reviews.set(LYH_id,{key:LYH_key,review:LYH_review})
      else LYH_reviews.delete(LYH_id)
      return
    }
    const LYH_updated = LYH_schedule(LYH_current, LYH_segments, LYH_startClock, LYH_buffer, LYH_rest)
    streamPlans.value = streamPlans.value.map(LYH_p => LYH_p === LYH_current ? LYH_updated : LYH_p)
    tripStore.streamPlans = [...streamPlans.value]
    tripStore.saveToStorage()
    if (!LYH_groupActive.value) autoSaveDraft()
  } finally {
    if (LYH_pendingClock.get(LYH_id) === LYH_ticket) LYH_pendingClock.delete(LYH_id)
  }
}
function LYH_drawPlanRoute(LYH_plan, LYH_round) {
  const LYH_planId = LYH_plan?.plan_id
  if (!LYH_planId) return
  const LYH_waypoints = extractPlanWaypoints(LYH_plan)
  const LYH_hasRouteGeo = !!(LYH_plan.route_geo?.waypoints?.length)
  nextTick(() => {
    if (LYH_round !== LYH_tracker.seq) return
    try {
      if (LYH_waypoints.length >= 2) {
        const LYH_opts = LYH_routeOptions(LYH_plan, LYH_hasRouteGeo, LYH_round)
        LYH_applyRoadTimes(LYH_plan, LYH_round, discoveryDriving.addPlanRoute(LYH_planId, LYH_waypoints, form.origin, LYH_opts))
        resultDriving.addPlanRoute(LYH_planId, LYH_waypoints, form.origin, LYH_opts)
      }
    } catch (LYH_error) {
      console.warn(`[TripCreate] 方案${LYH_planId} 路线绘制失败:`, LYH_error)
    }
  })
}

/** 换一换 / 调整确认等单套场景：按 plan_id upsert 到 streamPlans + 双地图增量画路线。
 *  replace=true 时整项替换（防止旧 route_geo/enrichment 残留）。 */
function handleTripCardEvent(plan, { replace = false } = {}) {
  const planId = plan?.plan_id
  const idx = planId ? streamPlans.value.findIndex(p => p.plan_id === planId) : -1
  if (idx !== -1) {
    const updated = [...streamPlans.value]
    updated[idx] = replace ? { ...plan } : { ...updated[idx], ...plan }
    streamPlans.value = updated
  } else {
    streamPlans.value = [...streamPlans.value, plan]
  }
  const LYH_round = LYH_tracker.seq
  const waypoints = extractPlanWaypoints(plan)
  if (waypoints.length >= 2 && planId) {
    LYH_drawPlanRoute(plan, LYH_round)
  } else if (planId && replace) {
    nextTick(() => {
      if (LYH_round !== LYH_tracker.seq) return
      try {
        discoveryDriving.removePlanRoute(planId)
        resultDriving.removePlanRoute(planId)
      } catch (LYH_error) {
        console.warn(`[TripCreate] 方案${planId} 路线清理失败:`, LYH_error)
      }
    })
  }
}

function LYH_commitPlanChange(LYH_plan) {
  LYH_tracker.LYH_acceptLocalPlan(LYH_plan.plan_id, LYH_tracker.seq)
  handleTripCardEvent(LYH_plan, { replace: true })
  tripStore.saveToStorage()
  if (!LYH_groupActive.value) autoSaveDraft()
}

/** 本轮完整卡处理结果落地：写卡片、播报、首卡接管、按需绘制路线。 */
function LYH_applyCardResult(LYH_result, LYH_round) {
  if (!LYH_result || LYH_result.action === 'drop' || LYH_result.action === 'duplicate') {
    LYH_trace('card-drop', {
      round: LYH_round,
      action: LYH_result?.action,
      reason: LYH_result?.reason,
      planId: LYH_result?.planId,
    })
    return
  }
  if (LYH_result.plans !== streamPlans.value) streamPlans.value = LYH_result.plans
  LYH_lastCompletePlanId.value = LYH_result.planId
  if (LYH_result.announce) LYH_announce(LYH_result.announce)
  if (LYH_result.selectPlanId) onLegendClick(LYH_result.selectPlanId)
  if (LYH_result.drawRoute) LYH_drawPlanRoute(LYH_result.card, LYH_round)
  if (LYH_result.completedCount > 0) savingEnabled.value = true
  LYH_trace('card', {
    round: LYH_round,
    action: LYH_result.action,
    planId: LYH_result.planId,
    completed: LYH_result.completedCount,
    drawRoute: LYH_result.drawRoute,
  })
}

/** 整组结束统一处理：定稿计数、结束整组状态、恢复保存、存草稿、空状态降级。 */
function LYH_finishRound(LYH_round, LYH_reason) {
  const LYH_result = LYH_tracker.finish(LYH_round, LYH_reason)
  if (!LYH_result) return   // 旧轮次或已结束
  LYH_groupActive.value = false
  LYH_reconnect.value = null
  LYH_endReason.value = LYH_result.reason
  generating.value = false
  const LYH_count = LYH_result.completedCount
  savingEnabled.value = LYH_count > 0
  LYH_trace('round-end', {
    round: LYH_round,
    reason: LYH_result.reason,
    completed: LYH_count,
    streamError: LYH_streamError.value || null,
  })

  if (LYH_result.reason === 'done') {
    if (LYH_count === 3) {
      ElMessage.success('行程规划完成，共生成 3 套方案')
    } else if (LYH_count) {
      ElMessage.warning(`本轮完成 ${LYH_count}/3 套方案`)
    } else {
      ElMessage.warning(LYH_roundPreviousCount ? '本轮未生成新方案，已保留上一版' : '未能生成方案，请重试')
    }
  } else if (LYH_count >= 1) {
    ElMessage.warning(`连接中断，已保留 ${LYH_count}/3 套方案，可点击“整组重做”重试`)
  } else {
    ElMessage.warning(LYH_roundPreviousCount ? '本轮未生成新方案，已保留上一版' : '未能生成方案，请重试')
  }

  // 空状态：整组结束、0 套且无任何槽位信息 → 离线演示方案（现状规则）
  if (LYH_count === 0 && !LYH_hasSlotInfo.value) {
    offlineFallback.value = mockPlan()
    ElMessage.info('已生成演示行程（离线模式）')
  }
  if (LYH_count > 0) autoSaveDraft()
}

function LYH_placeIds(LYH_plans) {
  return [...new Set(LYH_plans.flatMap(LYH_plan => [
    ...(LYH_plan.days || []).flatMap(LYH_day => (LYH_day.activities || []).map(LYH_activity => LYH_activity.LYH_place_id)),
    ...(LYH_plan.hotels || []).map(LYH_hotel => LYH_hotel.LYH_place_id),
  ]).filter(Boolean))].slice(0, 200)
}

function LYH_planLocks(LYH_plans) {
  return Object.fromEntries(LYH_plans.filter(LYH_plan => LYH_plan.LYH_locked_activities?.length)
    .map(LYH_plan => [LYH_plan.plan_id, LYH_plan.LYH_locked_activities]))
}

/** 主行程内容键：忽略 enrichment（迟到周边增量），用于微调确认时判断主行程是否被替换 */
function LYH_planMainKey(LYH_plan) {
  if (!LYH_plan) return ''
  const { enrichment: LYH_ignoredEnrichment, ...LYH_main } = LYH_plan
  void LYH_ignoredEnrichment
  return JSON.stringify(LYH_main)
}

const LYH_choices = ref(tripStore.form.LYH_choices || {})
function LYH_chooseStop(LYH_name, LYH_place) {
  LYH_choices.value = {...LYH_choices.value,[LYH_name]:LYH_place}
  form.LYH_choices = LYH_choices.value
}
const LYH_stops = computed(() => LYH_collectStops(form.LYH_brief, tripStore.searchedLocations, LYH_choices.value))
function LYH_stopRequest(LYH_stops) {
  return {LYH_brief:LYH_stops.LYH_brief, user_waypoints:LYH_stops.user_waypoints}
}
const LYH_daysOnMap = computed(() => showAllRoutes.value ? [] :
  discoveryDriving.planRoutes.value[activeResultPlanId.value]?.daySegments?.filter(LYH_day => LYH_day.waypoints.length) || [])
const LYH_attention = computed(() => {
  if (showAllRoutes.value) return null
  const LYH_plan = currentResultPlan.value
  const LYH_row = LYH_plan?.LYH_schedule?.rows?.find(LYH_item => LYH_item.issue)
  if (!LYH_row) return null
  const LYH_day = LYH_plan.days?.find(LYH_item => LYH_item.day === LYH_row.day)
  const LYH_stop = LYH_day?.activities?.find(LYH_a => LYH_row.issue.startsWith(LYH_a.name))
  const LYH_hours = LYH_stop?.LYH_place_info?.hours?.match(/\d{1,2}:\d{2}\s*[-至~]\s*\d{1,2}:\d{2}/g)
  const LYH_detail = LYH_stop && LYH_hours && LYH_row.issue.includes('营业或可用')
    ? LYH_stop.time+' 到 '+LYH_stop.name+'，常规时段 '+LYH_hours.join('、')+'，请核对停留时间。'
    : LYH_row.issue
  return {day:LYH_row.day,detail:LYH_detail}
})
const LYH_otherPlans = computed(() => (planResult.value?.plans || []).filter(LYH_plan =>
  !LYH_plan.error && LYH_plan.plan_id !== activeResultPlanId.value && LYH_plan.LYH_schedule?.conflicts === 0 &&
  !LYH_pendingClock.has(LYH_plan.plan_id) && !LYH_activeReview(LYH_plan)?.issue))
const LYH_dayPick = ref(null)
const LYH_summary = computed(() => {
  const LYH_days = LYH_daysOnMap.value.map(LYH_day => {
    const LYH_parts = LYH_day.LYH_minutes || []
    const LYH_known = LYH_parts.length === LYH_day.waypoints.length-1 && LYH_parts.every(Number.isFinite)
    const LYH_sum = LYH_known ? LYH_parts.reduce((LYH_a,LYH_b) => LYH_a+LYH_b,0) : null
    return { route:LYH_day, stops:LYH_day.waypoints.filter(LYH_wp => !LYH_wp.LYH_leg).length,
      minutes:LYH_sum, label:LYH_known ? '车程 '+LYH_sum+' 分' : '车程待核' }
  })
  const LYH_max = Math.max(1,...LYH_days.map(LYH_day => LYH_day.minutes || 0))
  return LYH_days.map(LYH_day => ({...LYH_day,share:(LYH_day.minutes || 0)/LYH_max}))
})
// 先按路书天数预留行高。车程返回时原位填入，避免把手指下的食单推走。
const LYH_displayRows = computed(() => {
  if (showAllRoutes.value || !LYH_pendingClock.size) return LYH_summary.value
  const LYH_planned = currentResultPlan.value?.days || []
  if (!LYH_planned.length) return LYH_summary.value
  return LYH_planned.map(LYH_day =>
    LYH_summary.value.find(LYH_row => LYH_row.route.day === LYH_day.day) || {
      route: {day:LYH_day.day,title:'核对车程中'}, pending:true,
      stops:LYH_day.activities?.length || 0, share:0, label:'核对中'
    })
})
const LYH_currentRow = computed(() => LYH_summary.value.find(LYH_row => LYH_row.route.day===LYH_dayPick.value))
function LYH_recheck() {
  if (LYH_pendingClock.size || generating.value) return
  LYH_restoreMapRoutes(discoveryDriving)
  if (resultMapInst.value) LYH_restoreMapRoutes(resultDriving)
}
const LYH_focus = shallowRef(null)
const LYH_showNights = ref(false)
watch([activeResultPlanId,showAllRoutes,hasResult], ([LYH_id, LYH_all, LYH_has]) => {
  // 比较同一天时按新方案重新取景，避免视野还停在上一方案的片区。
  const LYH_day = LYH_dayPick.value
  const LYH_zoomed = LYH_day != null || !!LYH_focus.value
  LYH_dayPick.value = null
  LYH_showNights.value = false
  LYH_focus.value = null
  if (!LYH_has || (!LYH_zoomed && !isMobile.value) || !discoveryMapInst.value) return
  if (LYH_all) discoveryDriving.LYH_overview()
  else if (LYH_id) LYH_frameDay(LYH_daysOnMap.value.find(LYH_row => LYH_row.day === LYH_day) || null)
})
watch(LYH_daysOnMap, LYH_days => {
  if (LYH_focus.value && !LYH_days.some(LYH_day => LYH_day.polylines.includes(LYH_focus.value.line))) LYH_focus.value = null
})
const LYH_mapNights = computed(() => {
  if (!LYH_daysOnMap.value.length) return []
  const LYH_pairs = LYH_daysOnMap.value.flatMap(LYH_day => LYH_day.polylines)
  return LYH_nights(currentResultPlan.value).map(LYH_stay => ({
    ...LYH_stay, links:['arrival','departure'].map(LYH_key => {
      const LYH_line = LYH_pairs.find(LYH_pair => LYH_pair.LYH_leg === LYH_key && LYH_pair.LYH_night === LYH_stay.day)
      const LYH_in = LYH_key === 'arrival'
      const LYH_stats = []
      if (LYH_line?.LYH_meters > 0) LYH_stats.push(LYH_line.LYH_meters < 1000 ? LYH_line.LYH_meters+'米' : (LYH_line.LYH_meters/1000).toFixed(1)+'公里')
      if (LYH_line?.LYH_seconds > 0) {
        const LYH_now = Math.ceil(LYH_line.LYH_seconds/60)
        const LYH_row = currentResultPlan.value.LYH_schedule?.rows.find(LYH_r=>LYH_r.day===LYH_stay.day+(LYH_in?0:1))
        const LYH_old = LYH_in ? LYH_row?.minutes?.at(-1) : LYH_row?.ride
        LYH_stats.push(LYH_old != null && LYH_old !== LYH_now ? '原 '+LYH_old+' → 现 '+LYH_now+' 分钟' : '约'+LYH_now+'分钟')
      }
      return {key:LYH_key, line:LYH_line,
        title:'第'+LYH_stay.day+'晚 · '+(LYH_in ? '前往住宿' : '次晨出发'),
        label: LYH_in ? (LYH_stay.from?.name || '末站')+' → 入住' : '次晨 → '+(LYH_stay.to?.name || '首站'),
        status: !LYH_stay[LYH_key] ? '缺坐标' : !LYH_line ? '同址' : LYH_line.LYH_gap ? '示意' : LYH_stats.join(' · ') || '查看'}
    })
  }))
})
function LYH_frameDay(LYH_day, LYH_transfer = false) {
  LYH_showNights.value = false
  const LYH_map = discoveryMapInst.value
  if (!LYH_map) return
  if (LYH_transfer || LYH_focus.value) discoveryDriving.LYH_focusTransfer(LYH_transfer?.line)
  LYH_dayPick.value = LYH_transfer ? null : LYH_day?.day ?? null
  LYH_focus.value = LYH_transfer || null
  const LYH_days = LYH_day ? [LYH_day] : LYH_daysOnMap.value
  const LYH_lines = LYH_days.flatMap(LYH_part => LYH_part.polylines
    .filter(LYH_pair => !LYH_day || LYH_transfer || !LYH_pair.LYH_leg)
    .map(LYH_pair => LYH_pair.outline))
  const LYH_one = LYH_day?.waypoints?.find(LYH_wp => !LYH_wp.LYH_leg)
  if (LYH_lines.length && (LYH_transfer || isMobile.value)) {
    const LYH_el = LYH_map.getContainer()
    const LYH_rect = LYH_el.getBoundingClientRect()
    const LYH_bar = LYH_el.closest('.map-main')?.querySelector('.folio-days')?.getBoundingClientRect()
    const LYH_view = LYH_legView(LYH_lines.flatMap(LYH_line => LYH_line.getPath()), LYH_rect.width, LYH_rect.height,
      isMobile.value ? 174 : 122, (LYH_bar?.top ?? LYH_rect.bottom) - LYH_rect.top - 48)
    if (LYH_view) return LYH_map.setZoomAndCenter(LYH_view.zoom,LYH_view.center)
  }
  if (LYH_lines.length) LYH_map.setFitView(LYH_lines, false, isMobile.value ? [110, 45, 220, 45] : [105, 125, 165, 110], 17)
  else if (LYH_one) LYH_map.setZoomAndCenter(16, [LYH_one.lng, LYH_one.lat])
}
const LYH_gaps = computed(() => Object.entries(discoveryDriving.planRoutes.value)
  .some(([LYH_id, LYH_route]) => (showAllRoutes.value || activeResultPlanId.value === LYH_id) &&
    LYH_route.polylines.some(LYH_pair => LYH_pair.LYH_gap)))

function LYH_formRequest() {
  const LYH_party = Number(form.crowd_type)
  return {
    ...LYH_makePreferenceSnapshot(),
    ...LYH_stopRequest(LYH_stops.value),
    LYH_budget_amount: form.budgetAmount,
    LYH_budget_unit: 'person',
    LYH_party_size: Number.isInteger(LYH_party) && LYH_party > 0 ? LYH_party : undefined,
    LYH_room_count: Number.isInteger(LYH_party) && LYH_party > 0 ? Math.ceil(LYH_party / 2) : undefined,
  }
}

async function generatePlan(LYH_redo = false) {
  if (form.days > 1 && !form.LYH_startClock) {
    const LYH_wrap = document.querySelector('.atlas-brief')
    if (LYH_wrap) LYH_wrap.open = true
    document.querySelector('.folio-pace input')?.focus()
    ElMessage.info('请先选一个次晨最早出发时间，也可以自己填写')
    return
  }
  if (!form.title) { ElMessage.warning('请输入行程标题'); return }
  if (!form.preferences.length) { ElMessage.warning('请至少选一项偏好'); return }

  // ── 整组生成守卫：整组不可重入，且与单套换一换/微调串行 ──
  if (LYH_groupActive.value || generating.value) {
    ElMessage.warning('AI 正在生成方案中，请稍候')
    return
  }
  if (activeOperation.value) {
    const LYH_operation = activeOperation.value
    const LYH_messages = {
      regenerate: `方案${LYH_operation.planId}正在重新生成中，请稍候`,
      refine: `方案${LYH_operation.planId}正在调整中，请先完成或关闭`,
    }
    ElMessage.warning(LYH_messages[LYH_operation.type] || '操作正在进行中')
    return
  }

  // 中断上一个 SSE 流（如果还在跑，防止并发）
  abortSSE()
  const LYH_replacing = LYH_redo === true
  // 整组重做：旧卡原位保留并标为上一版；失败占位不保留
  const LYH_previous = LYH_replacing ? LYH_draftPlans(streamPlans.value) : []

  // ── 新一轮：轮次号加一，旧轮次的回调与地图绘制全部失效 ──
  const LYH_round = LYH_tracker.begin()
  LYH_setRouteRound(LYH_round)
  LYH_roundKnown.value = true
  LYH_reviews.clear()
  LYH_pendingClock.clear()
  LYH_groupActive.value = true
  LYH_reconnect.value = null
  LYH_streamError.value = ''
  LYH_endReason.value = ''
  LYH_roundPreviousCount = LYH_previous.length
  generating.value = true
  savingEnabled.value = false
  streamPlans.value = LYH_previous.map(LYH_plan => {
    const { LYH_error_message: LYH_ignoredErrorMessage, ...LYH_rest } = LYH_plan
    void LYH_ignoredErrorMessage
    return { ...LYH_rest, LYH_previous_version: true }
  })
  streamNarration.value = ''
  offlineFallback.value = null
  draftId.value = null
  tripStore.draftId = null
  tripStore.leaveWarningShown = false  // 新方案 → 重新启用离开警告
  if (!LYH_replacing) {
    activeResultPlanId.value = null
    showAllRoutes.value = true
    LYH_lastCompletePlanId.value = null
    discoveryDriving.clearAll()
    resultDriving.clearAll()
  }
  LYH_trace('round-begin', { round: LYH_round, redo: LYH_replacing, previous: LYH_previous.map(LYH_plan => LYH_plan.plan_id) })

  // 四个 route_* 增量：只合并到对应 plan_id 的 enrichment，不碰主行程，不触发地图绘制。
  // 回调绑定本轮轮次号：旧轮次到达的增量一律丢弃。
  const LYH_onEnrichment = (LYH_data) => {
    if (!LYH_tracker.isCurrent(LYH_round)) return
    LYH_clearReconnect(LYH_round)
    const LYH_result = LYH_tracker.applyEnrichment(streamPlans.value, LYH_data, LYH_round)
    if (!LYH_result || LYH_result.action === 'drop') {
      LYH_trace('enrich-drop', { round: LYH_round, reason: LYH_result?.reason, planId: LYH_result?.planId })
      return
    }
    if (LYH_result.action === 'apply') streamPlans.value = LYH_result.plans
    LYH_trace('enrich', {
      round: LYH_round,
      action: LYH_result.action,
      planId: LYH_result.planId,
      key: LYH_result.key,
    })
  }

  try {
    await streamTripPlan({
      ...LYH_formRequest(),
      LYH_previous_ids: LYH_placeIds(LYH_previous),
      LYH_locks: LYH_planLocks(LYH_previous),
      origin: form.origin,
      days: form.days,
      crowd_type: form.crowd_type,
      preferences: form.preferences,
      budget: form.budget,
    }, {
      onThinking(label) {
        if (!LYH_tracker.isCurrent(LYH_round)) return
        LYH_clearReconnect(LYH_round)
        // 流式追加而非覆盖，让用户看到渐进进度
        if (streamNarration.value) {
          streamNarration.value += '\n' + label
        } else {
          streamNarration.value = label
        }
      },
      onToken(content) {
        if (!LYH_tracker.isCurrent(LYH_round)) return
        LYH_clearReconnect(LYH_round)
        streamNarration.value += content
      },
      onReconnecting(LYH_attempt, LYH_max) {
        if (!LYH_tracker.isCurrent(LYH_round)) return
        LYH_reconnect.value = LYH_tracker.setReconnect(LYH_round, LYH_attempt, LYH_max)
        LYH_announce(`连接中断，正在重连（第 ${LYH_attempt} 次，共 ${LYH_max} 次）`)
        LYH_trace('reconnect', { round: LYH_round, attempt: LYH_attempt, max: LYH_max })
      },
      onTripCard(plan) {
        if (!LYH_tracker.isCurrent(LYH_round)) return
        LYH_clearReconnect(LYH_round)
        // 只有带 LYH_complete 且含 days 的卡片写入主行程（tracker 内再校验一次）
        const LYH_result = LYH_tracker.applyTripCard(streamPlans.value, plan, LYH_round, {
          activePlanId: activeResultPlanId.value,
        })
        LYH_applyCardResult(LYH_result, LYH_round)
      },
      onRouteWeather: LYH_onEnrichment,
      onRouteFoods: LYH_onEnrichment,
      onRouteHeritages: LYH_onEnrichment,
      onRouteHotels: LYH_onEnrichment,
      onPlanFailed(data) {
        if (!LYH_tracker.isCurrent(LYH_round)) return
        LYH_clearReconnect(LYH_round)
        const LYH_result = LYH_tracker.applyPlanFailed(streamPlans.value, data, LYH_round)
        if (!LYH_result || LYH_result.action === 'drop' || LYH_result.action === 'ignore') {
          LYH_trace('plan-failed-drop', { round: LYH_round, action: LYH_result?.action, reason: LYH_result?.reason })
          return
        }
        streamPlans.value = LYH_result.plans
        if (LYH_result.announce) LYH_announce(LYH_result.announce)
        if (LYH_result.action === 'failed') {
          console.warn(`[TripCreate] 方案 ${LYH_result.planId} 生成失败:`, LYH_result.reason)
          ElMessage.warning(`方案${LYH_result.planId}生成失败: ${LYH_result.reason}`)
        }
        LYH_trace('plan-failed', { round: LYH_round, action: LYH_result.action, planId: LYH_result.planId })
      },
      onError(msg) {
        // 流内 error：只记录文案，不结束整组、不解锁、不降级
        if (!LYH_tracker.isCurrent(LYH_round)) return
        console.error('[TripCreate] SSE error:', msg)
        LYH_tracker.setStreamError(LYH_round, msg)
        LYH_streamError.value = msg || ''
        LYH_trace('stream-error', { round: LYH_round, msg })
      },
      onDone() {
        LYH_finishRound(LYH_round, 'done')
      },
      onExhausted(LYH_message) {
        LYH_trace('retry-exhausted', { round: LYH_round, msg: LYH_message })
        LYH_finishRound(LYH_round, 'exhausted')
      },
    })
  } catch (e) {
    console.error('[TripCreate] generatePlan exception:', e)
    LYH_finishRound(LYH_round, 'exhausted')
  } finally {
    // 流已结束但整组尚未收尾（异常 / 重连耗尽 / 取消）→ 统一收尾；已收尾或旧轮次时为空操作
    LYH_finishRound(LYH_round, 'exhausted')
  }
}

function regeneratePlan() {
  generatePlan(true)
}

// ── 单套换一换（只重新生成被点击的方案，B/C 不动）──
const regeneratingPlanId = ref(null)
let regenAbort = null

/** 提取上一版方案的关键地点（景点/餐厅/酒店名），供 AI 避开。 */
function extractAvoidItems(plan) {
  const names = new Set()
  for (const d of (plan?.days || [])) {
    for (const a of (d?.activities || [])) {
      if (a?.name && a.type !== 'transport' && a.type !== 'rest') {
        names.add(String(a.name).slice(0, 50))
      }
    }
  }
  for (const h of (plan?.hotels || [])) {
    if (h?.name) names.add(String(h.name).slice(0, 50))
  }
  return [...names].slice(0, 40)
}

async function regenerateSinglePlan(plan) {
  if (!plan?.plan_id) return
  // 只对完整且定稿的卡片开放（failed / missing / pending / 进行中的上一版不可点）
  if (!LYH_isCompleteCard(plan) || !LYH_slotActionsEnabled(plan, LYH_groupActive.value)) {
    ElMessage.warning(`方案${plan.plan_id}尚未定稿，暂不可换一换`)
    return
  }
  // ── 单套操作串行锁：整组其余槽位生成中也可对已定稿卡片换一换，但与其他换一换/微调互斥 ──
  if (!acquireLock('regenerate', plan.plan_id)) return

  const planId = plan.plan_id
  const LYH_round = LYH_tracker.seq
  const LYH_controller = new AbortController()
  regenAbort = LYH_controller
  regeneratingPlanId.value = planId
  let LYH_pendingPlan = null
  let LYH_failure = null
  const LYH_enrichment = {}
  const LYH_isCurrent = () => regenAbort === LYH_controller && LYH_tracker.isCurrent(LYH_round)

  const LYH_collectEnrichment = (LYH_data) => {
    if (LYH_data?.plan_id !== planId) return
    const LYH_entry = LYH_enrichmentEntry(LYH_data)
    if (LYH_entry) LYH_enrichment[LYH_entry.key] = LYH_entry.payload
  }

  const base = import.meta.env.VITE_API_BASE || '/api/v1'

  try {
    await streamFetch(`${base}/trip/plan/regenerate`, {
      ...LYH_formRequest(),
      ...LYH_stopRequest(LYH_collectStops(plan.LYH_requirements?.LYH_brief || form.LYH_brief,
        [...(plan.LYH_requirements?.user_waypoints || []).map(LYH_p => ({...LYH_p, activated:true})), ...tripStore.searchedLocations], LYH_choices.value)),
      LYH_budget_amount: plan.LYH_requirements?.LYH_budget_amount ?? form.budgetAmount,
      LYH_budget_unit: plan.LYH_requirements?.LYH_budget_unit ?? 'person',
      LYH_previous_ids: LYH_placeIds([plan, ...streamPlans.value.filter(LYH_plan => LYH_plan.plan_id !== planId)]),
      LYH_locks: LYH_planLocks([plan]),
      origin: form.origin,
      days: form.days,
      crowd_type: form.crowd_type,
      preferences: form.preferences,
      budget: form.budget,
      plan_id: planId,
      avoid_items: extractAvoidItems(plan),
    }, {
      onTripCard(LYH_plan) {
        if (LYH_plan?.plan_id === planId && LYH_isCompleteCard(LYH_plan)) {
          LYH_pendingPlan = { ...LYH_pendingPlan, ...LYH_plan }
        }
      },
      onRouteWeather: LYH_collectEnrichment,
      onRouteFoods: LYH_collectEnrichment,
      onRouteHeritages: LYH_collectEnrichment,
      onRouteHotels: LYH_collectEnrichment,
      onPlanFailed(LYH_data) {
        LYH_failure = LYH_data?.error || '未返回可用方案'
      },
      onError(LYH_message) {
        LYH_failure = LYH_message || '未返回可用方案'
      },
    }, { signal: LYH_controller.signal })
    if (!LYH_isCurrent()) return
    if (LYH_failure || !LYH_pendingPlan) throw new Error(LYH_failure || '未返回可用方案')
    if (Object.keys(LYH_enrichment).length) {
      LYH_pendingPlan.enrichment = { ...LYH_pendingPlan.enrichment, ...LYH_enrichment }
    }
    LYH_commitPlanChange(LYH_pendingPlan)
    ElMessage.success(`方案${planId}已重新生成`)
  } catch (LYH_error) {
    if (LYH_isCurrent() && LYH_error?.name !== 'AbortError') {
      ElMessage.error(`方案${planId}重新生成失败，已保留原方案：${LYH_error.message}`)
    }
  } finally {
    if (LYH_isCurrent()) {
      regenAbort = null
      regeneratingPlanId.value = null
      releaseLock()
    }
  }
}

async function resetForm() {
  // 第一次确认：放弃当前方案
  try {
    await ElMessageBox.confirm(
      '确定要放弃当前行程方案吗？此操作不可恢复。',
      '确认返回',
      { confirmButtonText: '确定放弃', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return  // 用户取消
  }

  // 确定放弃：中断生成流 + 轮次号加一 + 结束整组（取消的轮次不存草稿、不播报）
  abortSSE()
  const LYH_round = LYH_tracker.cancel()
  LYH_setRouteRound(LYH_round)
  LYH_groupActive.value = false
  LYH_reconnect.value = null
  LYH_streamError.value = ''
  LYH_announcement.value = ''
  LYH_lastCompletePlanId.value = null
  generating.value = false
  LYH_trace('round-cancel', { round: LYH_round })

  // 第二次确认（仅当有草稿时）：是否同步删除个人中心草稿
  if (draftId.value) {
    try {
      await ElMessageBox.confirm(
        '是否同时删除个人中心的草稿记录？选择"保留"可在个人中心继续查看。',
        '草稿处理',
        { confirmButtonText: '删除草稿', cancelButtonText: '保留草稿', type: 'warning' }
      )
      // 用户选择删除
      try { await tripApi.delete(draftId.value) } catch { /* ignore */ }
    } catch {
      // 用户选择保留 — 什么都不做，草稿留在数据库
    }
    draftId.value = null
    tripStore.draftId = null
  }

  // 清除用户搜索地点标记
  for (const id of [...locationMarkers.keys()]) {
    _removeLocationMarker(id)
  }
  _clearInterestMarkers()
  tripStore.clearLocations()
  tripStore.clearAll()
  form.LYH_brief = ''
  LYH_choices.value = {}
  Object.assign(form,{LYH_startClock:'', LYH_buffer:15, LYH_rest:9})
  form.LYH_choices = {}
  streamPlans.value = []
  streamNarration.value = ''
  offlineFallback.value = null
  savingEnabled.value = false
  activeResultPlanId.value = null
  showAllRoutes.value = true
  showRefinePanel.value = false
  hasBeenSaved.value = false
  sendingEmail.value = false
  savedTripId.value = null
  regenAbort?.abort()
  regeneratingPlanId.value = null
  regenAbort = null
  LYH_abortRefineRequest('idle', '', true)
  LYH_refineProgress.value = ''
  // 释放操作锁：确认放弃后即可立即重新生成
  releaseLock()
  discoveryDriving.clearAll()
  resultDriving.clearAll()
}

// ── Refinement 调整 ──
const showRefinePanel = ref(false)
const refinePanelEl = ref(null)
const refining = ref(false)
const refineInput = ref('')
const refineStreamPlan = ref(null)
const previousPlan = ref(null)
const refiningPlanId = ref(null)   // 追踪正在调整的方案plan_id，用于面板作用域化
// 独立于 refining：追踪正在调整的特定活动（发送→ 时设，确认替换/撤销/关闭时清）
const activityRefining = ref(null) // { day: number, activityName: string } | null

// ── 单套操作锁：换一换/微调串行互斥；整组生成由 LYH_groupActive/generating 单独约束 ──
const activeOperation = ref(null)  // { type: 'generate'|'regenerate'|'refine', planId: string|null }
function acquireLock(type, planId = null, LYH_owner = null) {
  if (activeOperation.value) {
    const op = activeOperation.value
    const msgs = {
      generate: 'AI 正在生成方案中，请稍候',
      regenerate: `方案${op.planId}正在重新生成中，请稍候`,
      refine: `方案${op.planId}正在调整中，请先完成或关闭`,
    }
    ElMessage.warning(msgs[op.type] || '操作正在进行中')
    return false
  }
  activeOperation.value = { type, planId, LYH_owner: LYH_owner || `${type}:${planId || ''}:${Date.now()}` }
  return true
}
function releaseLock(LYH_owner = null) {
  if (LYH_owner && activeOperation.value?.LYH_owner !== LYH_owner) return
  activeOperation.value = null
}
const isOperationLocked = computed(() => LYH_writing.value || !!activeOperation.value)

/** 整组级控件（共同要求输入 / 整组重做）锁：整组生成中或任一单套操作进行中均不可用 */
const LYH_groupControlsLocked = computed(() =>
  LYH_groupActive.value || generating.value || isOperationLocked.value
)

// 调整范围（整个方案 / 某天 / 某活动）
const refineScope = ref({ type: 'plan', day: null, activityName: null })
// 结构化参数微调（打开面板时从当前表单/方案初始化）
const refineParams = reactive({ days: 3, budgetAmount: 2000, crowd_type: '2', preferences: [] })
let refineParamsSnapshot = null
const refineCollapse = ref([])

// 客户端硬超时（覆盖后端两次最长模型调用与后处理），全程可取消
const LYH_REFINE_TIMEOUT_MS = 400000
const LYH_refineStatus = ref({ state: 'idle', message: '' })
const LYH_refineProgress = ref('')
let LYH_refineSeq = 0
let LYH_refineAbort = null
let LYH_refineTimer = null
let LYH_refineTimedOut = false
let LYH_refineLockOwner = null
// 确认替换准入：仅当「属于当前请求的合格预览」与「成功结束信号（done）」都到达后才为 true
const LYH_refineConfirmable = ref(false)
const LYH_refineGate = LYH_createRefineGate()

/** 清理本次待确认结果（失败/超时/取消/重试/关闭/撤销时调用），原方案保持不变。 */
function LYH_clearRefinePending() {
  refineStreamPlan.value = null
  LYH_refineConfirmable.value = false
  LYH_refineGate.LYH_reset()
}

function LYH_clearRefineTimer() {
  if (LYH_refineTimer) {
    clearTimeout(LYH_refineTimer)
    LYH_refineTimer = null
  }
}
function LYH_setRefineStatus(LYH_state, LYH_message = '') {
  LYH_refineStatus.value = { state: LYH_state, message: LYH_message }
}
function LYH_isRefineCurrent(LYH_seq, LYH_controller) {
  return LYH_refineSeq === LYH_seq && LYH_refineAbort === LYH_controller
}
function LYH_finishRefineRequest(LYH_seq, LYH_state, LYH_message = '') {
  if (LYH_refineSeq !== LYH_seq) return
  LYH_clearRefineTimer()
  LYH_refineAbort = null
  refining.value = false
  if (LYH_state !== 'success') {
    activityRefining.value = null
    // 非成功结束一律清理本次待确认结果，保留原方案
    LYH_clearRefinePending()
  }
  if (LYH_refineLockOwner) {
    releaseLock(LYH_refineLockOwner)
    LYH_refineLockOwner = null
  }
  LYH_setRefineStatus(LYH_state, LYH_message)
}
function LYH_abortRefineRequest(LYH_state = 'cancelled', LYH_message = '已取消调整，原方案已保留', LYH_incrementSeq = true) {
  const LYH_controller = LYH_refineAbort
  if (LYH_incrementSeq) LYH_refineSeq += 1
  LYH_clearRefineTimer()
  LYH_refineAbort = null
  LYH_clearRefinePending()
  if (LYH_controller) {
    try { LYH_controller.abort() } catch { /* ignore */ }
  }
  if (refining.value) {
    refining.value = false
    activityRefining.value = null
  }
  if (LYH_refineLockOwner) {
    releaseLock(LYH_refineLockOwner)
    LYH_refineLockOwner = null
  }
  LYH_setRefineStatus(LYH_state, LYH_message)
}
function LYH_cancelRefine() {
  if (!refining.value && !LYH_refineAbort) return
  LYH_abortRefineRequest('cancelled', '已取消调整，原方案已保留', true)
  LYH_refineProgress.value = ''
}

const refineDayOptions = computed(() =>
  (previousPlan.value?.days || []).map(d => ({
    value: d.day,
    label: `Day ${d.day} · ${d.title || ''}`,
  }))
)

const refineActivityOptions = computed(() => {
  const d = (previousPlan.value?.days || []).find(x => x.day === refineScope.value.day)
  return (d?.activities || [])
    .filter(a => a.type !== 'transport' && a.type !== 'rest')
    .map(a => a.name)
    .filter(Boolean)
})

// 切换范围类型/天时清理无效选择
watch(() => refineScope.value.type, (t) => {
  if (t === 'plan') {
    refineScope.value.day = null
    refineScope.value.activityName = null
  } else if (t === 'day') {
    refineScope.value.activityName = null
  }
})
watch(() => refineScope.value.day, () => {
  if (refineScope.value.activityName && !refineActivityOptions.value.includes(refineScope.value.activityName)) {
    refineScope.value.activityName = null
  }
})

const LYH_scopeIncomplete = computed(() => {
  const LYH_scope = refineScope.value
  if (LYH_scope.type === 'day') return !LYH_scope.day
  if (LYH_scope.type === 'activity') return !LYH_scope.day || !LYH_scope.activityName
  return false
})
const LYH_scopeIncompleteHint = computed(() => {
  const LYH_scope = refineScope.value
  if (LYH_scope.type === 'activity') return '请选择要调整的具体日期和活动后再发送'
  if (LYH_scope.type === 'day') return '请选择要调整的具体日期后再发送'
  return ''
})

function budgetLevelOf(amount) {
  if (amount <= 2000) return 'low'
  if (amount <= 4500) return 'mid'
  return 'high'
}

/** 组装 scope 参数（type=plan 返回 null）。 */
function buildRefineScope() {
  const s = refineScope.value
  if (s.type === 'day' && s.day) return { day: s.day }
  if (s.type === 'activity' && s.day && s.activityName) {
    return { day: s.day, activity_name: s.activityName }
  }
  return null
}

/** 组装 constraints 参数（与打开面板时的快照做 diff，无变化返回 null）。 */
function buildRefineConstraints() {
  if (!refineParamsSnapshot) return null
  const c = {}
  if (refineScope.value.type === 'plan' && refineParams.days !== refineParamsSnapshot.days) {
    c.days = refineParams.days
  }
  const newBudget = budgetLevelOf(refineParams.budgetAmount)
  if (newBudget !== budgetLevelOf(refineParamsSnapshot.budgetAmount)) c.budget = newBudget
  if (refineParams.budgetAmount !== refineParamsSnapshot.budgetAmount) c.LYH_budget_amount = refineParams.budgetAmount
  if (refineParams.crowd_type !== refineParamsSnapshot.crowd_type) c.crowd_type = refineParams.crowd_type
  const prefsChanged =
    JSON.stringify([...refineParams.preferences].sort()) !==
    JSON.stringify([...refineParamsSnapshot.preferences].sort())
  if (prefsChanged && refineParams.preferences.length) c.preferences = [...refineParams.preferences]
  return Object.keys(c).length ? c : null
}

// 有自由文本或参数变化、且范围选择完整时才可发送
const canSendRefine = computed(() =>
  !LYH_scopeIncomplete.value && (!!refineInput.value.trim() || !!buildRefineConstraints())
)

/** 生成旧方案 → 预览方案的逐日差异。 */
function LYH_activityChanged(LYH_before, LYH_after) {
  const LYH_keys = ['time', 'name', 'type', 'LYH_place_id', 'description', 'duration', 'cost']
  return LYH_keys.some(LYH_key => (LYH_before?.[LYH_key] ?? '') !== (LYH_after?.[LYH_key] ?? ''))
}
function LYH_buildRefineDiff(LYH_oldPlan, LYH_newPlan) {
  if (!LYH_oldPlan || !LYH_newPlan) return null
  const LYH_oldDays = new Map((LYH_oldPlan.days || []).map(LYH_day => [LYH_day.day, LYH_day]))
  const LYH_newDays = new Map((LYH_newPlan.days || []).map(LYH_day => [LYH_day.day, LYH_day]))
  const LYH_dayNums = [...new Set([...LYH_oldDays.keys(), ...LYH_newDays.keys()])].sort((LYH_a, LYH_b) => LYH_a - LYH_b)
  const LYH_days = LYH_dayNums.map(LYH_dayNum => {
    const LYH_oldActs = [...(LYH_oldDays.get(LYH_dayNum)?.activities || [])]
    const LYH_newActs = [...(LYH_newDays.get(LYH_dayNum)?.activities || [])]
    const LYH_oldPool = LYH_oldActs.map((LYH_item, LYH_idx) => ({ item: LYH_item, idx: LYH_idx, used: false }))
    const LYH_added = []
    const LYH_adjusted = []
    const LYH_unchanged = []
    for (const LYH_after of LYH_newActs) {
      let LYH_match = LYH_oldPool.find(LYH_o => !LYH_o.used && (LYH_o.item.name || '') === (LYH_after.name || ''))
      if (!LYH_match && LYH_after.LYH_place_id) {
        LYH_match = LYH_oldPool.find(LYH_o => !LYH_o.used && LYH_o.item.LYH_place_id === LYH_after.LYH_place_id)
      }
      if (!LYH_match && LYH_after.time) {
        LYH_match = LYH_oldPool.find(LYH_o => !LYH_o.used
          && (LYH_o.item.time || '') === (LYH_after.time || '')
          && (LYH_o.item.type || '') === (LYH_after.type || ''))
          || LYH_oldPool.find(LYH_o => !LYH_o.used && (LYH_o.item.time || '') === (LYH_after.time || ''))
      }
      if (!LYH_match) {
        LYH_added.push(LYH_after)
        continue
      }
      LYH_match.used = true
      if (LYH_activityChanged(LYH_match.item, LYH_after)) {
        LYH_adjusted.push({ before: LYH_match.item, after: LYH_after })
      } else {
        LYH_unchanged.push(LYH_after)
      }
    }
    const LYH_removed = LYH_oldPool.filter(LYH_o => !LYH_o.used).map(LYH_o => LYH_o.item)
    const LYH_changedCount = LYH_added.length + LYH_removed.length + LYH_adjusted.length
    return {
      day: LYH_dayNum,
      title: LYH_newDays.get(LYH_dayNum)?.title || LYH_oldDays.get(LYH_dayNum)?.title || '',
      added: LYH_added,
      removed: LYH_removed,
      adjusted: LYH_adjusted,
      unchanged: LYH_unchanged,
      changedCount: LYH_changedCount,
      unchangedDay: LYH_changedCount === 0,
    }
  })
  return {
    days: LYH_days,
    changedDays: LYH_days.filter(LYH_day => !LYH_day.unchangedDay),
    unchangedDays: LYH_days.filter(LYH_day => LYH_day.unchangedDay),
  }
}
const LYH_refineDiff = computed(() => LYH_buildRefineDiff(previousPlan.value, refineStreamPlan.value))

const quickRefineOptions = [
  { icon: 'inn', label: '换酒店', text: '把酒店换成更便宜的' },
  { icon: 'pin', label: '加景点', text: '在第二天多加一个景点' },
  { icon: 'book', label: '调预算', text: '把预算降低一些' },
  { icon: 'cup', label: '更轻松', text: '行程节奏太紧了，每天减少一些活动，安排得更轻松悠闲' },
  { icon: 'route', label: '更紧凑', text: '行程太松了，每天多安排1-2个景点' },
  { icon: 'exchange', label: '调顺序', text: '重新安排每天的游览顺序，让路线更合理' },
]

function openRefinePanel(plan) {
  // 只对完整且定稿的卡片开放（failed / missing / pending / 进行中的上一版不可调整）
  if (!LYH_isCompleteCard(plan) || !LYH_slotActionsEnabled(plan, LYH_groupActive.value)) {
    ElMessage.warning(`方案${plan?.plan_id || ''}尚未定稿，暂不可调整`)
    return
  }
  // ── 并发守卫 ──
  if (activeOperation.value) {
    const op = activeOperation.value
    if (op.type === 'generate') { ElMessage.warning('AI 正在生成方案中，请稍候'); return }
    if (op.type === 'regenerate') { ElMessage.warning('请等待"换一换"完成'); return }
    if (op.type === 'refine' && op.planId !== plan.plan_id) {
      ElMessage.warning(`方案${op.planId}正在调整中，请先完成或关闭`); return
    }
    if (op.type === 'refine' && op.planId === plan.plan_id) {
      // 同方案已打开面板，滚到面板位置
      nextTick(() => { refinePanelEl.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }) })
      return
    }
  }

  showRefinePanel.value = true
  refineInput.value = ''
  LYH_clearRefinePending()
  previousPlan.value = plan
  refiningPlanId.value = plan.plan_id
  // 面板与请求始终绑定用户当前所见的方案：未记录选中方案（默认显示）时也能直接打开
  if (plan?.plan_id && activeResultPlanId.value !== plan.plan_id) {
    activeResultPlanId.value = plan.plan_id
  }
  LYH_setRefineStatus('idle', '')
  LYH_refineProgress.value = ''
  // 初始化范围与参数
  refineScope.value = { type: 'plan', day: null, activityName: null }
  refineCollapse.value = []
  refineParams.days = plan?.days?.length || form.days
  refineParams.budgetAmount = plan.LYH_requirements?.LYH_budget_amount ?? form.budgetAmount
  refineParams.crowd_type = form.crowd_type
  refineParams.preferences = [...form.preferences]
  refineParamsSnapshot = {
    days: refineParams.days,
    budgetAmount: refineParams.budgetAmount,
    crowd_type: refineParams.crowd_type,
    preferences: [...refineParams.preferences],
  }
  // 自动滚动到调整面板
  nextTick(() => {
    refinePanelEl.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}

/** 活动行内"换掉"按钮 → 打开面板并预置范围与话术。 */
function onRefineActivity({ plan, day, activity }) {
  if (activeOperation.value || refining.value) {
    ElMessage.warning('AI 正在调整方案中，请稍候')
    return
  }
  openRefinePanel(plan)
  refineScope.value = { type: 'activity', day, activityName: activity?.name || null }
  refineInput.value = `换掉「${activity?.name || ''}」，推荐一个同类型的其他地点`
}

function closeRefinePanel() {
  // 关闭面板时中止当前请求，并递增序号让迟到的 done/error 全部失效
  const LYH_controller = LYH_refineAbort
  if (LYH_controller || refining.value) {
    LYH_refineSeq += 1
    LYH_clearRefineTimer()
    LYH_refineAbort = null
    if (LYH_controller) {
      try { LYH_controller.abort() } catch { /* ignore */ }
    }
    refining.value = false
  }
  if (LYH_refineLockOwner) {
    releaseLock(LYH_refineLockOwner)
    LYH_refineLockOwner = null
  }
  showRefinePanel.value = false
  refineInput.value = ''
  LYH_clearRefinePending()
  previousPlan.value = null
  refineParamsSnapshot = null
  activityRefining.value = null
  refiningPlanId.value = null
  LYH_refineProgress.value = ''
  LYH_setRefineStatus('idle', '')
}

function fillRefineInput(text) {
  if (refining.value) return
  refineInput.value = text
}

function toggleRefinePref(val) {
  if (refining.value) return
  const idx = refineParams.preferences.indexOf(val)
  if (idx > -1) refineParams.preferences.splice(idx, 1)
  else refineParams.preferences.push(val)
}

async function sendRefine() {
  if (LYH_scopeIncomplete.value) {
    LYH_setRefineStatus('error', LYH_scopeIncompleteHint.value)
    return
  }
  const scope = buildRefineScope()
  const constraints = buildRefineConstraints()
  let request = refineInput.value.trim()
  if (!request && !constraints) return
  if (!request) request = '请按以上参数微调方案'

  const planId = refiningPlanId.value
  const currentPlan = planResult.value?.plans?.find(
    p => p.plan_id === planId
  )
  if (!currentPlan) { ElMessage.warning('没有可调整的方案'); return }

  const LYH_seq = LYH_refineSeq + 1
  const LYH_lockOwner = `refine:${planId}:${LYH_seq}`
  if (!acquireLock('refine', planId, LYH_lockOwner)) return

  if (LYH_refineAbort) {
    const LYH_oldController = LYH_refineAbort
    LYH_refineAbort = null
    try { LYH_oldController.abort() } catch { /* ignore */ }
  }
  LYH_clearRefineTimer()
  LYH_refineSeq = LYH_seq
  LYH_refineLockOwner = LYH_lockOwner
  LYH_refineTimedOut = false
  const LYH_controller = new AbortController()
  LYH_refineAbort = LYH_controller
  refining.value = true
  // 重试/重发：上一次请求的待确认结果一律作废，原方案保持不变
  LYH_clearRefinePending()
  LYH_refineGate.LYH_begin(LYH_seq)
  LYH_refineProgress.value = '正在发送调整请求…'
  LYH_setRefineStatus('running', '')
  // 标记正在调整的特定活动（用于 TripCard 内原地显示遮罩）
  if (refineScope.value.type === 'activity' && refineScope.value.day && refineScope.value.activityName) {
    activityRefining.value = { day: refineScope.value.day, activityName: refineScope.value.activityName }
  } else {
    activityRefining.value = null
  }

  LYH_refineTimer = setTimeout(() => {
    if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
    LYH_refineTimedOut = true
    try { LYH_controller.abort() } catch { /* ignore */ }
  }, LYH_REFINE_TIMEOUT_MS)

  const base = import.meta.env.VITE_API_BASE || '/api/v1'

  try {
    await streamFetch(`${base}/trip/plan/refine`, {
      ...LYH_formRequest(),
      plan: currentPlan,
      request,
      scope,
      constraints,
    }, {
      onThinking(LYH_label) {
        if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
        if (LYH_label) LYH_refineProgress.value = LYH_label
      },
      onToken(LYH_content) {
        if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
        const LYH_text = typeof LYH_content === 'string' ? LYH_content.trim() : ''
        if (LYH_text) LYH_refineProgress.value = LYH_text
      },
      onTripCard(LYH_plan) {
        if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
        if (refiningPlanId.value !== planId) return
        // 预览只登记为本次请求的待确认结果，成功结束信号到达前不解锁确认
        if (!LYH_refineGate.LYH_registerPreview(LYH_seq, LYH_plan, planId)) return
        refineStreamPlan.value = LYH_plan
        LYH_refineConfirmable.value = false
        LYH_refineProgress.value = '预览已生成，等待本次调整结束…'
      },
      onDone() {
        if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
        if (!LYH_refineGate.LYH_markDone(LYH_seq) || !refineStreamPlan.value) {
          LYH_finishRefineRequest(LYH_seq, 'error', '调整未返回可用的预览，原方案已保留')
          LYH_refineProgress.value = ''
          return
        }
        // 合格预览 + 成功结束信号都到达 → 开放确认
        LYH_refineConfirmable.value = true
        LYH_finishRefineRequest(LYH_seq, 'success', '')
        LYH_refineProgress.value = ''
      },
      onError(LYH_msg) {
        if (!LYH_isRefineCurrent(LYH_seq, LYH_controller)) return
        // 失败后即使随后收到 done 也不得解锁确认
        LYH_refineGate.LYH_markFailed()
        LYH_finishRefineRequest(LYH_seq, 'error', `调整失败：${LYH_msg}`)
        LYH_refineProgress.value = ''
      },
    }, { signal: LYH_controller.signal })
  } catch (e) {
    // 已取消 / 已关闭 / 已被新请求替代：忽略迟到错误
    if (LYH_refineSeq !== LYH_seq || LYH_refineAbort !== LYH_controller) return
    // 断流 / 超时 / 取消 / 传输异常：清理本次待确认结果，保留原方案
    LYH_clearRefinePending()
    if (e?.name === 'AbortError') {
      if (LYH_refineTimedOut) {
        LYH_finishRefineRequest(LYH_seq, 'timeout', '调整超时（400 秒），原方案已保留，可重试')
      } else {
        LYH_finishRefineRequest(LYH_seq, 'cancelled', '已取消调整，原方案已保留')
      }
    } else {
      LYH_finishRefineRequest(LYH_seq, 'error', `调整请求失败：${e?.message || '请重试'}`)
    }
    LYH_refineProgress.value = ''
  }
}

function confirmRefine() {
  // 只有本次请求的合格预览 + 成功结束信号都到达后才允许替换
  if (!LYH_refineConfirmable.value || !refineStreamPlan.value || !previousPlan.value) {
    ElMessage.warning('当前没有可确认的调整结果')
    return
  }
  const LYH_currentPlan = streamPlans.value.find(LYH_plan => LYH_plan.plan_id === refiningPlanId.value)
  // 只忽略迟到周边增量（enrichment）；主行程被替换/更新则必须重新打开微调
  if (!LYH_currentPlan || LYH_planMainKey(LYH_currentPlan) !== LYH_planMainKey(previousPlan.value)) {
    ElMessage.warning('当前方案已更新，请重新打开微调')
    closeRefinePanel()
    return
  }
  if (LYH_refineLockOwner) {
    releaseLock(LYH_refineLockOwner)
    LYH_refineLockOwner = null
  }
  // 统一走 trip_card 处理：整项替换 streamPlans + 重画该方案地图路线
  const LYH_updatedPlan = { ...refineStreamPlan.value, plan_id: refiningPlanId.value }
  LYH_commitPlanChange(LYH_updatedPlan)
  previousPlan.value = null
  LYH_clearRefinePending()
  refineInput.value = ''
  activityRefining.value = null
  refiningPlanId.value = null
  LYH_refineProgress.value = ''
  LYH_setRefineStatus('idle', '')
  ElMessage.success('方案已更新')
}

function undoRefine() {
  if (LYH_refineAbort || refining.value) {
    const LYH_controller = LYH_refineAbort
    LYH_refineSeq += 1
    LYH_clearRefineTimer()
    LYH_refineAbort = null
    if (LYH_controller) {
      try { LYH_controller.abort() } catch { /* ignore */ }
    }
    refining.value = false
  }
  if (LYH_refineLockOwner) {
    releaseLock(LYH_refineLockOwner)
    LYH_refineLockOwner = null
  }
  LYH_clearRefinePending()
  activityRefining.value = null
  refiningPlanId.value = null
  LYH_refineProgress.value = ''
  LYH_setRefineStatus('idle', '')
  // previousPlan 保留在 streamPlans 中，未被替换
  ElMessage.info('已撤销调整')
}

async function savePlan(selectedPlan) {
  // 未指定方案时取第一张可保存的完整卡片（不保存失败占位）
  const plan = selectedPlan || LYH_draftPlans(streamPlans.value)[0] || null
  if (!plan && !planResult.value?.days) {
    ElMessage.warning('没有可保存的行程')
    return
  }
  if (LYH_pendingClock.has(plan?.plan_id)) { ElMessage.info("正在核对这套方案的车程，请稍候"); return }
  if (LYH_savePending) return
  LYH_savePending = true
  const LYH_round = LYH_tracker.seq
  try {
    await LYH_draftRequest
    if (!LYH_tracker.isCurrent(LYH_round)) return
    const payload = {
      title: form.title || plan?.title || plan?.theme || 'AI 行程方案',
      days: form.days,
      crowd_type: form.crowd_type,
      preferences: form.preferences,
      plan_content: plan
        ? { plans: [plan], origin: form.origin, enrichment: plan.enrichment || null, route_geo: plan.route_geo || null }
        : { plans: [], ...planResult.value, origin: form.origin },
    }
    const LYH_draftId = draftId.value
    let result = null
    if (LYH_draftId) {
      // 升级草稿 → 正式方案
      result = await tripApi.updatePlan(LYH_draftId, { ...payload, status: 'generated' })
    } else {
      result = await tripApi.importPlan(payload)
    }
    if (!LYH_tracker.isCurrent(LYH_round)) return
    if (LYH_draftId) {
      draftId.value = null
      tripStore.draftId = null
    }
    savedTripId.value = result?.id || LYH_draftId
    hasBeenSaved.value = true
    ElMessage.success('行程已保存！可在个人中心查看')
  } catch {
    ElMessage.error('保存失败，请重试')
  } finally {
    LYH_savePending = false
  }
}

async function sendTripEmail(plan) {
  if (!plan) { ElMessage.warning('没有可发送的行程'); return }
  if (!savedTripId.value) { ElMessage.warning('请先保存行程'); return }
  sendingEmail.value = true
  try {
    let mapBase64 = null
    try {
      const mapCanvas = resultMapRef.value?.getMapCanvas?.()
      if (mapCanvas) {
        mapBase64 = mapCanvas.toDataURL('image/png').replace(/^data:image\/png;base64,/, '')
      }
    } catch { console.warn('[TripCreate] 地图截图不可用，发送纯文字邮件') }
    await tripApi.sendEmail(savedTripId.value, {
      plan_content: { plans: [plan], origin: form.origin },
      map_image_base64: mapBase64,
    })
    ElMessage.success('行程已发送至您的注册邮箱')
  } catch (e) {
    ElMessage.error(e.message || '发送失败，请重试')
  } finally { sendingEmail.value = false }
}

async function exportPlanImage(plan) {
  if (!plan) { ElMessage.warning('没有可导出的方案'); return }
  try {
    await exportTripWithMap(resultMapRef.value, plan, `潮汕行程_${plan.title || plan.plan_id || '方案'}.png`, form.origin)
    ElMessage.success('已发起行程长图下载')
  } catch {
    ElMessage.error('导出失败，请重试')
  }
}

function mockPlan() {
  return {
    _offline: true,
    days: [
      { day: 1, title: '汕头老城 · 美食初探', spots: [
        { name: '小公园骑楼群', type: '景点', duration: '1.5小时', tip: '拍摄骑楼最佳时间在上午' },
        { name: '八合里海记牛肉火锅', type: '美食', duration: '1小时', tip: '吊龙和匙柄是必点' },
        { name: '西堤公园', type: '景点', duration: '1小时', tip: '傍晚看日落位置绝佳' },
      ]},
      { day: 2, title: '潮州古城 · 非遗之旅', spots: [
        { name: '广济桥', type: '景点', duration: '1.5小时', tip: '中国四大古桥之一' },
        { name: '工夫茶体验馆', type: '体验', duration: '1.5小时', tip: '学习二十一式冲泡法' },
        { name: '牌坊街', type: '街区', duration: '2小时', tip: '品尝地道小吃' },
      ]},
      { day: 3, title: '南澳岛 · 海岛风光', spots: [
        { name: '青澳湾', type: '景点', duration: '2小时', tip: '广东最美的海湾之一' },
        { name: '南澳总兵府', type: '历史', duration: '1小时', tip: '明清海防重地' },
        { name: '海鲜大排档', type: '美食', duration: '1.5小时', tip: '现捞现做' },
      ]},
    ],
    tips: ['潮汕秋冬季节（10月-次年4月）是最佳旅游时间', '牛肉火锅建议午餐去，牛肉最新鲜', '部分非遗体验项目需提前预约'],
    crowd_label: crowdNumberOptions.find(c => c.value === form.crowd_type)?.label || '',
    preferences: form.preferences,
  }
}
</script>

<style scoped>
/* ==========================================
   全屏布局
   ========================================== */
.trip-full-page {
  display: flex;
  height: calc(100vh - 64px);  /* 减去顶部导航栏高度 */
  position: relative;
  overflow: hidden;
}

/* ==========================================
   侧边栏
   ========================================== */
.map-sidebar {
  --trip-paper: #faf7ef;
  --trip-ink: #1c3430;
  --trip-muted: #52665d;
  --trip-rule: #d9ded1;
  --trip-accent: #22594b;
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  z-index: 1000;
  width: 60px;
  background: var(--trip-paper);
  border-right: 1px solid var(--trip-rule);
  box-shadow: 4px 0 24px #17382b1a;
  transition: width 0.3s cubic-bezier(0.25, 0.1, 0.25, 1);
  display: flex;
  overflow: hidden;
}

@media (min-width: 769px) {
  .trip-atlas-page { --LYH_panelWidth: 40vw; }
  .map-sidebar.sidebar--expanded { width: var(--LYH_panelWidth); }
}

/* ── 收起态图标列 ── */
.sidebar-collapsed {
  width: 60px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 12px;
  gap: 20px;
}

.sidebar--expanded .sidebar-collapsed {
  display: none;
}

.pin-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid oklch(0 0 0 / 0.1);
  background: var(--surface, #fff);
  cursor: pointer;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s, border-color 0.2s;
  flex-shrink: 0;
}

.pin-btn.sidebar-open {
  width: 44px;
  height: auto;
  padding: 12px 6px;
  flex-direction: column;
  gap: 7px;
  background: var(--trip-accent);
  color: #fff;
  border-color: transparent;
  font-size: 12px;
  font-weight: 700;
}

.sidebar-open .el-icon { font-size: 18px; }
.sidebar-open .sidebar-open__arrow { font-size: 12px; }
.LYH_foldPanel {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  gap: 3px;
  min-height: 34px;
  padding: 0 10px;
  border: 1px solid var(--atlas-rule);
  border-radius: 5px;
  background: var(--atlas-sheet);
  color: var(--atlas-blue);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.LYH_foldPanel:hover { color: #fff; background: var(--atlas-blue); }
.LYH_foldPanel .el-icon { transition: transform .2s; }
.LYH_foldPanel:hover .el-icon { transform: translateX(-2px); }

/* ── 展开态内容区 ── */
.sidebar-expanded {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  display: none;
  padding: 22px;
  min-width: 0;
}

.sidebar--expanded .sidebar-expanded {
  display: flex;
  flex-direction: column;
}

/* 移动端收起手柄 — 桌面端隐藏，样式见 ≤768px 媒体块 */
.mobile-panel-close {
  display: none;
}

.sidebar-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-shrink: 0;
  gap: 10px;
  margin: 0 0 22px;
  padding: 22px 18px 20px;
  border-radius: 13px;
  color: #fff9e7;
  background:
    repeating-radial-gradient(ellipse at 120% 160%, transparent 0 13px, #c6d1ad36 14px 15px, transparent 16px 24px),
    #193e36;
  animation: trip-arrive 220ms ease-out both;
}

.sidebar-header h2 {
  font-size: clamp(1.55rem, 2.2vw, 2rem);
  line-height: 1.23;
  margin: 0;
  font-family: var(--font-display, 'Noto Serif SC', serif);
}
.sidebar-header p { margin: 8px 0 0; max-width: 24ch; color: #dfecd9; font-size: .83rem; line-height: 1.55; }
@keyframes trip-arrive {
  from { opacity: .78; transform: translateY(5px); }
  to { opacity: 1; transform: none; }
}

/* ── 单页表单 ── */
.sidebar-form {
  flex: 1;
  overflow-y: auto;
  padding: 1px 6px 2px 1px;
  scrollbar-color: #a4b4a5 transparent;
  scrollbar-width: thin;
  --el-color-primary: var(--trip-accent);
}

.sidebar-fields { display: grid; grid-template-columns: minmax(0, 1fr) minmax(100px, 0.64fr); gap: 15px; }
.sidebar-fields :deep(.el-input-number) { width: 100%; }
.sidebar-field-heading { display: flex; align-items: start; justify-content: space-between; gap: 10px; }
.sidebar-form .form-group { margin-bottom: 20px; }
.sidebar-form .form-group label { color: var(--trip-ink); }
.sidebar-form .form-group small { margin-left: 6px; color: var(--trip-muted); font-weight: 400; }
.sidebar-form .field-hint { margin: 2px 0 0; color: var(--trip-muted); }
.sidebar-form :deep(.el-input__wrapper),
.sidebar-form :deep(.el-textarea__inner) { background: #fffdfa; box-shadow: 0 0 0 1px var(--trip-rule) inset; }
.sidebar-form :deep(.el-input__wrapper.is-focus),
.sidebar-form :deep(.el-textarea__inner:focus) { box-shadow: 0 0 0 2px var(--trip-accent) inset; }
.sidebar-form .budget-slider-wrap { padding: 3px 0 0; margin: 0; }
.sidebar-budget-label {
  background: #e6eee3;
  color: #285547;
  border-radius: 4px;
  margin: 0;
  padding: 3px 7px;
  font-size: 0.72rem;
}
.sidebar-form .crowd-number-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 7px; }
.sidebar-form .pref-grid { gap: 8px; }
.sidebar-form .crowd-number-btn,
.sidebar-form .pref-card {
  min-height: 42px;
  min-width: 0;
  padding: 6px 4px;
  border: 1px solid var(--trip-rule);
  border-radius: 8px;
  background: #fffdfa;
  color: var(--trip-ink);
  box-shadow: none;
  font-size: 0.8rem;
}
.sidebar-form .pref-label { font-size: 0.82rem; color: inherit; }
.sidebar-form .crowd-number-btn.selected,
.sidebar-form .pref-card.on { border-color: var(--trip-accent); background: #e6eee3; color: #194b3e; }
.sidebar-form .crowd-number-btn:hover,
.sidebar-form .pref-card:hover { border-color: var(--trip-accent); transform: translateY(-1px); }
.map-sidebar button:focus-visible { outline: 2px solid #257461; outline-offset: 2px; }
.sidebar-header button:focus-visible { outline-color: var(--atlas-blue); }
.sidebar-submit { flex-shrink: 0; border-top: 1px solid var(--trip-rule); padding-top: 12px; }

.form-group {
  margin-bottom: 18px;
}

.form-group label {
  display: block;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin-bottom: 6px;
}

.field-hint {
  display: inline-block;
  font-size: 0.75rem;
  color: var(--muted, #999);
  margin-left: 10px;
  vertical-align: middle;
}

/* 预算滑块 */
.budget-slider-wrap {
  padding: 8px 8px 0;
  margin: 0 2px;
}
.budget-type-badge {
  margin-top: 8px;
  display: inline-block;
  padding: 6px 18px;
  border-radius: 20px;
  font-size: 0.9rem;
  font-weight: 700;
  color: #fff;
  transition: all 0.3s;
}
.budget-type-badge.budget-low {
  background: linear-gradient(135deg, #67c23a, #529b2e);
}
.budget-type-badge.budget-mid {
  background: linear-gradient(135deg, #e6a23c, #cf8e2e);
}
.budget-type-badge.budget-high {
  background: linear-gradient(135deg, #c4565d, #b03a42);
}

/* 人数选择 */
.crowd-number-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.crowd-number-btn {
  flex: 1;
  min-width: 56px;
  padding: 12px 8px;
  border: 2px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  cursor: pointer;
  background: #fff;
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--ink);
  transition: all 0.2s;
  text-align: center;
}
.crowd-number-btn:hover {
  border-color: oklch(0.55 0.18 28 / 0.3);
  background: oklch(0.55 0.18 28 / 0.03);
}
.crowd-number-btn.selected {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
  color: var(--brand-red, oklch(0.53 0.22 25));
  box-shadow: 0 0 0 3px oklch(0.53 0.22 25 / 0.08);
}

/* 偏好网格 */
.pref-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.pref-card {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 14px 8px;
  border: 2px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.pref-card:hover {
  border-color: oklch(0.55 0.18 28 / 0.25);
}

.pref-card.on {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
}

.pref-label { font-size: 0.95rem; font-weight: 700; color: var(--ink); }

.pref-warning {
  margin-top: 8px;
  font-size: 0.75rem;
  color: var(--accent, #f56c6c);
  text-align: center;
}

/* 生成按钮 */
.generate-btn {
  width: 100%;
  padding: 12px 20px;
  margin-top: 0;
  border: none;
  border-radius: 6px;
  background: var(--trip-accent);
  color: #fff;
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  transition: opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  box-shadow: 0 2px 6px #22594b29;
}

.generate-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 4px 10px #22594b40;
}

.generate-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* ── AI 结果区 ── */
.sidebar-result {
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow-y: auto;
  min-width: 0;
}

.sidebar-result :deep(.trip-card) {
  background: #fffdfa;
  border: 1px solid var(--trip-rule);
  border-radius: 8px;
}
.sidebar-result :deep(.trip-card__content) { display: flex; flex-direction: column; }
.sidebar-result :deep(.trip-plan__summary) { order: -2; }
.sidebar-result :deep(.trip-day-section) { order: -1; }
.sidebar-result :deep(.trip-card__icon) { display: none; }
.sidebar-result :deep(.trip-card__title) { color: var(--trip-ink); }
.sidebar-result :deep(.trip-tabs .el-tabs__item.is-active) { color: var(--trip-accent); }
.sidebar-result :deep(.trip-tabs .el-tabs__active-bar) { background: var(--trip-accent); }
.sidebar-result :deep(.trip-day-nav) {
  display: flex; gap: 6px; padding: 3px 2px 8px; overflow-x: auto;
  scrollbar-width: thin;
}
.sidebar-result :deep(.trip-day-nav button) {
  flex: 0 0 auto; min-width: 74px; padding: 6px 9px; min-height: 36px;
  font: inherit; font-size: .82rem; color: var(--trip-ink); background: #f7f6ed;
  border: 1px solid var(--trip-rule); border-radius: 6px; cursor: pointer;
  transition: background-color .17s, color .17s, border-color .17s;
}
.sidebar-result :deep(.trip-day-nav button:hover) { border-color: var(--trip-accent); }
.sidebar-result :deep(.trip-day-nav button[aria-pressed='true']) {
  color: white; background: var(--trip-accent); border-color: var(--trip-accent);
}
.sidebar-result :deep(.trip-day-accordion) { border: 0; }
.sidebar-result :deep(.trip-day-accordion .el-collapse-item__header) { display: none; }
.sidebar-result :deep(.trip-day-accordion .el-collapse-item__wrap) { background: transparent; border: 0; }
.sidebar-result :deep(.trip-day-accordion .el-collapse-item__content) { padding-bottom: 0; }
.sidebar-result :deep(.trip-day-accordion .el-collapse-item.is-active .el-collapse-item__content) {
  animation: trip-arrive 180ms ease-out both;
}
.sidebar-result :deep(.trip-day-intro) { padding: 5px 1px 10px; color: var(--trip-ink); }
.sidebar-result :deep(.trip-day-free) {
  margin: 6px 0 0; padding: 4px 9px; width: fit-content;
  border-radius: 4px; background: #f3ead7; color: #604720; font-size: .78rem;
}
.sidebar-result :deep(.trip-day-accordion .activity-item) {
  padding: 8px 4px; border-radius: 0; border-bottom: 1px solid var(--trip-rule);
}
.sidebar-result :deep(.trip-day-accordion .activity-time) { color: var(--trip-accent); font-variant-numeric: tabular-nums; }
.sidebar-result :deep(.trip-day-notes) { margin-top: 3px; }
.sidebar-result :deep(.trip-day-notes summary) {
  width: fit-content; color: var(--trip-muted); cursor: pointer; font-size: .75rem;
}
@media (prefers-reduced-motion: reduce) {
  .sidebar-header, .sidebar-result :deep(.trip-day-accordion .el-collapse-item.is-active .el-collapse-item__content) {
    animation: none;
  }
  .map-sidebar, .generate-btn, .sidebar-form .crowd-number-btn, .sidebar-form .pref-card,
  .sidebar-result :deep(.trip-day-nav button) { transition: none; }
  .generate-btn:hover, .sidebar-form .crowd-number-btn:hover, .sidebar-form .pref-card:hover { transform: none; }
}

.result-header {
  position: sticky;
  top: 0;
  z-index: 18;
  background: var(--atlas-paper);
  flex-wrap: wrap;
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid oklch(0 0 0 / 0.06);
}

.result-header__status {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin-left: auto;
}

.back-btn {
  background: none;
  border: 1px solid oklch(0 0 0 / 0.12);
  border-radius: 8px;
  padding: 6px 14px;
  font-size: 0.85rem;
  color: var(--ink);
  cursor: pointer;
  transition: background 0.2s;
}

.back-btn:hover {
  background: oklch(0 0 0 / 0.04);
}

.result-map {
  border-radius: 10px;
  overflow: hidden;
  margin-bottom: 12px;
  box-shadow: var(--shadow-sm, 0 2px 8px oklch(0 0 0 / 0.06));
}

.plan-fallback {
  flex: 1;
  overflow-y: auto;
}

.plan-days-compact {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 16px;
}

.plan-day-compact {
  border: 1px solid oklch(0 0 0 / 0.07);
  border-radius: 10px;
  padding: 12px;
}

.plan-day-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.day-badge {
  background: var(--brand-red, oklch(0.53 0.22 25));
  color: #fff;
  padding: 2px 10px;
  border-radius: 10px;
  font-size: 0.7rem;
  font-weight: 600;
}

.plan-day-head strong {
  font-size: 0.88rem;
  color: var(--ink);
}

.plan-day-spots {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-left: 4px;
}

.plan-spot {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.78rem;
}

.spot-dur {
  color: var(--muted);
  min-width: 56px;
  font-size: 0.72rem;
}

.spot-name {
  flex: 1;
  color: var(--ink);
  font-weight: 500;
}

/* ── 离线方案警告 ── */
.offline-banner {
  margin: 0 0 12px;
  padding: 8px 14px;
  background: #FFF3E0;
  border: 1px solid #FFB74D;
  border-radius: 8px;
  font-size: 0.8rem;
  color: #E65100;
  text-align: center;
}

/* ── SSE 流式叙述 ── */
.stream-narration {
  padding: 14px 16px;
  margin-bottom: 12px;
  background: oklch(0.55 0.18 28 / 0.04);
  border-radius: 10px;
  border-left: 3px solid oklch(0.53 0.22 25 / 0.35);
  min-height: 40px;
  max-height: 140px;
  overflow: hidden;
  animation: breathe 2.5s ease-in-out infinite;
}

.stream-narration p {
  margin: 0;
  font-size: 0.85rem;
  line-height: 1.7;
  color: var(--ink, #1a1a1a);
  white-space: pre-wrap;
  overflow-wrap: break-word;
  word-break: break-word;
  overflow: hidden;
  max-height: 112px;
  overflow-y: auto;
}

/* ── 步骤指示器 ── */
.step-indicator {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  padding: 12px 4px;
  margin-bottom: 12px;
  background: oklch(0.55 0.18 28 / 0.02);
  border-radius: 10px;
  overflow-x: auto;
  flex-shrink: 0;
}

.step-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  transition: all 0.3s ease;
}

.step-dot {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  font-size: 13px;
  background: oklch(0 0 0 / 0.06);
  color: var(--muted);
  transition: all 0.35s ease;
}

.step--active .step-dot {
  background: var(--brand-red, oklch(0.53 0.22 25));
  color: #fff;
  box-shadow: 0 0 0 4px oklch(0.53 0.22 25 / 0.15);
  animation: pulse-dot 1.8s ease-in-out infinite;
}

.step--done .step-dot {
  background: var(--brand-red, oklch(0.53 0.22 25));
  color: #fff;
  opacity: 0.7;
}

.step-label {
  font-size: 0.68rem;
  font-weight: 500;
  color: var(--muted);
  white-space: nowrap;
  transition: color 0.35s ease;
}

.step--active .step-label {
  color: var(--brand-red, oklch(0.53 0.22 25));
  font-weight: 700;
}

.step--done .step-label {
  color: var(--muted);
}

.step-line {
  width: 28px;
  height: 2px;
  background: oklch(0 0 0 / 0.08);
  margin: 0 3px 18px;
  border-radius: 1px;
  flex-shrink: 0;
  transition: background 0.35s ease;
}

.step-line--active {
  background: var(--brand-red, oklch(0.53 0.22 25));
  opacity: 0.6;
}

/* ── Refinement 调整面板 ── */
.refine-panel {
  margin-top: 12px;
  padding: 16px;
  background: var(--surface, #fff);
  border: 1px solid oklch(0.55 0.18 28 / 0.15);
  border-radius: 12px;
}

.refine-panel__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  font-size: 0.9rem;
  margin-bottom: 12px;
  color: var(--ink, #1a1a1a);
}

.refine-close-btn {
  background: none;
  border: 1px solid oklch(0 0 0 / 0.1);
  border-radius: 6px;
  width: 28px;
  height: 28px;
  cursor: pointer;
  font-size: 0.8rem;
  color: var(--muted, #999);
  display: flex;
  align-items: center;
  justify-content: center;
}

.refine-close-btn:hover {
  background: oklch(0 0 0 / 0.04);
  color: var(--ink, #1a1a1a);
}

/* ── 调整范围选择器 ── */
.refine-scope {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.refine-scope__selects {
  display: flex;
  gap: 8px;
}

.refine-scope__selects .el-select {
  flex: 1;
  min-width: 0;
}

/* ── 参数微调折叠区 ── */
.refine-params-collapse {
  margin-bottom: 12px;
  border-top: none;
  border-bottom: none;
}

.refine-params-collapse :deep(.el-collapse-item__header) {
  font-size: 0.85rem;
  font-weight: 600;
  height: 36px;
  line-height: 36px;
  border-bottom: none;
}

.refine-params-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}

.refine-param-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.refine-param-row label {
  font-size: 0.8rem;
  color: var(--muted, #999);
  white-space: nowrap;
  min-width: 56px;
}

.refine-param-row--slider {
  padding-right: 12px;
}

.refine-param-row--slider .el-slider {
  flex: 1;
  margin: 0 8px 8px 4px;
}

.crowd-number-grid--compact {
  gap: 6px;
}

.crowd-number-grid--compact .crowd-number-btn {
  min-width: 40px;
  padding: 4px 6px;
  border-width: 1px;
  border-radius: 8px;
  font-size: 0.75rem;
}

.pref-grid--compact {
  gap: 6px;
}

.pref-grid--compact .pref-card {
  padding: 6px 4px;
  border-width: 1px;
  border-radius: 8px;
}

.pref-grid--compact .pref-label {
  font-size: 0.75rem;
}


.refine-quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}

.refine-quick-btn {
  padding: 5px 12px;
  border: 1px solid oklch(0 0 0 / 0.1);
  border-radius: 8px;
  background: var(--bg, #fafafa);
  font-size: 0.78rem;
  cursor: pointer;
  color: var(--ink, #333);
  transition: all 0.2s;
  white-space: nowrap;
}

.refine-quick-btn:hover {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
}

.refine-input-row {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.refine-input-row :deep(.el-input) {
  flex: 1;
}

.refine-result {
  padding: 12px;
  background: oklch(0.53 0.22 25 / 0.04);
  border-radius: 8px;
  border-left: 3px solid var(--brand-red, oklch(0.53 0.22 25));
}

.refine-result__summary {
  font-size: 0.85rem;
  color: var(--ink, #1a1a1a);
  margin-bottom: 10px;
  line-height: 1.5;
}

.refine-result__actions {
  display: flex;
  gap: 8px;
}

.refine-result__preview-label {
  display: inline-block;
  margin-bottom: 8px;
  padding: 2px 8px;
  border-radius: 6px;
  background: oklch(0.53 0.22 25 / 0.1);
  color: var(--brand-red, oklch(0.53 0.22 25));
  font-size: 0.76rem;
  font-weight: 600;
}

.refine-hint {
  font-size: 0.76rem;
  color: #b45309;
}

.refine-param-hint {
  font-size: 0.7rem;
  color: var(--muted, #999);
  font-weight: 400;
}

.refine-quick-btn:disabled,
.crowd-number-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.refine-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--bg, #fafafa);
  font-size: 0.78rem;
  color: var(--ink, #333);
}

.refine-progress__spinner {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  border: 2px solid oklch(0 0 0 / 0.12);
  border-top-color: var(--brand-red, oklch(0.53 0.22 25));
  border-radius: 50%;
  animation: refine-spin 0.8s linear infinite;
}

.refine-progress__text {
  flex: 1;
  min-width: 0;
  overflow-wrap: break-word;
  word-break: break-word;
}

@keyframes refine-spin {
  to { transform: rotate(360deg); }
}

.refine-status {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  font-size: 0.78rem;
  line-height: 1.5;
  border: 1px solid transparent;
}

.refine-status--error,
.refine-status--timeout {
  background: oklch(0.58 0.2 25 / 0.08);
  border-color: oklch(0.58 0.2 25 / 0.3);
  color: #9f1239;
}

.refine-status--cancelled {
  background: var(--bg, #fafafa);
  border-color: oklch(0 0 0 / 0.1);
  color: var(--muted, #666);
}

.refine-status__text {
  flex: 1;
  min-width: 0;
  overflow-wrap: break-word;
  word-break: break-word;
}

.refine-status__actions {
  flex-shrink: 0;
}

.refine-diff {
  margin: 8px 0 12px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--surface, #fff);
  border: 1px solid oklch(0 0 0 / 0.08);
  font-size: 0.76rem;
}

.refine-diff__title {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 8px;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin-bottom: 6px;
}

.refine-diff__count {
  font-weight: 400;
  color: var(--muted, #777);
}

.refine-diff__day {
  padding: 6px 0;
  border-top: 1px dashed oklch(0 0 0 / 0.08);
}

.refine-diff__day:first-of-type {
  border-top: none;
}

.refine-diff__day--unchanged {
  color: var(--muted, #777);
}

.refine-diff__day-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  margin-bottom: 3px;
}

.refine-diff__tag {
  flex-shrink: 0;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 0.68rem;
  font-weight: 600;
}

.refine-diff__tag--same {
  background: oklch(0 0 0 / 0.06);
  color: var(--muted, #777);
}

.refine-diff__tag--changed {
  background: oklch(0.53 0.22 25 / 0.12);
  color: var(--brand-red, oklch(0.53 0.22 25));
}

.refine-diff__line {
  padding: 1px 0;
  line-height: 1.45;
  overflow-wrap: break-word;
  word-break: break-word;
}

.refine-diff__line--added { color: #15803d; }
.refine-diff__line--removed { color: #b91c1c; }
.refine-diff__line--adjusted { color: #b45309; }
.refine-diff__line--same { color: var(--muted, #777); }

.plan-empty {
  text-align: center;
  padding: 24px;
  color: var(--muted);
}

.plan-generating {
  text-align: center;
  padding: 32px 24px;
  color: var(--muted);
}

.plan-generating__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background: oklch(0.53 0.22 25 / 0.08);
  color: var(--brand-red, oklch(0.53 0.22 25));
  margin-bottom: 16px;
  animation: breathe 2s ease-in-out infinite;
}

.plan-generating__title {
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin: 0 0 8px;
}

.plan-generating__hint {
  font-size: 0.78rem;
  color: var(--muted);
  margin: 0;
  line-height: 1.5;
  overflow-wrap: break-word;
  word-break: break-word;
}

.plan-generating__sub {
  font-size: 13px;
  color: oklch(0 0 0 / 0.4);
  margin-top: 6px !important;
  max-height: 120px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
  overflow-wrap: break-word;
}

.result-actions {
  display: flex;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid oklch(0 0 0 / 0.06);
}

/* ==========================================
   关键帧动画
   ========================================== */
@keyframes breathe {
  0%, 100% {
    border-color: oklch(0.53 0.22 25 / 0.2);
    box-shadow: 0 0 0 0 oklch(0.53 0.22 25 / 0.06);
  }
  50% {
    border-color: oklch(0.53 0.22 25 / 0.55);
    box-shadow: 0 0 10px 2px oklch(0.53 0.22 25 / 0.06);
  }
}

@keyframes pulse-dot {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.35); opacity: 0.5; }
}

/* ==========================================
   搜索框包装器 — 跟随侧边栏平滑偏移
   ========================================== */
.map-search-wrapper {
  left: 16px;
  position: absolute;
  top: 16px;
  z-index: 130; /* 高于 SearchLocationList(120)，避免搜索联想下拉被地点面板遮挡 */
  transition: left 0.3s cubic-bezier(0.25, 0.1, 0.25, 1);
}

/* ==========================================
   全屏地图
   ========================================== */
.map-main {
  flex: 1;
  position: relative;
}

.map-loading-overlay {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  background: oklch(0.96 0.002 80 / 0.9);
  color: var(--muted, #999);
  font-size: 0.9rem;
}

/* ── 底部统计栏 ── */
/* ── 方案路线切换条 ── */
.route-switcher {
  position: absolute;
  bottom: 52px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 110;
  display: flex;
  gap: 0;
  background: rgba(255, 255, 255, 0.94);
  border-radius: 24px;
  padding: 4px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
  backdrop-filter: blur(8px);
}

.rs-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border: none;
  background: transparent;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary, #666);
  cursor: pointer;
  transition: all 0.25s ease;
  white-space: nowrap;
  font-family: inherit;
}

.rs-btn:hover {
  background: rgba(0, 0, 0, 0.04);
  color: var(--text-primary, #333);
}

.rs-btn--active {
  background: rgba(0, 0, 0, 0.08);
  color: var(--text-primary, #222);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.rs-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

@media (max-width: 768px) {
  .route-switcher {
    /* 底栏 60px + 统计栏约 30px + 6px 间隙，避免被固定底栏遮挡 */
    bottom: 96px;
    max-width: calc(100vw - 16px);
    overflow-x: auto;
  }
  .rs-btn {
    padding: 6px 12px;
    font-size: 11px;
    gap: 4px;
  }
  .rs-dot {
    width: 8px;
    height: 8px;
  }
}
.map-stats-bar {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 900;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  font-size: 0.78rem;
  color: var(--muted, #999);
}


/* ==========================================
   移动端 (≤768px)
   ========================================== */
.mobile-tab-bar {
  display: none;
}

/* ── 跨区域确认弹窗 ── */
.region-dialog-body p {
  margin: 0 0 12px;
  font-size: 0.9rem;
  color: var(--ink, #1a1a1a);
  line-height: 1.6;
}

.region-reason-input {
  margin-top: 8px;
}

.region-reason-input label {
  display: block;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin-bottom: 6px;
}

@media (max-width: 768px) {
  .trip-full-page {
    height: calc(100vh - 56px);  /* 移动端导航栏高度 */
    flex-direction: column;
  }

  .map-search-wrapper {
    left: 16px !important;  /* 移动端不跟随侧边栏偏移 */
  }

  .map-sidebar {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    top: auto;
    width: 100% !important;
    height: 60px;
    flex-direction: row;
    border-right: none;
    border-top: 1px solid oklch(0 0 0 / 0.1);
    border-radius: 16px 16px 0 0;
    transition: height 0.3s cubic-bezier(0.25, 0.1, 0.25, 1);
    box-shadow: 0 -4px 20px oklch(0.15 0.02 25 / 0.12);
  }

  .map-sidebar.sidebar--mobile-open {
    height: 55vh;
  }

  .sidebar-collapsed {
    width: 100%;
    flex-direction: row;
    justify-content: center;
    align-items: center;
    padding: 0 16px;
    gap: 0;
  }

  .pin-btn.sidebar-open {
    width: 100%;
    flex-direction: row;
    justify-content: center;
    gap: 8px;
  }

  .sidebar-header { margin-bottom: 12px; padding: 13px; }
  .LYH_foldPanel .el-icon { transform: rotate(-90deg); }
  .sidebar--expanded .sidebar-collapsed {
    display: flex;
  }

  .sidebar-expanded {
    display: none !important;
  }

  .sidebar--mobile-open .sidebar-expanded {
    display: flex !important;
    /* 地图入口只切换 mobile-open。手柄整行在上，内容在下，不依赖桌面悬停。 */
    flex-direction: column;
  }

  .sidebar--mobile-open .sidebar-collapsed {
    display: none;
  }

  /* ── 移动端手柄（面板顶部横杠）：可拖拽调节高度 ── */
  .map-sidebar.sidebar--dragging {
    transition: none; /* 拖拽跟手，不做高度过渡 */
  }

  .mobile-panel-close {
    display: flex;
    justify-content: center;
    align-items: center;
    width: 100%;
    flex-shrink: 0;
    padding: 8px 0 4px;
    margin: -8px 0 4px;
    border: none;
    background: transparent;
    cursor: pointer;
    touch-action: none; /* 手柄上的触摸交给 JS 拖拽处理 */
  }

  .mobile-panel-close__bar {
    width: 40px;
    height: 4px;
    border-radius: 999px;
    background: oklch(0 0 0 / 0.18);
  }

  .map-main {
    height: 100%;
  }

  .map-stats-bar {
    bottom: 60px;
  }

  .mobile-tab-bar {
    display: none;
  }

  /* ── 移动端步骤指示器 ── */
  .step-indicator {
    padding: 8px 2px;
    gap: 0;
  }

  .step-dot {
    width: 22px;
    height: 22px;
    font-size: 10px;
  }

  .step-label {
    font-size: 0.6rem;
  }

  .step-line {
    width: 16px;
    margin: 0 1px 14px;
  }

  /* ── 移动端流式叙述 ── */
  .stream-narration {
    max-height: 100px;
    padding: 10px 12px;
  }

  .stream-narration p {
    font-size: 0.78rem;
    max-height: 76px;
  }

  /* ── 移动端生成中页面 ── */
  .plan-generating {
    padding: 20px 16px;
  }

  .plan-generating__icon {
    width: 56px;
    height: 56px;
    margin-bottom: 12px;
  }

  .plan-generating__title {
    font-size: 0.85rem;
  }

  .plan-generating__hint {
    font-size: 0.72rem;
  }

  /* ── 移动端偏好/人数选择卡片缩小（数值取自 --compact 变体） ── */
  .crowd-number-grid {
    gap: 6px;
  }

  .crowd-number-btn {
    min-width: 40px;
    padding: 6px 6px;
    border-width: 1px;
    border-radius: 8px;
    font-size: 0.78rem;
  }

  .pref-grid {
    gap: 6px;
  }

  .pref-card {
    padding: 8px 4px;
    border-width: 1px;
    border-radius: 8px;
  }

  .pref-label {
    font-size: 0.78rem;
  }
}
@media (max-width: 1140px) {
  /* ── 窄面板中进度单独占一行，收起按钮始终靠右 ── */
  .sidebar-result .result-header {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 7px 10px;
  }
  .result-header .back-btn { justify-self: start; }
  .result-header .LYH_foldPanel { grid-row: 1; grid-column: 3; }
  .result-header .atlas-result-actions { display: contents; }
  .result-header .atlas-redo { grid-column: 2; grid-row: 1; }
  .result-header .atlas-run-status {
    grid-column: 1 / -1;
    justify-self: start;
    min-width: 0;
    white-space: normal;
  }
  .result-header__status {
    font-size: 0.75rem;
  }

  .result-header .back-btn { padding-inline: 7px; white-space: nowrap; }
  .sidebar-result .result-header { column-gap: 6px; }
}
@media (min-width: 769px) and (max-width: 930px) {
  .map-sidebar .sidebar-expanded { padding-inline: 12px; }
  .sidebar-form .crowd-number-grid { gap: 3px; }
}
</style>

<style src="../../assets/styles/route-atlas.css"></style>
