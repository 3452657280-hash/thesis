<template>
  <div>
    <div class="page-card status-card" v-loading="infoLoading">
      <div class="status-head">
        <h3 class="page-title">问答算法模块</h3>
        <el-tag :type="healthTag.type" effect="light" class="health">{{ healthTag.label }}</el-tag>
        <div class="spacer" />
        <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
        <el-button type="primary" :icon="RefreshRight" :loading="rebuilding" @click="rebuild">重建索引并重新训练</el-button>
      </div>
      <div v-if="info" class="kpis">
        <div v-for="k in kpis" :key="k.label" class="kpi">
          <div class="kpi-value" :title="String(k.title || k.value)">{{ k.value }}</div>
          <div class="kpi-label">{{ k.label }}</div>
        </div>
      </div>
      <el-empty v-else-if="!infoLoading" description="算法服务未启动或无法连接" :image-size="70" />
    </div>

    <div class="page-card">
      <el-tabs v-model="tab">
        <el-tab-pane label="问答调试" name="debug">
          <div class="debug-form">
            <el-input
              v-model="debug.question"
              type="textarea"
              :autosize="{ minRows: 2, maxRows: 4 }"
              maxlength="500"
              show-word-limit
              placeholder="输入一个问题，查看分词、分类概率、检索得分和最终答复"
            />
            <div class="debug-actions">
              <el-select v-model="debug.category" clearable placeholder="由分类器判断" style="width: 150px">
                <el-option v-for="c in CATEGORIES" :key="c.code" :label="`指定：${c.name}`" :value="c.code" />
              </el-select>
              <el-button type="primary" :icon="Cpu" :loading="debug.loading" :disabled="!debug.question.trim()" @click="runDebug">分析</el-button>
            </div>
          </div>
          <el-row v-if="debug.result" :gutter="20" class="debug-result">
            <el-col :xs="24" :lg="12">
              <div class="sub-title">算法过程</div>
              <QaResultPanel :result="debug.result" />
            </el-col>
            <el-col :xs="24" :lg="12">
              <div class="sub-title">
                最终答复
                <el-tag size="small" :type="ANSWER_STATUS[debug.result.status]?.type" effect="light">{{ ANSWER_STATUS[debug.result.status]?.label }}</el-tag>
              </div>
              <div class="markdown-body answer-box" v-html="renderMarkdown(debug.result.answer?.markdown)" />
            </el-col>
          </el-row>
        </el-tab-pane>

        <el-tab-pane label="模型参数" name="model">
          <template v-if="info">
            <div class="sub-title">各类别的训练情况（朴素贝叶斯）</div>
            <el-table :data="info.categories" border size="small">
              <el-table-column prop="name" label="类别" width="90" />
              <el-table-column prop="desc" label="覆盖范围" min-width="220" />
              <el-table-column prop="scope_size" label="类内条文数" width="100" align="right" />
              <el-table-column prop="train_samples" label="训练样本数" width="100" align="right" />
              <el-table-column label="先验概率" width="90" align="right">
                <template #default="{ row }">{{ Number(row.prior).toFixed(3) }}</template>
              </el-table-column>
              <el-table-column label="区分度最高的词（按 P(词|类) 相对其他类的比值）" min-width="300">
                <template #default="{ row }">
                  <el-tag v-for="w in row.top_words" :key="w" size="small" effect="plain" class="word">{{ w }}</el-tag>
                </template>
              </el-table-column>
            </el-table>
            <div class="sub-title">当前参数</div>
            <el-descriptions :column="3" border size="small">
              <el-descriptions-item v-for="p in params" :key="p.key" :label="p.label">{{ p.value }}</el-descriptions-item>
            </el-descriptions>
          </template>
        </el-tab-pane>

        <el-tab-pane label="评估报告" name="eval">
          <el-empty v-if="!evalReport" description="暂无评估结果，请先在算法服务目录运行 eval/final_report.py" :image-size="70" />
          <template v-else>
            <p class="eval-meta">
              测试集 {{ evalReport.n }} 题（五类各 8 题），评估时间 {{ evalReport.time }}。Top-k 命中率指前 k 条检索结果中至少有一条是标注的相关条文；
              条号引用正确率指系统实际引用（相似度不低于阈值）的条文中至少有一条是标注的相关条文；引用精确率指实际引用的条文中正确条文所占比例。
            </p>
            <div class="sub-title">与对照方法比较</div>
            <el-table :data="methodRows" border size="small" :row-class-name="({ row }) => (row.key === 'nb_tfidf' ? 'ours' : '')">
              <el-table-column prop="name" label="方法" min-width="220" />
              <el-table-column label="分类准确率" width="96" align="right">
                <template #default="{ row }">{{ row.acc === null || row.acc === undefined ? '—' : pct(row.acc) }}</template>
              </el-table-column>
              <el-table-column v-for="c in metricCols" :key="c.key" :label="c.label" :width="c.width" align="right">
                <template #default="{ row }">{{ pct(row[c.key]) }}</template>
              </el-table-column>
              <el-table-column label="平均耗时" width="96" align="right">
                <template #default="{ row }">{{ Number(row.ms_avg).toFixed(3) }} ms</template>
              </el-table-column>
            </el-table>

            <div class="sub-title">消融实验（去掉某一环节后的变化）</div>
            <el-table :data="ablationRows" border size="small">
              <el-table-column prop="name" label="设置" min-width="220" />
              <el-table-column label="分类准确率" width="96" align="right">
                <template #default="{ row }">{{ row.acc === null || row.acc === undefined ? '—' : pct(row.acc) }}</template>
              </el-table-column>
              <el-table-column v-for="c in metricCols.slice(0, 4)" :key="c.key" :label="c.label" :width="c.width" align="right">
                <template #default="{ row }">{{ pct(row[c.key]) }}</template>
              </el-table-column>
            </el-table>

            <el-row :gutter="20">
              <el-col :xs="24" :lg="12">
                <div class="sub-title">分类混淆矩阵（行：标注类别，列：预测类别）</div>
                <table class="confusion">
                  <thead>
                    <tr>
                      <th />
                      <th v-for="c in CATEGORIES" :key="c.code">{{ c.name }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="r in CATEGORIES" :key="r.code">
                      <th>{{ r.name }}</th>
                      <td v-for="c in CATEGORIES" :key="c.code" :style="cellStyle(confusion[r.code]?.[c.code])">
                        {{ confusion[r.code]?.[c.code] ?? 0 }}
                      </td>
                    </tr>
                  </tbody>
                </table>
                <p class="eval-meta">
                  分类准确率 {{ pct(evalReport.classification?.accuracy) }}；非法律问题 {{ evalReport.nonlegal?.n }} 题，拒答
                  {{ evalReport.nonlegal?.rejected }} 题；系统引用的 {{ evalReport.citation_exact?.total }} 条条文与条文库原文逐字一致
                  {{ evalReport.citation_exact?.exact }} 条。
                </p>
              </el-col>
              <el-col :xs="24" :lg="12">
                <div class="sub-title">与通用大模型直接回答对比</div>
                <el-table :data="llmRows" border size="small">
                  <el-table-column prop="name" label="方式" min-width="120" />
                  <el-table-column label="条号引用正确率" width="120" align="right">
                    <template #default="{ row }">{{ pct(row.cite_ok) }}</template>
                  </el-table-column>
                  <el-table-column label="逐题评判正确" width="104" align="right">
                    <template #default="{ row }">{{ row.human_correct === null || row.human_correct === undefined ? '—' : pct(row.human_correct) }}</template>
                  </el-table-column>
                  <el-table-column label="库外引用" width="96" align="right">
                    <template #default="{ row }">{{ row.external }}</template>
                  </el-table-column>
                  <el-table-column label="平均耗时" width="96" align="right">
                    <template #default="{ row }">{{ row.ms_avg < 1 ? `${Number(row.ms_avg).toFixed(2)} ms` : formatMs(Math.round(row.ms_avg)) }}</template>
                  </el-table-column>
                </el-table>
                <p class="eval-meta">
                  大模型数据来自 2026 年 11 月对同一测试集的测试记录，正确与否按统一标准逐题评判（所引条文真实存在、转述与原文相符且与问题相关，任一处不符或未引条文即记为不正确）；“库外引用”指引用了六部法律以外的法规条文，无法用本系统的条文库核对。
                  本文方法耗时为算法模块内部耗时：平均 {{ Number(evalReport.timing?.avg_ms).toFixed(3) }} ms，最大 {{ Number(evalReport.timing?.max_ms).toFixed(3) }} ms。
                </p>
              </el-col>
            </el-row>
          </template>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, RefreshRight, Cpu } from '@element-plus/icons-vue'
