<template>
  <div class="charts-wrapper">
    <el-empty v-if="!xAxisKey || !groupByKey" description="请选择 X 轴参数和分组维度" />
    <el-row v-else :gutter="16">
      <el-col
        v-for="metric in selectedMetrics"
        :key="metric"
        :xs="24"
        :sm="24"
        :md="12"
        :lg="12"
        class="chart-col"
      >
        <el-card shadow="hover">
          <v-chart class="chart" :option="getChartOption(metric)" autoresize />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import {
  GridComponent, TooltipComponent, LegendComponent,
  TitleComponent, DataZoomComponent,
} from 'echarts/components'
import VChart from 'vue-echarts'

use([
  CanvasRenderer, LineChart,
  GridComponent, TooltipComponent, LegendComponent, TitleComponent, DataZoomComponent,
])

const NULL_PLACEHOLDER = '__null__'

const props = defineProps({
  data:            { type: Array,  required: true },
  selectedMetrics: { type: Array,  required: true },
  xAxisKey:        { type: String, required: true },
  groupByKey:      { type: String, required: true },
})

function displayVal(v) {
  return v === NULL_PLACEHOLDER ? 'None' : String(v)
}

function getChartOption(metric) {
  // X 轴：去重后按数值/字符串升序排列
  const xValues = Array.from(new Set(props.data.map(d => d[props.xAxisKey]))).sort((a, b) => {
    if (typeof a === 'number' && typeof b === 'number') return a - b
    return String(a).localeCompare(String(b))
  })

  // 分组：null 统一映射为 NULL_PLACEHOLDER，排在最前
  const groups = Array.from(
    new Set(props.data.map(d => (d[props.groupByKey] === null ? NULL_PLACEHOLDER : d[props.groupByKey])))
  ).sort((a, b) => {
    if (a === NULL_PLACEHOLDER) return -1
    if (b === NULL_PLACEHOLDER) return 1
    return String(a).localeCompare(String(b))
  })

  const series = groups.map(group => {
    const groupData = props.data.filter(d => {
      const v = d[props.groupByKey] === null ? NULL_PLACEHOLDER : d[props.groupByKey]
      return v === group
    })
    const yValues = xValues.map(x => {
      const point = groupData.find(d => d[props.xAxisKey] === x)
      return (point && typeof point[metric] === 'number') ? point[metric] : null
    })
    return {
      name: displayVal(group),
      type: 'line',
      data: yValues,
      symbol: 'circle',
      symbolSize: 7,
      connectNulls: false,
    }
  })

  return {
    title: {
      text: metric,
      left: 'center',
      textStyle: { fontSize: 14 },
    },
    tooltip: {
      trigger: 'axis',
      formatter(params) {
        const xVal = params[0]?.axisValue
        let html = `<b>${props.xAxisKey}: ${xVal}</b><br/>`
        params.forEach(p => {
          const v = p.value
          const fmt = v == null ? 'N/A' : (v >= 1000 ? v.toFixed(0) : v.toFixed(2))
          html += `${p.marker}${p.seriesName}: ${fmt}<br/>`
        })
        return html
      },
    },
    legend: { bottom: 0, type: 'scroll' },
    grid: { left: '3%', right: '4%', bottom: '18%', containLabel: true },
    xAxis: {
      type: 'category',
      data: xValues.map(String),
      name: props.xAxisKey,
      nameLocation: 'middle',
      nameGap: 30,
    },
    yAxis: { type: 'value', name: metric },
    series,
  }
}
</script>

<style scoped>
.charts-wrapper {
  margin-top: 8px;
}
.chart-col {
  margin-bottom: 16px;
}
.chart {
  width: 100%;
  height: 340px;
}
</style>
