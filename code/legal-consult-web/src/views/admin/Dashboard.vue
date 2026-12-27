<template>
  <div v-loading="loading">
    <el-row :gutter="16">
      <el-col v-for="c in cards" :key="c.label" :xs="12" :sm="8" :lg="4">
        <div class="stat-card">
          <div class="stat-icon" :style="{ background: c.color }">
            <el-icon :size="24"><component :is="c.icon" /></el-icon>
          </div>
          <div>
            <div class="stat-value">{{ c.value }}</div>
            <div class="stat-label">{{ c.label }}</div>
          </div>
        </div>
      </el-col>
    </el-row>
    <el-row :gutter="16">
      <el-col :xs="24" :lg="14">
        <div class="page-card chart-card">
          <h3 class="page-title">近14天提问趋势</h3>
          <div ref="lineRef" class="chart" />
        </div>
      </el-col>
      <el-col :xs="24" :lg="10">
        <div class="page-card chart-card">
          <h3 class="page-title">问题类别分布</h3>
          <div ref="catRef" class="chart" />
        </div>
      </el-col>
    </el-row>
    <el-row :gutter="16" class="equal">
      <el-col :xs="24" :lg="10">
        <div class="page-card chart-card">
          <h3 class="page-title">答复状态</h3>
          <p class="card-sub">系统共答复 {{ statusTotal }} 次。依据不足指检索到的条文相似度都低于阈值；超出解答范围指问题中没有五类纠纷的法律用语（非法律问题或不属于五类）。</p>
          <div class="meter-list">
            <div v-for="row in statusRows" :key="row.key" class="meter-row">
              <span class="meter-name">
                <el-icon :style="{ color: row.color }"><component :is="row.icon" /></el-icon>
                {{ row.label }}
              </span>
              <div class="meter-track">
                <div class="meter-fill" :style="{ width: row.width, background: row.color }" />
              </div>
              <span class="meter-value">{{ row.count }}<span class="meter-pct">{{ row.pct }}</span></span>
            </div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :lg="14">
        <div class="page-card chart-card">
          <h3 class="page-title">回答评分分布</h3>
          <div v-show="scoreTotal > 0" ref="barRef" class="chart short" />
          <el-empty
            v-if="!loading && scoreTotal === 0"
            :image-size="72"
            description="暂无评分。用户在咨询页给系统答复打分后，在这里按星级统计。"
          />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts'
import { getStats } from '@/api/admin'
import { formatMs } from '@/utils'

const BLUE = '#1f4e79'
const INK = '#303133'
const INK_2 = '#606266'
const GRID = '#ebeef5'
const AXIS = '#c0c4cc'

const loading = ref(false)
const stats = ref({})
const scoreTotal = computed(() =>
  (stats.value.scoreDistribution || []).reduce((n, d) => n + (Number(d.count) || 0), 0)
)
const lineRef = ref()
const barRef = ref()
const catRef = ref()
let lineChart = null
let barChart = null
let catChart = null

const cards = computed(() => {
  const s = stats.value
  const avg = s.avgScore === null || s.avgScore === undefined ? '暂无' : Number(s.avgScore).toFixed(1)
  const algo = s.avgAlgoMs === null || s.avgAlgoMs === undefined ? '-' : `${Number(s.avgAlgoMs).toFixed(2)} ms`
  return [
    { label: '用户数', value: s.userCount ?? 0, icon: 'User', color: '#1f4e79' },
    { label: '律师数', value: s.lawyerCount ?? 0, icon: 'Avatar', color: '#2c7be5' },
    { label: '提问数', value: s.questionCount ?? 0, icon: 'QuestionFilled', color: '#00a2ae' },
    { label: '平均评分', value: avg, icon: 'StarFilled', color: '#e6a23c' },
    { label: '平均响应耗时', value: formatMs(s.avgResponseMs === null || s.avgResponseMs === undefined ? null : Math.round(s.avgResponseMs)), icon: 'Timer', color: '#62839f' },
    { label: '算法平均耗时', value: algo, icon: 'Cpu', color: '#4f9a6b' }
  ]
})

const STATUS_META = {
  ok: { label: '已给出依据', color: '#0aac23', icon: 'CircleCheckFilled' },
  insufficient: { label: '依据不足', color: '#e6a23c', icon: 'WarningFilled' },
  rejected: { label: '超出解答范围', color: '#909399', icon: 'RemoveFilled' }
}
const statusTotal = computed(() => Object.values(stats.value.statusDistribution || {}).reduce((a, b) => a + (Number(b) || 0), 0))
const statusRows = computed(() => {
  const d = stats.value.statusDistribution || {}
  const total = statusTotal.value || 0
  return Object.entries(STATUS_META).map(([key, meta]) => {
    const count = Number(d[key]) || 0
    const share = total ? count / total : 0
    return { key, ...meta, count, pct: total ? `（${(share * 100).toFixed(1)}%）` : '', width: `${share * 100}%` }
  })
})