import QaResultPanel from '@/components/QaResultPanel.vue'
import { getQaHealth, getQaInfo, debugQa, getQaEval, rebuildQa } from '@/api/admin'
import { CATEGORIES, ANSWER_STATUS, pct, formatMs, renderMarkdown } from '@/utils'

const tab = ref('debug')
const health = ref(null)
const info = ref(null)
const evalReport = ref(null)
const infoLoading = ref(false)
const rebuilding = ref(false)
const debug = reactive({ question: '公司拖欠工资三个月了，我该怎么办？', category: '', loading: false, result: null })

const healthTag = computed(() => {
  if (!health.value && infoLoading.value) return { type: 'info', label: '检查中' }
  return health.value?.status === 'UP' ? { type: 'success', label: '运行中' } : { type: 'danger', label: '未连接' }
})

const kpis = computed(() => {
  const i = info.value || {}
  return [
    { label: '条文数', value: i.corpus_size ?? '-' },
    { label: '法律数', value: i.laws?.length ?? '-' },
    { label: '词表大小', value: i.vocab_size ?? '-' },
    { label: '训练问题', value: i.train_questions ?? '-' },
    { label: '术语 / 同义词 / 停用词', value: `${i.legal_terms ?? '-'}/${i.synonyms ?? '-'}/${i.stopwords ?? '-'}` },
    { label: '建模耗时', value: i.build_ms !== undefined ? `${Math.round(i.build_ms)} ms` : '-' },
    { label: '最近建模', value: i.updated_at ? i.updated_at.slice(5, 16) : '-', title: i.updated_at }
  ]
})

