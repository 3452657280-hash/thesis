<template>
  <div v-if="result" class="qa-panel">
    <!-- 第一步：预处理 -->
    <section class="step">
      <div class="step-title">
        <span class="no">1</span>分词、去停用词与同义词扩展
        <span class="ms">{{ ms('preprocess') }}</span>
      </div>
      <div class="tags">
        <el-tag v-for="w in result.tokens" :key="'t-' + w" size="small" effect="plain">{{ w }}</el-tag>
        <el-tag v-for="w in result.expanded" :key="'e-' + w" size="small" type="success" effect="light">+{{ w }}</el-tag>
        <span v-if="!result.tokens?.length && !result.expanded?.length" class="muted">没有切分出有效词语</span>
      </div>
      <div v-if="hitText" class="note">口语说法换成条文用语：{{ hitText }}</div>
    </section>

    <!-- 第二步：分类 -->
    <section class="step">
      <div class="step-title">
        <span class="no">2</span>朴素贝叶斯分类（各类别后验概率）
        <span class="ms">{{ ms('classify') }}</span>
      </div>
      <div
        v-for="p in result.probabilities"
        :key="p.category"
        class="prob-row"
        :class="{ active: p.category === result.category && result.status !== 'rejected' }"
      >
        <span class="pname">{{ p.name }}</span>
        <div class="bar">
          <div class="fill" :style="{ width: barWidth(p.p), background: CATEGORY_COLOR[p.category] }" />
        </div>
        <span class="pval">{{ pct(p.p) }}</span>
      </div>
      <div class="note">
        问题中有 {{ result.known_terms }} 个词出现在条文库词表中
        <template v-if="result.forced_category">；已按用户选择的“{{ result.category_name }}”类检索</template>
        <template v-else-if="result.low_confidence">；最高概率低于 60%，提示用户确认类别</template>
      </div>
    </section>

    <!-- 第三步：检索 -->
    <section class="step">
      <div class="step-title">
        <span class="no">3</span>
        <template v-if="result.status === 'rejected'">领域判断</template>
        <template v-else>类内 TF-IDF 检索（“{{ result.category_name }}”类 {{ result.scope_size }} 条，阈值 {{ result.threshold }}）</template>
        <span class="ms">{{ ms('retrieve') }}</span>
      </div>
      <div v-if="result.status === 'rejected'" class="note">
        问题中没有五类纠纷的法律术语或口语说法，判为超出解答范围（非法律问题或不属于五类），不进入检索，也不引用任何条文。
      </div>
      <template v-else>
        <div v-if="queryText" class="note">查询向量（TF-IDF 权重）：{{ queryText }}</div>
        <div v-for="a in ranked" :key="a.id" class="hit">
          <div class="hit-head">
            <span class="hit-name">{{ a.law_short }}{{ a.article_no }}</span>
            <div class="bar small">
              <div class="fill" :style="{ width: barWidth(a.score / maxScore), background: 'var(--law-blue)' }" />
            </div>
            <span class="pval">{{ a.score.toFixed(3) }}</span>
          </div>
          <div class="contrib">
            <span class="muted">贡献最大的词：</span>
            <span v-for="[t, v] in a.contrib" :key="t" class="c-item">{{ t }} <b>{{ v.toFixed(3) }}</b></span>
          </div>
        </div>
        <div v-if="result.status === 'insufficient'" class="note warn">
          最高余弦相似度 {{ Number(result.best_score).toFixed(3) }} 低于阈值 {{ result.threshold }}，判为依据不足，不引用条文。
        </div>
      </template>
    </section>

    <div class="timing">
      算法模块耗时 {{ ms('total') }}（预处理 {{ ms('preprocess') }} / 分类 {{ ms('classify') }} / 检索 {{ ms('retrieve') }} / 组装 {{ ms('assemble') }}）
      <template v-if="result.polished">；答复已经大模型润色并通过引用校验</template>
      <template v-else-if="result.polish_error">；润色未通过校验（{{ result.polish_error }}），已使用模板答复</template>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { CATEGORY_COLOR, pct } from '@/utils'

const props = defineProps({ result: { type: Object, default: null } })

const ranked = computed(() => [...(props.result?.articles || [])].sort((a, b) => b.score - a.score))
const maxScore = computed(() => Math.max(0.0001, ...ranked.value.map((a) => a.score)))

const hitText = computed(() => {
  const hits = props.result?.synonym_hits || {}
  return Object.entries(hits)
    .map(([k, v]) => {
      // 低频短语拆分的命中记作“被车撞(撞)”，显示为“被车撞”中的“撞”
      const m = /^(.+)\((.+)\)$/.exec(k)
      return `${m ? `“${m[1]}”中的“${m[2]}”` : `“${k}”`}→${v.join('、')}`
    })
    .join('；')
})

const queryText = computed(() =>
  (props.result?.query_vector || [])
    .slice(0, 10)
    .map(([t, w]) => `${t} ${Number(w).toFixed(2)}`)
    .join('，')
)

function ms(key) {
  const v = props.result?.timings_ms?.[key]
  return v === undefined || v === null ? '-' : `${Number(v).toFixed(3)} ms`
}

function barWidth(p) {
  const v = Math.max(0, Math.min(1, Number(p) || 0))
  return `${Math.max(v * 100, v > 0 ? 1 : 0)}%`
}
</script>

<style scoped>
.qa-panel {
  font-size: 13px;
  color: #475669;
}
.step {
  padding: 8px 0 10px;
  border-bottom: 1px dashed #e4e7ed;
}
.step:last-of-type {
  border-bottom: none;
}
.step-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--law-blue);
  color: #fff;
  font-size: 12px;
}
.ms {
  margin-left: auto;
  font-weight: normal;
  color: #a8abb2;
  font-size: 12px;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.note {
  margin-top: 6px;
  line-height: 1.6;
  color: #606266;
}
.note.warn {
  color: #b88230;
}
.prob-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 4px 0;
}
.prob-row.active .pname {
  color: var(--law-blue);
  font-weight: 600;
}
.pname {
  width: 64px;
  flex-shrink: 0;
}
.bar {
  flex: 1;
  height: 10px;
  background: #f0f2f5;
  border-radius: 5px;
  overflow: hidden;
}
.bar.small {
  height: 8px;
}
.fill {
  height: 100%;
  border-radius: 5px;
}
.pval {
  width: 56px;
  text-align: right;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.hit {
  margin: 6px 0 8px;
}
.hit-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.hit-name {
  width: 190px;
  flex-shrink: 0;
  color: #303133;
}
.contrib {
  margin-top: 3px;
  padding-left: 2px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
}
.c-item b {
  font-weight: normal;
  color: #909399;
  font-variant-numeric: tabular-nums;
}
.muted {
  color: #a8abb2;
}
.timing {
  margin-top: 6px;
  color: #909399;
  font-size: 12px;
}
</style>
