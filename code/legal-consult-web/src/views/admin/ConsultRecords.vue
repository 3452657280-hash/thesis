<template>
  <div class="page-card">
    <h3 class="page-title">咨询记录</h3>
    <div class="toolbar">
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <el-table :data="records" v-loading="loading" border stripe>
      <el-table-column type="index" label="#" width="50" :index="(i) => (query.page - 1) * query.size + i + 1" />
      <el-table-column label="用户" width="80" show-overflow-tooltip>
        <template #default="{ row }">{{ row.username || row.nickname || '-' }}</template>
      </el-table-column>
      <el-table-column label="问题" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ questionOf(row) }}</template>
      </el-table-column>
      <el-table-column label="分类结果" width="140">
        <template #default="{ row }">
          <span v-if="row.category">{{ CATEGORY_NAME[row.category] }} <span class="muted">{{ pct(row.confidence) }}</span></span>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column label="答复状态" width="124" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.status" size="small" :type="ANSWER_STATUS[row.status]?.type" effect="light">{{ ANSWER_STATUS[row.status]?.label }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="引用条文" min-width="130" show-overflow-tooltip>
        <template #default="{ row }">
          <span :class="{ muted: !row.citations }">{{ row.citations ? row.citations.split(';').join('、') : '未引用' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="耗时（端到端/算法）" width="164" align="center">
        <template #default="{ row }">
          {{ formatMs(row.responseMs) }} / {{ row.algoMs === null || row.algoMs === undefined ? '-' : `${Number(row.algoMs).toFixed(2)} ms` }}
        </template>
      </el-table-column>
      <el-table-column label="评分" width="120" align="center">
        <template #default="{ row }">
          <el-rate v-if="row.score" :model-value="Number(row.score)" disabled size="small" />
          <span v-else class="muted">未评价</span>
        </template>
      </el-table-column>
      <el-table-column label="时间" width="110">
        <template #default="{ row }"><span :title="formatTime(row.createTime)">{{ formatTime(row.createTime).slice(5, 16) }}</span></template>
      </el-table-column>
      <el-table-column label="操作" width="70" align="center" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="view(row)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div class="pager">
      <el-pagination
        v-model:current-page="query.page"
        v-model:page-size="query.size"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next, jumper"
        background
        @current-change="load"
        @size-change="search"
      />
    </div>

    <el-drawer v-model="visible" title="问答详情" size="600px">
      <template v-if="current">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="用户">{{ current.username || current.nickname || '-' }}</el-descriptions-item>
          <el-descriptions-item label="时间">{{ formatTime(current.createTime) }}</el-descriptions-item>
          <el-descriptions-item label="分类结果">
            {{ current.category ? `${CATEGORY_NAME[current.category]}（${pct(current.confidence)}）` : '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="答复状态">{{ ANSWER_STATUS[current.status]?.label || '—' }}</el-descriptions-item>
          <el-descriptions-item label="端到端耗时">{{ formatMs(current.responseMs) }}</el-descriptions-item>
          <el-descriptions-item label="算法耗时">{{ current.algoMs === null || current.algoMs === undefined ? '-' : `${Number(current.algoMs).toFixed(3)} ms` }}</el-descriptions-item>
          <el-descriptions-item label="评分" :span="2">{{ current.score ? `${current.score} 星` : '未评价' }}</el-descriptions-item>
          <el-descriptions-item v-if="current.comment" label="评论" :span="2">{{ current.comment }}</el-descriptions-item>
        </el-descriptions>
        <div class="sec-title">用户问题</div>
        <div class="q-box">{{ questionOf(current) }}</div>
        <div class="sec-title">系统答复</div>
        <div class="a-box markdown-body" v-html="renderMarkdown(fullAnswerOf(current))" />
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { listConsults } from '@/api/admin'
import { pageRecords, formatTime, formatMs, renderMarkdown, pct, CATEGORY_NAME, ANSWER_STATUS } from '@/utils'

const query = reactive({ page: 1, size: 10 })
const records = ref([])
const total = ref(0)
const loading = ref(false)
const visible = ref(false)
const current = ref(null)

const questionOf = (r) => r.question || r.questionContent || r.userContent || ''
const fullAnswerOf = (r) => r.answer || r.answerContent || r.content || r.answerSummary || ''

async function load() {
  loading.value = true
  try {
    const res = pageRecords(await listConsults(query))
    records.value = res.records
    total.value = res.total
  } finally {
    loading.value = false
  }
}

function search() {
  query.page = 1
  load()
}

function view(row) {
  current.value = row
  visible.value = true
}

onMounted(load)
</script>

<style scoped>
.muted {
  color: #c0c4cc;
  font-size: 13px;
}
.sec-title {
  font-weight: 600;
  color: var(--law-blue);
  margin: 18px 0 8px;
}
.q-box {
  background: #f7f9fb;
  border-left: 4px solid var(--law-blue);
  padding: 10px 14px;
  white-space: pre-wrap;
  line-height: 1.7;
}
.a-box {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 10px 14px;
}
</style>