const PARAM_LABELS = {
  alpha: '拉普拉斯平滑系数 α',
  prior: '先验概率',
  article_samples: '每类条文样本数',
  question_weight: '问题样本权重',
  top_k: '返回条文数 k',
  threshold: '相似度阈值',
  low_confidence: '低置信度阈值',
  idf_scope: 'IDF 统计范围',
  sublinear_tf: '亚线性词频',
  doc_title: '拼接章节标题',
  pivot_slope: '枢轴归一化斜率 s',
  search_mode: '搜索引擎模式子词',
  subword_min_freq: '子词最低词频',
  lowfreq_split: '低频短语拆分词频上限'
}
const VALUE_TEXT = {
  empirical: '按样本比例',
  uniform: '均匀',
  class: '类内',
  global: '全部条文',
  max: '过采样到最大类',
  true: '是',
  false: '否'
}
const params = computed(() =>
  Object.entries(PARAM_LABELS)
    .filter(([k]) => info.value?.config && k in info.value.config)
    .map(([key, label]) => {
      const v = info.value.config[key]
      return { key, label, value: VALUE_TEXT[String(v)] ?? String(v) }
    })
)

const metricCols = [
  { key: 'top1', label: 'Top-1', width: 76 },
  { key: 'top3', label: 'Top-3', width: 76 },
  { key: 'top5', label: 'Top-5', width: 76 },
  { key: 'cite_ok', label: '条号引用正确率', width: 120 },
  { key: 'cite_precision', label: '引用精确率', width: 96 }
]