function last14Days(daily) {
  const map = new Map((daily || []).map((d) => [String(d.date).slice(0, 10), Number(d.count) || 0]))
  const dates = []
  const counts = []
  const pad = (n) => String(n).padStart(2, '0')
  for (let i = 13; i >= 0; i--) {
    const d = new Date()
    d.setDate(d.getDate() - i)
    const key = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
    dates.push(key.slice(5))
    counts.push(map.get(key) ?? 0)
  }
  return { dates, counts }
}

const axisBase = {
  axisLine: { lineStyle: { color: AXIS } },
  axisTick: { show: false },
  axisLabel: { color: INK_2 }
}
const valueAxis = { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: GRID } }, axisLabel: { color: INK_2 } }
const tooltip = { trigger: 'axis', axisPointer: { type: 'shadow' }, textStyle: { color: INK } }

function render() {
  const s = stats.value
  const { dates, counts } = last14Days(s.dailyQuestions)
  lineChart = lineChart || echarts.init(lineRef.value)
  lineChart.setOption({
    color: [BLUE],
    tooltip: { trigger: 'axis', axisPointer: { type: 'line' }, textStyle: { color: INK } },
    grid: { left: 40, right: 20, top: 24, bottom: 30 },
    xAxis: { type: 'category', data: dates, boundaryGap: false, ...axisBase },
    yAxis: valueAxis,
    series: [
      {
        name: '提问数',
        type: 'line',
        data: counts,
        symbolSize: 8,
        lineStyle: { width: 2 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(31,78,121,0.25)' },
            { offset: 1, color: 'rgba(31,78,121,0.02)' }
          ])
        }
      }
    ]
  })

  // 类别是坐标轴上的名字，柱子只表示数量，所以用同一种颜色
  const cats = s.categoryDistribution || []
  catChart = catChart || echarts.init(catRef.value)
  catChart.setOption({
    tooltip,
    grid: { left: 76, right: 44, top: 10, bottom: 24 },
    xAxis: { ...valueAxis },
    yAxis: { type: 'category', inverse: true, data: cats.map((c) => c.name), ...axisBase },
    series: [
      {
        name: '提问数',
        type: 'bar',
        barWidth: 14,
        data: cats.map((c) => Number(c.count) || 0),
        itemStyle: { color: BLUE, borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: 'right', color: INK }
      }
    ]
  })

  if (!scoreTotal.value) {
    barChart?.clear()
    return
  }
  const dist = new Map((s.scoreDistribution || []).map((d) => [Number(d.score), Number(d.count) || 0]))
  barChart = barChart || echarts.init(barRef.value)
  barChart.setOption({
    tooltip,
    grid: { left: 40, right: 20, top: 24, bottom: 30 },
    xAxis: { type: 'category', data: ['1星', '2星', '3星', '4星', '5星'], ...axisBase },
    yAxis: valueAxis,
    series: [
      {
        name: '评价数',
        type: 'bar',
        barWidth: 18,
        data: [1, 2, 3, 4, 5].map((k) => dist.get(k) ?? 0),
        itemStyle: { color: BLUE, borderRadius: [4, 4, 0, 0] },
        label: { show: true, position: 'top', color: INK }
      }
    ]
  })
}

function resize() {
  lineChart?.resize()
  barChart?.resize()
  catChart?.resize()
}

async function load() {
  loading.value = true
  try {
    stats.value = (await getStats()) || {}
  } catch {
    stats.value = {}
  } finally {
    loading.value = false
    await nextTick()
    render()
  }
}

onMounted(() => {
  load()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  lineChart?.dispose()
  barChart?.dispose()
  catChart?.dispose()
})
</script>

<style scoped>
.stat-card {
  display: flex;
  align-items: center;
  gap: 14px;
  background: #fff;
  border-radius: 8px;
  padding: 18px 16px;
  margin-bottom: 16px;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.06);
}
.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  color: #303133;
}
.stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 2px;
}
.chart-card {
  margin-bottom: 16px;
}
.equal > .el-col {
  display: flex;
}
.equal .chart-card {
  flex: 1;
}
.chart {
  height: 300px;
}
.chart.short {
  height: 230px;
}
.card-sub {
  margin: -6px 0 14px;
  font-size: 13px;
  color: #909399;
  line-height: 1.6;
}
.meter-list {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 6px 0 10px;
}
.meter-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.meter-name {
  width: 104px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: #303133;
}
.meter-track {
  flex: 1;
  height: 10px;
  border-radius: 5px;
  background: #f0f2f5;
  overflow: hidden;
}
.meter-fill {
  height: 100%;
  border-radius: 5px;
}
.meter-value {
  width: 96px;
  text-align: right;
  font-size: 14px;
  color: #303133;
  font-variant-numeric: tabular-nums;
}
.meter-pct {
  color: #909399;
  font-size: 12px;
}
</style>