const methodRows = computed(() => Object.entries(evalReport.value?.methods || {}).map(([key, v]) => ({ key, ...v })))
// 评估报告里个别设置名是开发时的叫法，页面上换成论文中的说法
const ABLATION_NAMES = { '分类器每类只抽120条条文（v2做法）': '上一版本抽样（每类120条条文、问题×2）' }
const ablationRows = computed(() =>
  Object.entries(evalReport.value?.ablation || {}).map(([name, v]) => ({ ...v, name: ABLATION_NAMES[name] || name }))
)
const confusion = computed(() => evalReport.value?.classification?.confusion || {})
const llmRows = computed(() => {
  const r = evalReport.value
  if (!r) return []
  const ours = r.methods?.nb_tfidf || {}
  const rows = [{ name: '本文方法', cite_ok: ours.cite_ok, human_correct: null, external: '0 条', ms_avg: r.timing?.avg_ms }]
  if (r.llm_direct) {
    rows.push({ name: '大模型直接回答', ...r.llm_direct, external: `${r.llm_direct.external_citations} 条 / ${r.llm_direct.external_questions} 题` })
  }
  if (r.llm_with_kb) {
    rows.push({ name: '大模型 + 知识库', ...r.llm_with_kb, external: `${r.llm_with_kb.external_citations} 条 / ${r.llm_with_kb.external_questions} 题` })
  }
  return rows
})

// 混淆矩阵按数量深浅着色（单一色相，数量越大越深）
const RAMP = ['#ffffff', '#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']
function cellStyle(v) {
  const n = Number(v) || 0
  const max = Math.max(1, ...Object.values(confusion.value).flatMap((row) => Object.values(row).map(Number)))
  const idx = n === 0 ? 0 : Math.max(1, Math.round((n / max) * (RAMP.length - 1)))
  return { background: RAMP[idx], color: idx >= 4 ? '#fff' : '#303133' }
}

async function loadAll() {
  infoLoading.value = true
  try {
    const [h, i, e] = await Promise.allSettled([getQaHealth(), getQaInfo(), getQaEval()])
    health.value = h.status === 'fulfilled' ? h.value : null
    info.value = i.status === 'fulfilled' ? i.value : null
    evalReport.value = e.status === 'fulfilled' ? e.value : null
  } finally {
    infoLoading.value = false
  }
}

async function runDebug() {
  debug.loading = true
  try {
    debug.result = await debugQa({ question: debug.question.trim(), category: debug.category || null })
  } finally {
    debug.loading = false
  }
}

function rebuild() {
  ElMessageBox.confirm('将用法条库中的全部条文重新建立 TF-IDF 索引并重新训练分类器，期间问答服务短暂占用，确定继续吗？', '重建索引', { type: 'warning' })
    .then(async () => {
      rebuilding.value = true
      try {
        const r = await rebuildQa()
        ElMessage.success(`重建完成：${r.corpus_size} 条条文，词表 ${r.vocab_size} 个词，用时 ${Math.round(r.rebuild_ms)} ms`)
        loadAll()
      } finally {
        rebuilding.value = false
      }
    })
    .catch(() => {})
}

onMounted(loadAll)
</script>

<style scoped>
.status-card {
  margin-bottom: 16px;
}
.status-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.status-head .page-title {
  margin: 0;
}
.spacer {
  flex: 1;
}
.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
}
.kpi {
  background: #f7f9fb;
  border-radius: 6px;
  padding: 12px 14px;
}
.kpi-value {
  font-size: 18px;
  font-weight: 600;
  color: #303133;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.kpi-label {
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}
.debug-form {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.debug-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.debug-actions .el-button {
  margin-left: 0;
}
.debug-result {
  margin-top: 8px;
}
.sub-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: var(--law-blue);
  margin: 18px 0 10px;
}
.answer-box {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 10px 14px;
  font-size: 14px;
  max-height: 640px;
  overflow: auto;
}
.word {
  margin: 2px 4px 2px 0;
}
.eval-meta {
  font-size: 13px;
  color: #606266;
  line-height: 1.7;
  margin: 6px 0 0;
}
:deep(.el-table .ours) {
  --el-table-tr-bg-color: #eef3f8;
  font-weight: 600;
}
.confusion {
  border-collapse: collapse;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.confusion th,
.confusion td {
  border: 1px solid #ebeef5;
  padding: 8px 12px;
  text-align: center;
  min-width: 64px;
}
.confusion thead th,
.confusion tbody th {
  background: #fafafa;
  font-weight: 500;
  color: #606266;
}
</style>
